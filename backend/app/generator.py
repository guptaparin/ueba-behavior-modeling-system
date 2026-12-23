"""Synthetic user activity.

Labels come from the scenario that produced a session, never from a rule over
the model's features. Classes overlap on purpose: travel, new laptops and late
nights are benign, while some attacks look ordinary on several signals.
"""

from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta

import numpy as np

from app.cities import CITIES, distance_km
from app.records import Dataset, Session, User

START_DATE = date(2026, 9, 23)
DAYS = 90
BASELINE_DAYS = 30

ATTACKS = (
    "impossible_travel",
    "brute_force",
    "data_exfiltration",
    "off_hours_insider",
    "new_device_takeover",
)
BREACHES = (
    "excessive_download",
    "unknown_device",
    "repeated_failures",
    "sensitive_browsing",
    "odd_hours_access",
)

NAMES = (
    "a.sharma r.iyer p.gupta s.khan v.reddy n.patel m.das k.nair t.singh j.mehta "
    "d.rao i.banerjee h.kapoor l.fernandes g.joshi y.malhotra b.pillai c.verma "
    "e.thomas f.sheikh o.wright q.chen u.tanaka w.muller x.garcia z.okafor "
    "a.bose r.menon s.kulkarni p.agarwal n.saxena m.chopra k.bhat t.roy v.sinha "
    "j.dsouza d.mishra i.ahmed h.walker l.martin"
).split()

# role: (files per session, MB per session, sensitive files per session)
ROLES = {
    "Engineer": (45, 320.0, 0.3),
    "Data Analyst": (60, 450.0, 0.8),
    "Finance": (30, 90.0, 2.0),
    "HR": (25, 60.0, 1.8),
    "Legal": (20, 70.0, 1.5),
    "Sales": (18, 50.0, 0.2),
    "Marketing": (28, 220.0, 0.2),
    "Support": (22, 40.0, 0.3),
    "IT Admin": (50, 260.0, 1.2),
    "Executive": (15, 80.0, 1.0),
}

HOME_CITIES = ("Mumbai", "Delhi", "Bengaluru", "Hyderabad", "Pune", "London", "New York", "Singapore")


@dataclass(frozen=True)
class Persona:
    user: User
    work_start: float
    weekend_rate: float
    files: float
    data_mb: float
    sensitive: float
    ip_prefixes: tuple[str, str]


def _random_prefix(rng) -> str:
    return f"{rng.integers(41, 200)}.{rng.integers(0, 256)}.{rng.integers(0, 256)}"


def _device(rng, kind: str) -> str:
    return f"{kind}-{rng.integers(0x1000, 0xFFFF):04X}"


def make_persona(index: int, rng) -> Persona:
    role = list(ROLES)[index % len(ROLES)]
    files, data_mb, sensitive = ROLES[role]
    devices = [_device(rng, "MAC" if role in ("Marketing", "Executive") else "LT")]
    if rng.random() < 0.4:
        devices.append(_device(rng, "PHONE"))
    # A couple of night-shift support staff: 3 am is normal for them.
    night = index in (7, 17, 27)
    return Persona(
        user=User(NAMES[index], role, HOME_CITIES[int(rng.integers(len(HOME_CITIES)))], tuple(devices)),
        work_start=22.0 if night else float(rng.uniform(7.5, 10.5)),
        weekend_rate=float(rng.uniform(0.04, 0.18)),
        files=files * float(rng.uniform(0.75, 1.3)),
        data_mb=data_mb * float(rng.uniform(0.7, 1.4)),
        sensitive=sensitive,
        ip_prefixes=(f"10.{rng.integers(0, 256)}.{rng.integers(0, 256)}", _random_prefix(rng)),
    )


def make_session(
    persona: Persona,
    day: date,
    hour: float,
    hours: float,
    rng,
    *,
    city: str | None = None,
    prefix: str | None = None,
    device: str | None = None,
    failed: int | None = None,
    files_x: float = 1.0,
    data_x: float = 1.0,
    extra_sensitive: int = 0,
    label: str = "Low",
    scenario: str = "normal",
) -> Session:
    city = city or persona.user.home_city
    lat, lon = CITIES[city]
    login = datetime.combine(day, time()) + timedelta(seconds=round(hour * 3600))
    prefix = prefix or persona.ip_prefixes[int(rng.random() < 0.35)]
    if device is None:
        devices = persona.user.devices
        device = devices[1] if len(devices) > 1 and rng.random() < 0.15 else devices[0]
    if failed is None:
        failed = int(rng.choice(3, p=[0.93, 0.06, 0.01]))
    return Session(
        user_id=persona.user.user_id,
        login_time=login,
        logout_time=login + timedelta(seconds=round(max(hours, 0.1) * 3600)),
        ip_address=f"{prefix}.{rng.integers(2, 255)}",
        location=city,
        latitude=lat,
        longitude=lon,
        device=device,
        failed_attempts=failed,
        files_accessed=int(round(persona.files * float(rng.lognormal(0, 0.35)) * files_x)),
        data_mb=round(persona.data_mb * float(rng.lognormal(0, 0.45)) * data_x, 1),
        sensitive_files=int(rng.poisson(persona.sensitive)) + extra_sensitive,
        risk_label=label,
        scenario=scenario,
    )


