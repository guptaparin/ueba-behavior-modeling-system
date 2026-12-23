"""What is normal for each user, learned from their early history."""

from collections import Counter
from dataclasses import dataclass, replace
from datetime import datetime

import numpy as np

from app.generator import BASELINE_DAYS
from app.records import Dataset, Session

MIN_SESSIONS = 10
# Every scored session is compared with these, so a huge upload must not make them huge.
MAX_LOGIN_HOURS = 500
TRUST_AFTER = 5


class DeviceMemory:
    """Devices a user has picked up since the baseline period.

    A device becomes known after TRUST_AFTER sessions that the models did not
    flag. It depends on verdicts, never on true labels.
    """

    def __init__(self):
        self._clean_uses: dict[tuple[str, str], int] = {}
        self._known_since: dict[tuple[str, str], datetime] = {}

    def observe(self, session: Session, suspicious: bool) -> None:
        """Record one session. Call in time order."""
        if suspicious:
            return
        key = (session.user_id, session.device)
        self._clean_uses[key] = self._clean_uses.get(key, 0) + 1
        if self._clean_uses[key] == TRUST_AFTER:
            self._known_since[key] = session.login_time

    def knows(self, user_id: str, device: str, at: datetime) -> bool:
        since = self._known_since.get((user_id, device))
        return since is not None and since < at


def login_hour(session: Session) -> float:
    t = session.login_time
    return t.hour + t.minute / 60 + t.second / 3600


def hour_gap(a, b):
    """Distance between clock hours, so 23:00 and 01:00 are 2 apart."""
    d = np.abs(np.asarray(a) - b) % 24
    return np.minimum(d, 24 - d)


def duration_hours(session: Session) -> float:
    return (session.logout_time - session.login_time).total_seconds() / 3600


@dataclass(frozen=True)
class Spread:
    median: float
    scale: float

    def z(self, value: float) -> float:
        return (value - self.median) / self.scale


def _spread(values, floor: float) -> Spread:
    values = np.asarray(values, dtype=float)
    median = float(np.median(values))
    mad = float(np.median(np.abs(values - median)))
    return Spread(median, max(1.4826 * mad, 0.15 * median, floor))


@dataclass(frozen=True)
class UserBaseline:
    session_count: int
    limited_history: bool
    login_hours: np.ndarray
    login_from: float
    login_to: float
    duration: Spread
    files: Spread
    data: Spread
    sensitive_median: float
    weekend_rate: float
    devices: frozenset
    ip_prefixes: frozenset
    locations: frozenset
    home: tuple[float, float] | None


def ip_prefix(address: str) -> str:
    return address.rsplit(".", 1)[0]


def _login_window(hours: np.ndarray) -> tuple[float, float]:
    """The hours covering most logins, measured around their circular centre."""
    angles = hours * np.pi / 12
    centre = np.arctan2(np.sin(angles).mean(), np.cos(angles).mean()) * 12 / np.pi
    offsets = (hours - centre + 12) % 24 - 12
    low, high = np.percentile(offsets, [10, 90])
    return float((centre + low) % 24), float((centre + high) % 24)


def _sample(hours: np.ndarray) -> np.ndarray:
    """An evenly spread subset that keeps the shape of the distribution."""
    if len(hours) <= MAX_LOGIN_HOURS:
        return hours
    return np.sort(hours)[np.linspace(0, len(hours) - 1, MAX_LOGIN_HOURS).astype(int)]


def _baseline(sessions: list[Session]) -> UserBaseline:
    hours = np.array([login_hour(s) for s in sessions])
    low, high = _login_window(hours)
    places = Counter((s.latitude, s.longitude) for s in sessions if s.latitude is not None)
    return UserBaseline(
        session_count=len(sessions),
        limited_history=len(sessions) < MIN_SESSIONS,
        login_hours=_sample(hours),
        login_from=low,
        login_to=high,
        duration=_spread([duration_hours(s) for s in sessions], 0.5),
        files=_spread([s.files_accessed for s in sessions], 3),
        data=_spread([s.data_mb for s in sessions], 10),
        sensitive_median=float(np.median([s.sensitive_files for s in sessions])),
        weekend_rate=sum(s.login_time.weekday() >= 5 for s in sessions) / len(sessions),
        devices=frozenset(s.device for s in sessions),
        ip_prefixes=frozenset(ip_prefix(s.ip_address) for s in sessions),
        locations=frozenset(s.location for s in sessions),
        home=places.most_common(1)[0][0] if places else None,
    )


@dataclass(frozen=True)
class Baselines:
    users: dict[str, UserBaseline]
    population: UserBaseline

    def for_user(self, user_id: str) -> UserBaseline:
        unknown = replace(self.population, session_count=0, limited_history=True, devices=frozenset(),
                          ip_prefixes=frozenset(), locations=frozenset(), home=None)
        return self.users.get(user_id, unknown)


def fit_baselines(sessions: list[Session]) -> Baselines:
    if not sessions:
        raise ValueError("cannot build baselines from no sessions")
    by_user: dict[str, list[Session]] = {}
    for s in sessions:
        by_user.setdefault(s.user_id, []).append(s)

    population = _baseline(sessions)
    users = {}
    for user_id, own in by_user.items():
        built = _baseline(own)
        if built.limited_history:
            # Too little history for habits: use everyone's, but keep this user's known places.
            built = replace(population, session_count=built.session_count, limited_history=True,
                            devices=built.devices, ip_prefixes=built.ip_prefixes,
                            locations=built.locations, home=built.home)
        users[user_id] = built
    return Baselines(users, population)


def baselines_for(dataset: Dataset) -> Baselines:
    """Baselines from the first month only, so later activity can't shift 'normal'."""
    return fit_baselines(
        [s for s in dataset.sessions if (s.login_time.date() - dataset.start_date).days < BASELINE_DAYS]
    )
