"""Turns SHAP contributions into plain-English reasons."""

from dataclasses import dataclass

from app.baselines import UserBaseline, duration_hours, ip_prefix
from app.records import Session


@dataclass(frozen=True)
class Contribution:
    feature: str
    points: float
    value: float
    reason: str


@dataclass(frozen=True)
class Explanation:
    """score = base_points + sum of contribution points + iso_points"""

    base_points: float
    contributions: list[Contribution]
    iso_points: float


def clock(hour: float) -> str:
    minutes = round(hour * 60) % (24 * 60)
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def reason_for(feature: str, value: float, session: Session, base: UserBaseline) -> str:
    match feature:
        case "login_hour_dev":
            return (f"Login at {session.login_time:%H:%M}; usually "
                    f"{clock(base.login_from)}–{clock(base.login_to)}")
        case "weekend_dev":
            if not value:
                return "Weekday login"
            return f"Weekend login; {base.weekend_rate:.0%} of this user's logins are on weekends"
        case "duration_dev":
            return f"Session lasted {duration_hours(session):.1f}h; usual {base.duration.median:.1f}h"
        case "failed_attempts":
            count = session.failed_attempts
            if not count:
                return "No failed attempts"
            return f"{count} failed attempt{'s' if count != 1 else ''} before login"
        case "new_device":
            return f"Device {session.device} is new for this user" if value else "Known device"
        case "new_ip_range":
            return f"New IP range {ip_prefix(session.ip_address)}.0/24" if value else "Usual IP range"
        case "new_location":
            return f"First login from {session.location}" if value else f"Known location ({session.location})"
        case "distance_km":
            return f"{value:,.0f} km from usual location" if value > 50 else "At usual location"
        case "travel_speed_kmh":
            if value > 900:
                return f"Impossible travel: {value:,.0f} km/h since the last session"
            return "Travel since the last session is plausible"
        case "files_dev":
            return f"{session.files_accessed:,} files accessed; usual {base.files.median:,.0f}"
        case "data_dev":
            return f"{session.data_mb:,.0f} MB transferred; usual {base.data.median:,.0f} MB"
        case "sensitive_excess":
            return f"{session.sensitive_files} sensitive files; usual {base.sensitive_median:,.0f}"
        case "days_since_login":
            return f"{value:.1f} days since the last login"
    raise ValueError(f"unknown feature: {feature}")
