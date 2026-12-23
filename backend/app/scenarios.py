"""Simulator presets and tuning, built from each user's own usual session."""

from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.baselines import UserBaseline, ip_prefix, login_hour
from app.cities import CITIES, distance_km
from app.records import Session

# 203.0.113.0/24 is reserved for documentation, so it can't be a real attacker.
NEW_IP = "203.0.113.77"
NEW_DEVICE = "UNKNOWN-7F3A"

PRESETS = {
    "typical": "Typical session",
    "impossible_travel": "Impossible travel",
    "brute_force": "Brute force",
    "data_exfiltration": "Data exfiltration",
    "off_hours_insider": "Off-hours insider",
    "new_device_takeover": "New device takeover",
}

RANGES = {
    "hour": (0, 23.75),
    "duration_hours": (0.1, 16),
    "failed_attempts": (0, 50),
    "files_accessed": (0, 5000),
    "data_mb": (0, 50000),
    "sensitive_files": (0, 100),
    "travel_gap_hours": (0.25, 72),
}


@dataclass(frozen=True)
class Usual:
    hour: float
    duration_hours: float
    files: float
    data_mb: float
    sensitive: float
    location: str
    latitude: float | None
    longitude: float | None
    device: str
    ip_address: str


def usual_for(baseline: UserBaseline, history: list[Session]) -> Usual:
    """`history` should be the user's unflagged sessions."""
    location = Counter(s.location for s in history).most_common(1)[0][0]
    here = next(s for s in reversed(history) if s.location == location)
    prefix = Counter(ip_prefix(s.ip_address) for s in history).most_common(1)[0][0]
    return Usual(
        hour=round(baseline.login_from * 4) / 4 % 24,
        duration_hours=round(baseline.duration.median, 1),
        files=baseline.files.median,
        data_mb=baseline.data.median,
        sensitive=baseline.sensitive_median,
        location=location,
        latitude=here.latitude,
        longitude=here.longitude,
        device=Counter(s.device for s in history).most_common(1)[0][0],
        ip_address=f"{prefix}.20",
    )


def _far_city(usual: Usual) -> str:
    if usual.latitude is None:
        return "Tokyo"
    return max(CITIES, key=lambda c: distance_km(usual.latitude, usual.longitude, *CITIES[c]))


def _travel_target(usual: Usual, previous: Session | None) -> str:
    """The city farthest from the last login, so a repeated attack still travels."""
    if previous is None or previous.latitude is None:
        return _far_city(usual)
    return max((c for c in CITIES if c != usual.location),
               key=lambda c: distance_km(previous.latitude, previous.longitude, *CITIES[c]))


def preset_params(preset: str, usual: Usual, previous: Session | None = None) -> dict:
    params = {
        "hour": usual.hour,
        "duration_hours": usual.duration_hours,
        "failed_attempts": 0,
        "files_accessed": round(usual.files),
        "data_mb": round(usual.data_mb, 1),
        "sensitive_files": round(usual.sensitive),
        "location": usual.location,
        "device": "usual",
        "device_name": NEW_DEVICE,
        "ip": "usual",
        "travel_gap_hours": None,
    }

    def volume(files_x: float, data_x: float, sensitive: int) -> dict:
        return {
            "files_accessed": min(round(max(usual.files, 10) * files_x), RANGES["files_accessed"][1]),
            "data_mb": min(round(max(usual.data_mb, 40) * data_x, 1), RANGES["data_mb"][1]),
            "sensitive_files": min(round(usual.sensitive) + sensitive, RANGES["sensitive_files"][1]),
        }

    changes = {
        "typical": {},
        "impossible_travel": {"location": _travel_target(usual, previous), "travel_gap_hours": 1.0, "ip": "new", **volume(2, 2, 0)},
        "brute_force": {"failed_attempts": 18, "ip": "new", "device": "new", "location": _far_city(usual)},
        "data_exfiltration": volume(15, 25, 15),
        "off_hours_insider": {"hour": (usual.hour + 15) % 24, **volume(4, 5, 10)},
        "new_device_takeover": {"device": "new", "ip": "new", "location": _far_city(usual),
                                "failed_attempts": 3, **volume(3, 3, 4)},
    }[preset]
    return params | changes


def next_login(after: datetime, hour: float) -> datetime:
    """The first weekday moment at `hour` that is not before `after`."""
    login = after.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(hours=hour)
    while login < after or login.weekday() >= 5:
        login += timedelta(days=1)
    return login


def build_session(user_id: str, usual: Usual, params: dict, login: datetime) -> Session:
    location = params["location"]
    if location == usual.location:
        latitude, longitude = usual.latitude, usual.longitude
    else:
        latitude, longitude = CITIES[location]
    return Session(
        user_id=user_id,
        login_time=login,
        logout_time=login + timedelta(hours=params["duration_hours"]),
        ip_address=usual.ip_address if params["ip"] == "usual" else NEW_IP,
        location=location,
        latitude=latitude,
        longitude=longitude,
        device=usual.device if params["device"] == "usual" else params["device_name"],
        failed_attempts=params["failed_attempts"],
        files_accessed=params["files_accessed"],
        data_mb=params["data_mb"],
        sensitive_files=params["sensitive_files"],
        scenario="simulated",
    )


def login_for(params: dict, clock: datetime, previous: Session | None) -> datetime:
    """A travel gap counts from the last logout; otherwise the chosen hour decides."""
    if params["travel_gap_hours"] is not None and previous is not None:
        return previous.logout_time + timedelta(hours=params["travel_gap_hours"])
    return next_login(max(clock, previous.logout_time) if previous else clock, params["hour"])


def resolved(params: dict, session: Session) -> dict:
    return params | {"hour": round(login_hour(session), 2)}
