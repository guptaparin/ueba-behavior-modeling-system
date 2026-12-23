"""Session + baseline -> feature vector.

This is the only implementation: training, the live feed and the simulator all
go through `extract`, so they can't drift apart.
"""

from math import log1p

import numpy as np

from app.baselines import (Baselines, DeviceMemory, UserBaseline, duration_hours, hour_gap, ip_prefix,
                           login_hour)
from app.cities import distance_km
from app.records import Session

FEATURE_NAMES = (
    "login_hour_dev",
    "weekend_dev",
    "duration_dev",
    "failed_attempts",
    "new_device",
    "new_ip_range",
    "new_location",
    "distance_km",
    "travel_speed_kmh",
    "files_dev",
    "data_dev",
    "sensitive_excess",
    "days_since_login",
)

# Heavy-tailed values are log-compressed for the models.
_LOGGED = {"distance_km", "travel_speed_kmh", "duration_dev", "files_dev", "data_dev"}


def raw_values(session: Session, baseline: UserBaseline, previous: Session | None,
               devices: DeviceMemory | None = None) -> dict[str, float]:
    """Feature values in human units, used by both the models and the explanations."""
    known_device = session.device in baseline.devices or (
        devices is not None and devices.knows(session.user_id, session.device, session.login_time))
    gaps = np.sort(hour_gap(baseline.login_hours, login_hour(session)))
    weekend = session.login_time.weekday() >= 5

    distance = speed = 0.0
    if session.latitude is not None and baseline.home is not None:
        distance = distance_km(*baseline.home, session.latitude, session.longitude)
    if previous is not None and session.latitude is not None and previous.latitude is not None:
        moved = distance_km(previous.latitude, previous.longitude, session.latitude, session.longitude)
        if moved > 50:
            hours = (session.login_time - previous.logout_time).total_seconds() / 3600
            speed = min(moved / max(hours, 0.25), 20000.0)

    since = (session.login_time - previous.login_time).total_seconds() / 86400 if previous else 0.0
    return {
        "login_hour_dev": float(gaps[:3].mean()),
        "weekend_dev": 1 - baseline.weekend_rate if weekend else 0.0,
        "duration_dev": baseline.duration.z(duration_hours(session)),
        "failed_attempts": float(session.failed_attempts),
        "new_device": float(not known_device),
        "new_ip_range": float(ip_prefix(session.ip_address) not in baseline.ip_prefixes),
        "new_location": float(session.location not in baseline.locations),
        "distance_km": distance,
        "travel_speed_kmh": speed,
        "files_dev": baseline.files.z(session.files_accessed),
        "data_dev": baseline.data.z(session.data_mb),
        "sensitive_excess": max(0.0, session.sensitive_files - baseline.sensitive_median),
        "days_since_login": since,
    }


def extract(session: Session, baseline: UserBaseline, previous: Session | None,
            devices: DeviceMemory | None = None) -> np.ndarray:
    raw = raw_values(session, baseline, previous, devices)
    return np.array([
        np.sign(raw[n]) * log1p(abs(raw[n])) if n in _LOGGED else raw[n] for n in FEATURE_NAMES
    ], dtype=float)


def previous_sessions(sessions: list[Session]) -> list[Session | None]:
    """For each session (in time order), the same user's one before it."""
    last: dict[str, Session] = {}
    result = []
    for s in sessions:
        result.append(last.get(s.user_id))
        last[s.user_id] = s
    return result


def feature_rows(sessions: list[Session], baselines: Baselines,
                 devices: DeviceMemory | None = None) -> np.ndarray:
    return np.vstack([
        extract(s, baselines.for_user(s.user_id), p, devices)
        for s, p in zip(sessions, previous_sessions(sessions))
    ])