def _far_city(home: str, min_km: float, rng) -> str:
    far = [c for c, pos in CITIES.items() if distance_km(*CITIES[home], *pos) > min_km]
    return far[int(rng.integers(len(far)))]


def _off_hour(persona: Persona, rng) -> float:
    return (persona.work_start + float(rng.uniform(13, 19))) % 24


def attack_session(persona: Persona, kind: str, day: date, rng, previous: Session | None = None) -> Session:
    """One High-risk session. `previous` is needed to time impossible travel."""
    u = rng.uniform
    work_hour = persona.work_start + float(u(0, 7))
    common = {"label": "High", "scenario": kind}
    home = persona.user.home_city

    if kind == "impossible_travel":
        session = make_session(
            persona, day, work_hour, float(u(0.5, 3)), rng,
            city=_far_city(home, 3000, rng), prefix=_random_prefix(rng),
            device=_device(rng, "WIN") if rng.random() < 0.6 else None,
            failed=int(rng.integers(0, 3)) if rng.random() < 0.3 else 0,
            files_x=float(u(1, 3)), data_x=float(u(1, 3)), **common,
        )
        if previous is None:
            return session
        login = previous.logout_time + timedelta(seconds=int(u(0.4, 2.5) * 3600))
        return replace(session, login_time=login, logout_time=login + (session.logout_time - session.login_time))
    if kind == "brute_force":
        foreign = rng.random() < 0.65
        return make_session(
            persona, day, work_hour if rng.random() < 0.5 else _off_hour(persona, rng), float(u(0.1, 2)), rng,
            city=_far_city(home, 1000, rng) if foreign else home, prefix=_random_prefix(rng),
            device=_device(rng, "LINUX") if rng.random() < 0.7 else None,
            failed=int(rng.integers(7, 31)), files_x=float(u(0.1, 1.5)), data_x=float(u(0.1, 1.5)), **common,
        )
    if kind == "data_exfiltration":
        return make_session(
            persona, day, work_hour + float(u(0, 6)), float(u(0.5, 4)), rng,
            prefix=None if rng.random() < 0.7 else _random_prefix(rng),
            device=None if rng.random() < 0.75 else _device(rng, "USB-HOST"),
            files_x=float(u(5, 25)), data_x=float(u(8, 40)), extra_sensitive=int(rng.integers(5, 26)), **common,
        )
    if kind == "off_hours_insider":
        return make_session(
            persona, day, _off_hour(persona, rng), float(u(0.5, 3)), rng,
            prefix=persona.ip_prefixes[1], device=persona.user.devices[0],
            files_x=float(u(2, 6)), data_x=float(u(2, 8)), extra_sensitive=int(rng.integers(4, 19)), **common,
        )
    if kind == "new_device_takeover":
        foreign = rng.random() < 0.6
        return make_session(
            persona, day, work_hour + float(u(-3, 6)), float(u(0.5, 3)), rng,
            city=_far_city(home, 500, rng) if foreign else home, prefix=_random_prefix(rng),
            device=_device(rng, "ANDROID" if rng.random() < 0.3 else "WIN"),
            failed=int(rng.integers(1, 5)), files_x=float(u(1.5, 5)), data_x=float(u(1.5, 5)),
            extra_sensitive=int(rng.integers(1, 9)), **common,
        )
    raise ValueError(f"unknown attack: {kind}")


def breach_session(persona: Persona, kind: str, day: date, rng) -> Session:
    """One Medium-risk policy breach."""
    u = rng.uniform
    work_hour = persona.work_start + float(u(0, 7))
    hours = float(u(1, 4))
    common = {"label": "Medium", "scenario": kind}

    if kind == "excessive_download":
        return make_session(persona, day, work_hour, hours, rng,
                            files_x=float(u(3.5, 7)), data_x=float(u(4, 9)), **common)
    if kind == "unknown_device":
        return make_session(persona, day, work_hour + float(u(-2, 3)), hours, rng,
                            device=_device(rng, "PERSONAL"),
                            prefix=_random_prefix(rng) if rng.random() < 0.5 else None, **common)
    if kind == "repeated_failures":
        return make_session(persona, day, work_hour, hours, rng, failed=int(rng.integers(4, 9)), **common)
    if kind == "sensitive_browsing":
        return make_session(persona, day, work_hour, hours, rng, files_x=float(u(1, 2)),
                            extra_sensitive=int(rng.integers(3, 9)), **common)
    if kind == "odd_hours_access":
        return make_session(persona, day, _off_hour(persona, rng), float(u(0.5, 2)), rng,
                            files_x=float(u(0.5, 2)), **common)
    raise ValueError(f"unknown breach: {kind}")


