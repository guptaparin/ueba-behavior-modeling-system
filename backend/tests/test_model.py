from dataclasses import replace

import numpy as np

from app.features import FEATURE_NAMES, feature_rows, previous_sessions
from app.generator import ATTACKS, START_DATE
from app.model import TEST, TRAIN, VALIDATION, _evaluate, is_unseen, level_for, load, save


def scored_test_period(bundle, dataset):
    previous = previous_sessions(dataset.sessions)
    return [(s, p, bundle.score(s, p)) for s, p in zip(dataset.sessions, previous)
            if (s.login_time.date() - START_DATE).days >= 75]


def one(bundle, dataset, scenario):
    previous = previous_sessions(dataset.sessions)
    for i in range(len(dataset.sessions) - 1, -1, -1):
        if dataset.sessions[i].scenario == scenario:
            return dataset.sessions[i], previous[i]
    raise AssertionError(scenario)


def test_forest_is_capped(bundle):
    assert len(bundle.forest.estimators_) <= 150
    assert bundle.forest.n_jobs == 1


def test_badge_starts_at_the_90th_percentile():
    assert is_unseen(0.90) and is_unseen(1.0)
    assert not is_unseen(0.8999)


def test_scores_levels_and_badge_are_consistent(bundle, dataset):
    for _, _, result in scored_test_period(bundle, dataset):
        assert 0 <= result.score <= 100
        assert result.level == level_for(result.score, bundle.thresholds)
        assert result.unseen_pattern == is_unseen(result.iso_percentile)
        # The badge never changes the score
        assert result.score == int(round(70 * result.rf_risk + 30 * result.iso_percentile))


def test_thresholds_are_ordered(bundle):
    medium, high = bundle.thresholds
    assert 0 < medium < high < 100
    assert level_for(medium - 1, bundle.thresholds) == "Low"
    assert level_for(medium, bundle.thresholds) == "Medium"
    assert level_for(high, bundle.thresholds) == "High"


def test_every_attack_type_scores_well_above_normal(bundle, dataset):
    previous = previous_sessions(dataset.sessions)
    scores: dict[str, list[int]] = {}
    for s, p in zip(dataset.sessions, previous):
        if (s.login_time.date() - START_DATE).days >= 60:
            key = s.scenario if s.risk_label == "High" else s.risk_label
            scores.setdefault(key, []).append(bundle.score(s, p).score)
    for attack in ATTACKS:
        assert np.mean(scores[attack]) > np.mean(scores["Low"]) + 25, attack


def test_explanation_adds_up_to_the_score(bundle, dataset):
    for scenario in ("normal", *ATTACKS):
        session, previous = one(bundle, dataset, scenario)
        result = bundle.score(session, previous)
        why = bundle.explain(session, previous)
        total = why.base_points + why.iso_points + sum(c.points for c in why.contributions)
        assert abs(total - result.raw_score) < 0.01, scenario
        assert {c.feature for c in why.contributions} == set(FEATURE_NAMES)


def test_reasons_name_the_real_values(bundle, dataset):
    session, previous = one(bundle, dataset, "brute_force")
    top = bundle.explain(session, previous).contributions[:4]
    failed = next(c for c in top if c.feature == "failed_attempts")
    assert str(session.failed_attempts) in failed.reason


def test_shap_only_ever_sees_one_event(bundle, dataset):
    session, previous = one(bundle, dataset, "normal")
    real = bundle.explainer.shap_values
    seen = []

    def spy(x, *args, **kwargs):
        seen.append(x.shape)
        return real(x, *args, **kwargs)

    bundle.explainer.shap_values = spy
    try:
        bundle.explain(session, previous)
    finally:
        bundle.explainer.shap_values = real
    assert seen == [(1, len(FEATURE_NAMES))]


def test_same_login_scores_differently_for_day_and_night_workers(bundle, dataset):
    night_user = next(s.user_id for s in dataset.sessions if s.login_time.hour == 22 and s.scenario == "normal")
    night, _ = next((s, None) for s in reversed(dataset.sessions)
                    if s.user_id == night_user and s.login_time.hour == 22 and s.scenario == "normal")
    day_user = next(u for u in dataset.users if u.user_id != night_user)
    theirs = next(s for s in reversed(dataset.sessions)
                  if s.user_id == day_user.user_id and s.scenario == "normal" and s.login_time.hour < 12)
    moved = replace(theirs, login_time=night.login_time, logout_time=night.logout_time)
    as_day_worker = bundle.score(moved, None)
    assert as_day_worker.features[FEATURE_NAMES.index("login_hour_dev")] > 4
    assert as_day_worker.score > bundle.score(night, None).score


def test_saved_model_gives_identical_scores(bundle, dataset, tmp_path):
    session, previous = one(bundle, dataset, "data_exfiltration")
    save(bundle, tmp_path / "m.joblib")
    again = load(tmp_path / "m.joblib")
    assert again.score(session, previous).raw_score == bundle.score(session, previous).raw_score


def test_metrics_are_reported_on_held_out_data(bundle, dataset):
    m = bundle.metrics
    assert m["data"] == "synthetic"
    held_out = sum((s.login_time.date() - START_DATE).days >= 75 for s in dataset.sessions)
    assert sum(map(sum, m["confusion_matrix"])) == held_out
    assert set(m["per_class"]) == {"Low", "Medium", "High"}
    assert 0 <= m["pr_auc_high"] <= 1
    assert m["false_alerts_per_1000"] >= 0 and 0 <= m["unseen_badge_rate_normal"] <= 1
    assert set(m["leave_one_attack_out"]) == set(ATTACKS)
    assert set(m["feature_importance"]) == set(FEATURE_NAMES)


def test_the_model_learns_devices_and_live_scoring_uses_them(bundle, dataset):
    previous = previous_sessions(dataset.sessions)
    learned = [(s, p) for s, p in zip(dataset.sessions, previous)
               if s.device not in bundle.baselines.for_user(s.user_id).devices
               and bundle.devices.knows(s.user_id, s.device, s.login_time)]
    assert learned, "the test data has a replaced laptop"
    for s, p in learned[:5]:
        assert bundle.score(s, p).features[FEATURE_NAMES.index("new_device")] == 0


def test_a_class_missing_from_the_test_rows_has_no_score_rather_than_zero(dataset, bundle):
    X = feature_rows(dataset.sessions, bundle.baselines, bundle.devices)
    labels = np.array([s.risk_label for s in dataset.sessions])
    days = np.array([(s.login_time.date() - dataset.start_date).days for s in dataset.sessions])
    masks = (np.isin(days, TRAIN), np.isin(days, VALIDATION), np.isin(days, TEST) & (labels != "High"))
    metrics = _evaluate(bundle.forest, bundle.iso, bundle.iso_sorted, bundle.thresholds,
                        X, labels, None, masks, 0)
    assert metrics["per_class"]["High"] == {"precision": None, "recall": None, "f1": None, "support": 0}
