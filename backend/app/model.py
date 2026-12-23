"""Isolation Forest + Random Forest: training, scoring, explanation."""

from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path

import joblib
import numpy as np
import shap
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.metrics import average_precision_score, confusion_matrix, f1_score, precision_recall_fscore_support

from app.baselines import Baselines, DeviceMemory, baselines_for, fit_baselines
from app.explain import Contribution, Explanation, reason_for
from app.features import FEATURE_NAMES, extract, feature_rows, raw_values
from app.records import RISK_LABELS, Dataset, Session

TREES = 120
MAX_DEPTH = 10
RF_WEIGHT, ISO_WEIGHT = 70, 30
UNSEEN_PERCENTILE = 0.90
SEVERITY = {"Low": 0.0, "Medium": 0.5, "High": 1.0}
# Days since the dataset starts. Days 0-29 build the baselines.
TRAIN, VALIDATION, TEST = range(30, 60), range(60, 75), range(75, 10_000)
# An uploaded file must have this many rows of every class before the forest is retrained.
MIN_PER_CLASS = 30


def is_unseen(iso_percentile: float) -> bool:
    return iso_percentile >= UNSEEN_PERCENTILE


def level_for(score: float, thresholds: tuple[int, int]) -> str:
    medium, high = thresholds
    return "High" if score >= high else "Medium" if score >= medium else "Low"


@dataclass(frozen=True)
class Scored:
    score: int
    raw_score: float
    level: str
    rf_risk: float
    iso_percentile: float
    unseen_pattern: bool
    features: np.ndarray


def _severity_weights(forest) -> np.ndarray:
    return np.array([SEVERITY[c] for c in forest.classes_])


def _anomaly(iso, X: np.ndarray) -> np.ndarray:
    return -iso.score_samples(X)


def _components(forest, iso, iso_sorted, X):
    rf_risk = forest.predict_proba(X) @ _severity_weights(forest)
    percentile = np.searchsorted(iso_sorted, _anomaly(iso, X), side="right") / len(iso_sorted)
    return rf_risk, percentile


@dataclass
class ModelBundle:
    baselines: Baselines
    forest: RandomForestClassifier
    iso: IsolationForest
    iso_sorted: np.ndarray
    background: np.ndarray
    devices: DeviceMemory
    thresholds: tuple[int, int] = (35, 70)
    metrics: dict = field(default_factory=dict)

    @cached_property
    def explainer(self):
        # Built once per loaded model; explains one event per call.
        return shap.TreeExplainer(self.forest, data=self.background,
                                  feature_perturbation="interventional", model_output="raw")

    def __getstate__(self):
        return {k: v for k, v in self.__dict__.items() if k != "explainer"}

    def score(self, session: Session, previous: Session | None) -> Scored:
        return self.score_many([session], [previous])[0]

    def score_many(self, sessions: list[Session], previous: list[Session | None]) -> list[Scored]:
        X = np.vstack([extract(s, self.baselines.for_user(s.user_id), p, self.devices)
                       for s, p in zip(sessions, previous)])
        rf_risk, percentile = _components(self.forest, self.iso, self.iso_sorted, X)
        results = []
        for x, risk, pct in zip(X, map(float, rf_risk), map(float, percentile)):
            raw = RF_WEIGHT * risk + ISO_WEIGHT * pct
            score = int(round(raw))
            results.append(Scored(score, raw, level_for(score, self.thresholds), risk, pct, is_unseen(pct), x))
        return results

    def explain(self, session: Session, previous: Session | None) -> Explanation:
        baseline = self.baselines.for_user(session.user_id)
        result = self.score(session, previous)
        weights = _severity_weights(self.forest)
        shap_values = self.explainer.shap_values(result.features.reshape(1, -1))
        points = RF_WEIGHT * (shap_values[0] @ weights)
        raw = raw_values(session, baseline, previous, self.devices)
        contributions = [
            Contribution(name, float(p), raw[name], reason_for(name, raw[name], session, baseline))
            for name, p in zip(FEATURE_NAMES, points)
        ]
        contributions.sort(key=lambda c: c.points, reverse=True)
        base = float(RF_WEIGHT * (self.explainer.expected_value @ weights))
        return Explanation(base, contributions, ISO_WEIGHT * result.iso_percentile)


def _fit_forest(X, y, seed: int) -> RandomForestClassifier:
    forest = RandomForestClassifier(n_estimators=TREES, max_depth=MAX_DEPTH, min_samples_leaf=2,
                                    class_weight="balanced", random_state=seed, n_jobs=-1)
    forest.fit(X, y)
    forest.n_jobs = 1  # single-event scoring is far faster without thread start-up
    return forest