def _length(rng) -> float:
    """Hours for a routine session; quick check-ins are normal too."""
    return float(rng.uniform(0.2, 2) if rng.random() < 0.15 else rng.uniform(3, 4.5))


def _routine(persona: Persona, rng) -> dict[int, list[Session]]:
    """The user's benign sessions, keyed by day number."""
    home = persona.user.home_city

    trip_days: set[int] = set()
    trip: dict = {}
    if rng.random() < 0.4:
        first = int(rng.integers(3, DAYS - 5))
        trip_days = set(range(first, first + int(rng.integers(2, 5))))
        trip = {"city": _far_city(home, 500, rng), "prefix": _random_prefix(rng), "scenario": "business_trip"}

    laptop_day, laptop = DAYS, None
    if rng.random() < 0.12:
        laptop_day, laptop = int(rng.integers(35, 80)), _device(rng, "LT")

    days: dict[int, list[Session]] = {}
    for n in range(DAYS):
        day = START_DATE + timedelta(days=n)
        kwargs = dict(trip) if n in trip_days else {}
        if n >= laptop_day:
            kwargs["device"] = laptop
            if n < laptop_day + 3:
                kwargs["scenario"] = "new_laptop"
        start = persona.work_start + float(rng.normal(0, 0.35))
        sessions: list[Session] = []

        if day.weekday() < 5:
            if rng.random() < 0.93:
                extra = dict(kwargs)
                roll = rng.random()
                if roll < 0.012:
                    extra.update(failed=int(rng.integers(2, 5)), scenario="forgot_password")
                elif roll < 0.024:
                    extra.update(files_x=float(rng.uniform(2, 3)), data_x=float(rng.uniform(2, 3.5)),
                                 scenario="heavy_day")
                morning = _length(rng)
                sessions.append(make_session(persona, day, start, morning, rng, **extra))
                if rng.random() < 0.9:
                    sessions.append(make_session(persona, day, start + morning + float(rng.uniform(0.4, 1.2)),
                                                 _length(rng), rng, **kwargs))
            if rng.random() < 0.015:
                late = {**kwargs, "scenario": "late_night"}
                sessions.append(make_session(persona, day, persona.work_start + float(rng.uniform(11, 14)),
                                             float(rng.uniform(0.5, 2)), rng, files_x=0.5, data_x=0.5, **late))
        elif rng.random() < persona.weekend_rate:
            sessions.append(make_session(persona, day, start + float(rng.uniform(0, 3)),
                                         float(rng.uniform(1, 4)), rng,
                                         **{"scenario": "weekend_work", **kwargs}))
        days[n] = sessions
    return days


def generate_dataset(seed: int = 42, n_users: int = 40) -> Dataset:
    if not 1 <= n_users <= len(NAMES):
        raise ValueError(f"n_users must be between 1 and {len(NAMES)}")
    rng = np.random.default_rng(seed)
    personas = [make_persona(i, rng) for i in range(n_users)]

    sessions: list[Session] = []
    for persona in personas:
        days = _routine(persona, rng)
        working = [n for n in range(BASELINE_DAYS, DAYS)
                   if days[n] and all(s.scenario != "business_trip" for s in days[n])]
        # One of each attack per user, plus seven policy breaches, on separate days.
        kinds = list(ATTACKS) + [BREACHES[int(rng.integers(len(BREACHES)))] for _ in range(2)] + list(BREACHES)
        chosen = [int(n) for n in rng.choice(working, size=len(kinds), replace=False)]
        # Impossible travel needs an earlier session the same day to travel "from".
        travel = kinds.index("impossible_travel")
        if len(days[chosen[travel]]) < 2:
            spare = [n for n in working if len(days[n]) >= 2 and n not in chosen]
            chosen[travel] = spare[int(rng.integers(len(spare)))]
        for kind, n in zip(kinds, chosen):
            day = START_DATE + timedelta(days=n)
            # The event takes over a routine slot, so its length and the gap between
            # logins don't reveal that it was injected.
            index = len(days[n]) - 1 if kind == "impossible_travel" else int(rng.integers(len(days[n])))
            slot = days[n].pop(index)
            if kind in ATTACKS:
                previous = max(days[n], key=lambda s: s.logout_time, default=None)
                event = attack_session(persona, kind, day, rng, previous)
            else:
                event = breach_session(persona, kind, day, rng)
            sessions.append(replace(event, logout_time=event.login_time + (slot.logout_time - slot.login_time)))
        for daily in days.values():
            sessions.extend(daily)

    sessions.sort(key=lambda s: (s.login_time, s.user_id))
    return Dataset([p.user for p in personas], sessions, START_DATE)
