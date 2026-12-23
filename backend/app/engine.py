"""The active dataset and model, with every event scored by that model."""

import random
import threading
import uuid
from collections import Counter
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from pathlib import Path

from app import csv_import, db, model, scenarios
from app.baselines import duration_hours, ip_prefix
from app.cities import CITIES
from app.explain import clock as clock_text, reason_for
from app.features import previous_sessions, raw_values
from app.records import RISK_LABELS, Dataset, Session

STATUS = {"escalate": "escalated", "mark_safe": "safe", "lock_user": "locked", "reopen": "new"}
LIVE_BREACHES = (
    {"failed_attempts": 6},
    {"device": "new", "ip": "new"},
    {"files_x": 5, "data_x": 6},
)


@dataclass
class Entry:
    id: int
    session: Session
    previous: Session | None
    scored: model.Scored

    @property
    def anomaly(self) -> bool:
        return self.scored.level != "Low" or self.scored.unseen_pattern


class NotFound(Exception):
    pass


class Invalid(Exception):
    pass


class Unavailable(Exception):
    pass


class Engine:
    def __init__(self, data_dir: str | Path, seed: int | None = None):
        self.data_dir = Path(data_dir)
        self.lock = threading.RLock()
        self.rng = random.Random(seed)
        self.conn = db.connect(self.data_dir / "ueba.db")
        self.load()

    def close(self) -> None:
        self.conn.close()

    def model_path(self, dataset_id: int, kind: str) -> Path:
        return self.data_dir / ("model.joblib" if kind == "synthetic" else f"model-{dataset_id}.joblib")

    def load(self) -> None:
        """Read the active dataset and score all of it with its model."""
        with self.lock:
            self.bundle = self.dataset = None
            self.entries: dict[int, Entry] = {}
            self.by_user: dict[str, list[Entry]] = {}
            self.explanations: dict = {}
            self.triage = db.load_triage(self.conn)
            dataset_id = db.active_dataset_id(self.conn)
            if dataset_id is None:
                return
            name, kind = self.conn.execute(
                "SELECT name, kind FROM datasets WHERE id = ?", (dataset_id,)).fetchone()
            path = self.model_path(dataset_id, kind)
            if not path.exists():
                return
            self.dataset = {"id": dataset_id, "name": name, "kind": kind}
            self.bundle = model.load(path)
            self.users = db.load_users(self.conn, dataset_id)
            events = db.load_events(self.conn, dataset_id)
            for _, session, suspicious in events:
                if suspicious is not None:
                    self.bundle.devices.observe(session, suspicious)
            sessions = [s for _, s, _ in events]
            previous = previous_sessions(sessions)
            for (event_id, session, _), before, scored in zip(
                    events, previous, self.bundle.score_many(sessions, previous)):
                self._remember(Entry(event_id, session, before, scored))

    def _remember(self, entry: Entry) -> None:
        self.entries[entry.id] = entry
        self.by_user.setdefault(entry.session.user_id, []).append(entry)

    @property
    def clock(self) -> datetime:
        """Simulated time: the latest login seen."""
        return max(e.session.login_time for e in self.entries.values())

    def metrics(self) -> dict:
        with self.lock:
            if self.bundle is None:
                raise Unavailable("The model is loading. Try again.")
            return self.bundle.metrics

    def total(self) -> int:
        return len(self.entries)

    def add(self, session: Session) -> Entry:
        """Score one new event, save it and let the model learn its device."""
        with self.lock:
            history = self.by_user.get(session.user_id)
            previous = history[-1].session if history else None
            scored = self.bundle.score(session, previous)
            suspicious = scored.level != "Low"
            event_id = db.add_live_event(self.conn, self.dataset["id"], session, suspicious)
            self.bundle.devices.observe(session, suspicious)
            entry = Entry(event_id, session, previous, scored)
            self._remember(entry)
            return entry

    # Datasets

    def datasets(self) -> list[dict]:
        """Uploads, plus the newest demo data (each train.py run adds another)."""
        with self.lock:
            rows = self.conn.execute(
                "SELECT id, name, kind, created_at, is_active, "
                "(SELECT COUNT(*) FROM events WHERE dataset_id = d.id) FROM datasets d "
                "WHERE kind != 'synthetic' OR id = (SELECT MAX(id) FROM datasets WHERE kind = 'synthetic') "
                "ORDER BY id").fetchall()
        return [{"id": i, "name": name, "kind": kind, "created_at": at, "is_active": bool(active),
                 "events": events} for i, name, kind, at, active, events in rows]

    def activate(self, dataset_id: int) -> None:
        with self.lock:
            row = self.conn.execute("SELECT kind FROM datasets WHERE id = ?", (dataset_id,)).fetchone()
            if row is None:
                raise NotFound("No such dataset")
            if not self.model_path(dataset_id, row[0]).exists():
                raise Invalid("The model for this dataset is missing")
            with self.conn:
                self.conn.execute("UPDATE datasets SET is_active = (id = ?)", (dataset_id,))
            self.load()

    def import_csv(self, name: str, content: bytes) -> dict:
        """Parse and train first; nothing changes unless both succeed."""
        parsed = csv_import.parse(content)
        data = Dataset(parsed.users, parsed.sessions, parsed.sessions[0].login_time.date())
        bundle, retrained, note = model.adapt(data, model.load(self.data_dir / "model.joblib"))
        staged = self.data_dir / f"upload-{uuid.uuid4().hex}.tmp"
        try:
            model.save(bundle, staged)
            with self.lock:
                dataset_id = db.save_dataset(self.conn, name, "upload", parsed.users, parsed.sessions)
                staged.replace(self.model_path(dataset_id, "upload"))
                self.load()
        finally:
            staged.unlink(missing_ok=True)
        return {
            "dataset": self.dataset, "rows_imported": len(parsed.sessions), "rows_skipped": parsed.skipped,
            "errors": parsed.errors, "unknown_locations": parsed.unknown_locations,
            "forest_retrained": retrained, "note": note,
        }

    # Feed

    def status(self, event_id: int) -> str:
        history = self.triage.get(event_id)
        return STATUS[history[-1]["action"]] if history else "new"

    def _difference(self, entry: Entry) -> tuple[str, str]:
        """A title and the largest visible difference from the baseline, without SHAP."""
        s = entry.session
        base = self.bundle.baselines.for_user(s.user_id)
        raw = raw_values(s, base, entry.previous, self.bundle.devices)
        for feature, odd, title in (
            ("travel_speed_kmh", raw["travel_speed_kmh"] > 900, "Impossible travel"),
            ("failed_attempts", raw["failed_attempts"] >= 4, "Repeated failed logins"),
            ("data_dev", raw["data_dev"] > 5, "Unusual data transfer"),
            ("files_dev", raw["files_dev"] > 5, "Unusual file access"),
            ("sensitive_excess", raw["sensitive_excess"] >= 3, "Sensitive file access"),
            ("new_device", raw["new_device"], "Unrecognised device"),
            ("new_location", raw["new_location"], "Login from a new location"),
            ("login_hour_dev", raw["login_hour_dev"] > 4, "Off-hours login"),
        ):
            if odd:
                return title, reason_for(feature, raw[feature], s, base)
        return "Login session", "Close to this user's usual behaviour"

    def item(self, entry: Entry) -> dict:
        s, r = entry.session, entry.scored
        title, preview = self._difference(entry)
        return {
            "id": entry.id, "user_id": s.user_id, "login_time": s.login_time.isoformat(),
            "score": r.score, "level": r.level, "unseen_pattern": r.unseen_pattern,
            "anomaly": entry.anomaly, "status": self.status(entry.id), "title": title,
            "preview": preview, "location": s.location, "device": s.device,
        }

    def events(self, *, severity=None, view="all", search="", user=None, status=None,
               cursor=None, limit=50) -> dict:
        needle = search.strip().lower()

        def wanted(e: Entry) -> bool:
            s = e.session
            return ((severity is None or e.scored.level == severity)
                    and (view == "all" or e.anomaly == (view == "anomalies"))
                    and (user is None or s.user_id == user)
                    and (status is None or self.status(e.id) == status)
                    and (not needle or needle in f"{s.user_id} {s.location} {s.device} {s.ip_address}".lower()))

        with self.lock:
            matches = [e for e in reversed(self.entries.values()) if wanted(e)]
            older = [e for e in matches if cursor is None or e.id < cursor]
            page = older[:limit]
            return {
                "items": [self.item(e) for e in page],
                "next_cursor": page[-1].id if len(older) > limit else None,
                "total": len(matches),
            }

    def summary(self) -> dict:
        with self.lock:
            levels = Counter(e.scored.level for e in self.entries.values())
            recent = self.clock - timedelta(days=7)
            users = []
            for user in self.users:
                history = self.by_user.get(user.user_id, [])
                scores = [e.scored.score for e in history if e.session.login_time >= recent]
                users.append({"user_id": user.user_id, "role": user.role, "risk": max(scores, default=0)})
            users.sort(key=lambda u: (-u["risk"], u["user_id"]))
            return {
                "total": self.total(),
                "levels": {label: levels[label] for label in RISK_LABELS},
                "anomalies": sum(e.anomaly for e in self.entries.values()),
                "users": users,
                "sim_time": self.clock.isoformat(),
            }

    # One event

    def _entry(self, event_id: int) -> Entry:
        if event_id not in self.entries:
            raise NotFound("No such event")
        return self.entries[event_id]

    def _comparison(self, session: Session, previous: Session | None) -> list[dict]:
        base = self.bundle.baselines.for_user(session.user_id)
        raw = raw_values(session, base, previous, self.bundle.devices)

        def row(label, usual, current, unusual):
            return {"label": label, "usual": usual, "current": current, "unusual": bool(unusual)}

        return [
            row("Login time", f"{clock_text(base.login_from)}–{clock_text(base.login_to)}",
                f"{session.login_time:%H:%M}", raw["login_hour_dev"] > 2),
            row("Session length", f"{base.duration.median:.1f} h", f"{duration_hours(session):.1f} h",
                abs(raw["duration_dev"]) > 3),
            row("Failed attempts", "0", str(session.failed_attempts), session.failed_attempts >= 3),
            row("Files accessed", f"{base.files.median:,.0f}", f"{session.files_accessed:,}", raw["files_dev"] > 3),
            row("Data transferred", f"{base.data.median:,.0f} MB", f"{session.data_mb:,.0f} MB",
                raw["data_dev"] > 3),
            row("Sensitive files", f"{base.sensitive_median:,.0f}", str(session.sensitive_files),
                raw["sensitive_excess"] >= 3),
            row("Location", ", ".join(sorted(base.locations)) or "No history", session.location, raw["new_location"]),
            row("Device", ", ".join(sorted(base.devices)) or "No history", session.device, raw["new_device"]),
            row("IP range", ", ".join(f"{p}.0/24" for p in sorted(base.ip_prefixes)) or "No history",
                f"{ip_prefix(session.ip_address)}.0/24", raw["new_ip_range"]),
        ]

    def _explained(self, session: Session, previous: Session | None, scored: model.Scored, explanation) -> dict:
        """Score parts, baseline comparison and reasons for one event."""
        return {
            "score": scored.score, "raw_score": scored.raw_score, "level": scored.level,
            "unseen_pattern": scored.unseen_pattern, "rf_risk": scored.rf_risk,
            "iso_percentile": scored.iso_percentile,
            "thresholds": {"medium": self.bundle.thresholds[0], "high": self.bundle.thresholds[1]},
            "limited_history": self.bundle.baselines.for_user(session.user_id).limited_history,
            "comparison": self._comparison(session, previous),
            "explanation": {
                "base_points": explanation.base_points,
                "iso_points": explanation.iso_points,
                "contributions": [vars(c) for c in explanation.contributions],
            },
        }

    def detail(self, event_id: int) -> dict:
        with self.lock:
            entry = self._entry(event_id)
            if event_id not in self.explanations:
                self.explanations[event_id] = self.bundle.explain(entry.session, entry.previous)
            s = entry.session
            return (self.item(entry)
                    | self._explained(s, entry.previous, entry.scored, self.explanations[event_id])
                    | {"logout_time": s.logout_time.isoformat(), "ip_address": s.ip_address,
                       "failed_attempts": s.failed_attempts, "files_accessed": s.files_accessed,
                       "data_mb": s.data_mb, "sensitive_files": s.sensitive_files,
                       "history": self.triage.get(event_id, [])})

    def set_triage(self, event_id: int, action: str) -> dict:
        with self.lock:
            self._entry(event_id)
            self.triage.setdefault(event_id, []).append(db.add_triage(self.conn, event_id, action))
            return {"status": self.status(event_id), "history": self.triage[event_id]}

    def baseline(self, user_id: str) -> dict:
        with self.lock:
            user = next((u for u in self.users if u.user_id == user_id), None)
            if user is None:
                raise NotFound("No such user")
            base = self.bundle.baselines.for_user(user_id)
            history = self.by_user.get(user_id, [])
            return {
                "user_id": user_id, "role": user.role, "home_city": user.home_city,
                "session_count": base.session_count, "limited_history": base.limited_history,
                "login_from": clock_text(base.login_from), "login_to": clock_text(base.login_to),
                "duration_hours": base.duration.median, "files": base.files.median, "data_mb": base.data.median,
                "sensitive_files": base.sensitive_median, "weekend_rate": base.weekend_rate,
                "devices": sorted(base.devices),
                "learned_devices": sorted(
                    {e.session.device for e in history
                     if e.session.device not in base.devices
                     and self.bundle.devices.knows(user_id, e.session.device, datetime.max)}),
                "ip_ranges": sorted(f"{p}.0/24" for p in base.ip_prefixes),
                "locations": sorted(base.locations),
                "recent": [{"id": e.id, "login_time": e.session.login_time.isoformat(),
                            "score": e.scored.score, "level": e.scored.level} for e in history[-30:]],
            }

    # Simulator

    def _usual(self, user_id: str) -> scenarios.Usual:
        history = self.by_user.get(user_id)
        if not history:
            raise NotFound("No such user")
        quiet = [e.session for e in history if e.scored.level == "Low"]
        return scenarios.usual_for(self.bundle.baselines.for_user(user_id),
                                   quiet or [e.session for e in history])

    def simulate(self, user_id: str, preset: str, overrides: dict, save: bool) -> dict:
        with self.lock:
            usual = self._usual(user_id)
            previous = self.by_user[user_id][-1].session
            params = scenarios.preset_params(preset, usual, previous)
            if "hour" in overrides and "travel_gap_hours" not in overrides:
                params["travel_gap_hours"] = None
            params |= overrides
            if params["location"] not in CITIES and params["location"] != usual.location:
                raise Invalid("Unknown city")
            session = scenarios.build_session(
                user_id, usual, params, scenarios.login_for(params, self.clock, previous))
            explanation = self.bundle.explain(session, previous)
            scored = self.bundle.score(session, previous)
            result = self._explained(session, previous, scored, explanation)
            event_id = None
            if save:
                entry = self.add(session)
                event_id = entry.id
                self.explanations[event_id] = explanation
            return result | {"event_id": event_id, "params": scenarios.resolved(params, session),
                             "login_time": session.login_time.isoformat()}

    # Live traffic

    def _next_login(self) -> tuple[datetime, str, Session | None]:
        """The next moment a free user habitually logs in, with the past session it comes from."""
        after = self.clock
        if after.weekday() >= 5:
            after = after.replace(hour=0, minute=0) + timedelta(days=7 - after.weekday())
        upcoming: dict[str, tuple[datetime, Session]] = {}
        for user_id, history in self.by_user.items():
            last = history[-1].session
            base = self.bundle.baselines.for_user(user_id)
            # Don't send someone "home" minutes after a far-away login.
            away = last.location not in base.locations
            free = max(after, last.logout_time, last.login_time + timedelta(days=1) if away else after)
            for e in history:
                s = e.session
                if e.scored.level != "Low" or s.location not in base.locations:
                    continue
                at = datetime.combine(free.date(), s.login_time.time()) + timedelta(minutes=self.rng.randint(-4, 4))
                if at <= free:
                    at += timedelta(days=1)
                if at.weekday() >= 5:
                    at += timedelta(days=7 - at.weekday())
                if user_id not in upcoming or at < upcoming[user_id][0]:
                    upcoming[user_id] = at, s
        if not upcoming:
            return after + timedelta(minutes=10), self.rng.choice(list(self.by_user)), None
        soonest = sorted(upcoming.items(), key=lambda item: item[1][0])[:3]
        user_id, (at, template) = self.rng.choice(soonest)
        return at, user_id, template

    def live_event(self) -> dict | None:
        """One new synthetic event, scored by the model. Demo data only."""
        with self.lock:
            if self.bundle is None or self.dataset["kind"] != "synthetic":
                return None
            at, user_id, template = self._next_login()
            usual = self._usual(user_id)
            roll = self.rng.random()
            if roll < 0.86 and template is not None:
                session = self._routine(template, at)
            else:
                if roll < 0.93:
                    params = scenarios.preset_params("typical", usual)
                    change = dict(self.rng.choice(LIVE_BREACHES))
                    if "files_x" in change:
                        params["files_accessed"] = round(max(usual.files, 10) * change.pop("files_x"))
                        params["data_mb"] = round(max(usual.data_mb, 40) * change.pop("data_x"), 1)
                    params |= change
                else:
                    params = scenarios.preset_params(self.rng.choice(list(scenarios.PRESETS)[1:]), usual,
                                                     self.by_user[user_id][-1].session)
                session = scenarios.build_session(user_id, usual, params, at)
            return self.item(self.add(replace(session, scenario="live")))

    def _routine(self, template: Session, at: datetime) -> Session:
        """Replay one of the user's own unflagged sessions, slightly varied."""
        jitter = self.rng.uniform(0.9, 1.1)
        return replace(template, login_time=at, logout_time=at + (template.logout_time - template.login_time),
                       files_accessed=round(template.files_accessed * jitter),
                       data_mb=round(template.data_mb * jitter, 1), risk_label=None)