def _tune_thresholds(scores, labels) -> tuple[int, int]:
    """Best macro-F1 on validation data; ties go to the values nearest 35/70."""
    def quality(pair):
        predicted = [level_for(s, pair) for s in scores]
        f1 = f1_score(labels, predicted, labels=RISK_LABELS, average="macro", zero_division=0)
        return round(f1, 6), -(abs(pair[0] - 35) + abs(pair[1] - 70))

    return max(((m, h) for m in range(25, 51) for h in range(55, 81)), key=quality)


def _evaluate(forest, iso, iso_sorted, thresholds, X, labels, scenarios, masks, seed) -> dict:
    """`scenarios` is None when attack types are unknown (uploads)."""
    train, validation, held_out = masks
    rf_risk, percentile = _components(forest, iso, iso_sorted, X)
    scores = np.round(RF_WEIGHT * rf_risk + ISO_WEIGHT * percentile)
    predicted = np.array([level_for(s, thresholds) for s in scores])
    truth, guess = labels[held_out], predicted[held_out]
    precision, recall, f1, support = precision_recall_fscore_support(
        truth, guess, labels=RISK_LABELS, average=None, zero_division=0)
    normal = truth == "Low"

    # Retrain without one attack type at a time: can unfamiliar attacks still surface?
    unseen_split = validation | held_out
    left_out = {}
    for attack in sorted(set(scenarios[labels == "High"])) if scenarios is not None else []:
        keep = train & (scenarios != attack)
        reduced = _fit_forest(X[keep], labels[keep], seed)
        rows = unseen_split & (scenarios == attack)
        risk, pct = _components(reduced, iso, iso_sorted, X[rows])
        attack_scores = np.round(RF_WEIGHT * risk + ISO_WEIGHT * pct)
        left_out[str(attack)] = {
            "events": int(rows.sum()),
            "flagged": float(np.mean(attack_scores >= thresholds[0])),
            "critical": float(np.mean(attack_scores >= thresholds[1])),
            "flagged_or_badged": float(np.mean((attack_scores >= thresholds[0]) | (pct >= UNSEEN_PERCENTILE))),
        }

    return {
        "data": "synthetic",
        "accuracy_available": True,
        "test_sessions": int(held_out.sum()),
        "per_class": {
            label: {"precision": float(p) if n else None, "recall": float(r) if n else None,
                    "f1": float(f) if n else None, "support": int(n)}
            for label, p, r, f, n in zip(RISK_LABELS, precision, recall, f1, support)
        },
        "confusion_matrix": confusion_matrix(truth, guess, labels=RISK_LABELS).tolist(),
        # None when the test rows hold no High, or no normal, sessions to measure against.
        "pr_auc_high": float(average_precision_score(truth == "High", scores[held_out]))
        if (truth == "High").any() else None,
        "false_alerts_per_1000": float(1000 * np.mean(guess[normal] != "Low")) if normal.any() else None,
        "unseen_badge_rate_normal": float(np.mean(percentile[held_out][normal] >= UNSEEN_PERCENTILE))
        if normal.any() else None,
        "leave_one_attack_out": left_out,
        "feature_importance": dict(zip(FEATURE_NAMES, map(float, forest.feature_importances_))),
        "thresholds": {"medium": thresholds[0], "high": thresholds[1]},
    }


def _fit_iso(normal: np.ndarray, seed: int):
    iso = IsolationForest(n_estimators=100, random_state=seed).fit(normal)
    return iso, np.sort(_anomaly(iso, normal))


