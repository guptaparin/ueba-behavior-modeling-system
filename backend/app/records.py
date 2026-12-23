"""Core records shared by the generator, database and ML pipeline."""

from dataclasses import dataclass
from datetime import date, datetime

RISK_LABELS = ("Low", "Medium", "High")


@dataclass(frozen=True)
class User:
    user_id: str
    role: str
    home_city: str
    devices: tuple[str, ...]


@dataclass(frozen=True)
class Session:
    """One login session, from login to logout."""

    user_id: str
    login_time: datetime
    logout_time: datetime
    ip_address: str
    location: str
    latitude: float | None
    longitude: float | None
    device: str
    failed_attempts: int
    files_accessed: int
    data_mb: float
    sensitive_files: int = 0
    risk_label: str | None = None
    scenario: str = "normal"


@dataclass(frozen=True)
class Dataset:
    users: list[User]
    sessions: list[Session]
    start_date: date