def _background(X, rows: np.ndarray, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    candidates = np.flatnonzero(rows)
    return X[rng.choice(candidates, size=min(100, len(candidates)), replace=False)]


def _fit(X, labels, training, validation, seed: int):
    iso, iso_sorted = _fit_iso(X[training & (labels == "Low")], seed)
    forest = _fit_forest(X[training], labels[training], seed)
    rf_risk, percentile = _components(forest, iso, iso_sorted, X[validation])
    thresholds = _tune_thresholds(np.round(RF_WEIGHT * rf_risk + ISO_WEIGHT * percentile), labels[validation])
    return forest, iso, iso_sorted, thresholds


def _learn_devices(sessions: list[Session], X, fitted) -> DeviceMemory:
    """Replay history, counting only sessions a first-pass model did not flag."""
    forest, iso, iso_sorted, thresholds = fitted
    rf_risk, percentile = _components(forest, iso, iso_sorted, X)
    scores = np.round(RF_WEIGHT * rf_risk + ISO_WEIGHT * percentile)
    devices = DeviceMemory()
    for session, score in zip(sessions, scores):
        devices.observe(session, suspicious=level_for(score, thresholds) != "Low")
    return devices


def train(dataset: Dataset, seed: int = 42) -> ModelBundle:
    baselines = baselines_for(dataset)
    labels = np.array([s.risk_label for s in dataset.sessions])
    scenarios = np.array([s.scenario for s in dataset.sessions])
    days = np.array([(s.login_time.date() - dataset.start_date).days for s in dataset.sessions])

    masks = tuple(np.isin(days, period) for period in (TRAIN, VALIDATION, TEST))
    return _train_forest(dataset.sessions, baselines, labels, scenarios, masks, seed)


def _train_forest(sessions, baselines, labels, scenarios, masks, seed: int) -> ModelBundle:
    training, validation, _ = masks
    # Which devices count as known depends on a verdict, so fit once without
    # learning, replay history with that verdict, then fit the served models.
    frozen = feature_rows(sessions, baselines)
    devices = _learn_devices(sessions, frozen, _fit(frozen, labels, training, validation, seed))
    X = feature_rows(sessions, baselines, devices)
    forest, iso, iso_sorted, thresholds = _fit(X, labels, training, validation, seed)

    background = _background(X, training, seed)
    metrics = _evaluate(forest, iso, iso_sorted, thresholds, X, labels, scenarios, masks, seed)
    return ModelBundle(baselines, forest, iso, iso_sorted, background, devices, thresholds, metrics)


def _upload_split(sessions, labels, later: np.ndarray):
    """Labelled rows after the baseline half, split 60/20/20 in time order."""
    if any((labels == label).sum() < MIN_PER_CLASS for label in RISK_LABELS):
        return None
    rows = np.flatnonzero(later & (labels != ""))
    masks = []
    for part in np.split(rows, [int(0.6 * len(rows)), int(0.8 * len(rows))]):
        mask = np.zeros(len(sessions), dtype=bool)
        mask[part] = True
        masks.append(mask)
    enough = all((labels[masks[0]] == label).sum() >= 2 for label in RISK_LABELS)
    return tuple(masks) if enough and masks[1].any() and masks[2].any() else None


def adapt(dataset: Dataset, base: ModelBundle, seed: int = 42) -> tuple[ModelBundle, bool, str]:
    """A model for an uploaded dataset: (bundle, was the forest retrained, explanation).

    Baselines and the Isolation Forest always come from the upload. The Random
    Forest is retrained only if the upload has enough labels; otherwise the
    synthetic-trained one in `base` is kept.
    """
    sessions = dataset.sessions
    by_user: dict[str, list[int]] = {}
    for i, s in enumerate(sessions):
        by_user.setdefault(s.user_id, []).append(i)
    early = sorted(i for own in by_user.values() for i in own[:max(1, len(own) // 2)])
    baselines = fit_baselines([sessions[i] for i in early])
    labels = np.array([s.risk_label or "" for s in sessions])
    later = np.ones(len(sessions), dtype=bool)
    later[early] = False

    masks = _upload_split(sessions, labels, later)
    if masks:
        bundle = _train_forest(sessions, baselines, labels, None, masks, seed)
        bundle.metrics["data"] = "upload"
        return bundle, True, "Random Forest retrained on this file's labels."

    reason = (f"Retraining needs at least {MIN_PER_CLASS} rows each of Low, Medium and High "
              "after labelling, spread over time.")
    normal = labels == "Low"
    if normal.sum() < MIN_PER_CLASS:  # unlabelled: assume most activity is normal
        normal = np.ones(len(sessions), dtype=bool)
    frozen = feature_rows(sessions, baselines)
    iso, iso_sorted = _fit_iso(frozen[normal], seed)
    devices = _learn_devices(sessions, frozen, (base.forest, iso, iso_sorted, base.thresholds))
    iso, iso_sorted = _fit_iso(feature_rows(sessions, baselines, devices)[normal], seed)
    metrics = {
        "data": "upload",
        "accuracy_available": False,
        "reason": "Accuracy can't be measured for this file. " + reason,
        "sessions": len(sessions),
        "thresholds": {"medium": base.thresholds[0], "high": base.thresholds[1]},
    }
    bundle = ModelBundle(baselines, base.forest, iso, iso_sorted, base.background, devices,
                         base.thresholds, metrics)
    return bundle, False, f"Kept the demo Random Forest. {reason}"


def save(bundle: ModelBundle, path: str | Path) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, path)


def load(path: str | Path) -> ModelBundle:
    # joblib files can run code when loaded: only ever load models this app wrote.
    return joblib.load(path)
