"""Uploaded activity logs -> sessions, with row-level errors. Nothing here leaves the machine."""

import csv
import io
import math
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from app.cities import CITIES
from app.records import RISK_LABELS, Session, User

MAX_BYTES = 20 * 1024 * 1024
MAX_ROWS = 50_000
MIN_ROWS = 20
MAX_BAD_SHARE = 0.20
MAX_REPORTED = 50
MAX_TEXT = 100

REQUIRED = ("user_id", "login_time", "logout_time", "ip_address", "location", "device",
            "failed_attempts", "files_accessed", "data_mb")
OPTIONAL = ("latitude", "longitude", "sensitive_files", "risk_label")
ALIASES = {
    "user": "user_id", "username": "user_id", "userid": "user_id",
    "login": "login_time", "login_timestamp": "login_time", "start_time": "login_time",
    "logout": "logout_time", "logout_timestamp": "logout_time", "end_time": "logout_time",
    "ip": "ip_address", "source_ip": "ip_address",
    "city": "location",
    "device_id": "device", "device_name": "device",
    "failed_logins": "failed_attempts", "failed_login_attempts": "failed_attempts",
    "files": "files_accessed", "file_count": "files_accessed",
    "mb_transferred": "data_mb", "data_transferred_mb": "data_mb",
    "lat": "latitude", "lon": "longitude", "lng": "longitude",
    "sensitive_file_count": "sensitive_files",
    "label": "risk_label", "risk": "risk_label",
}

TEMPLATE = "\n".join([
    ",".join(REQUIRED + OPTIONAL),
    "a.sharma,2026-10-01T09:02:00,2026-10-01T13:10:00,10.4.2.17,Mumbai,LT-301C,0,42,310.5,,,0,Low",
    "a.sharma,2026-10-02T09:11:00,2026-10-02T17:45:00,10.4.2.17,Mumbai,LT-301C,1,38,280.0,,,1,Low",
    "a.sharma,2026-10-03T02:14:00,2026-10-03T03:00:00,203.0.113.9,Moscow,WIN-7A10,9,900,5200.0,,,14,High",
]) + "\n"


class CsvError(Exception):
    def __init__(self, message: str, errors: list[dict] | None = None):
        super().__init__(message)
        self.errors = errors or []


@dataclass(frozen=True)
class Parsed:
    users: list[User]
    sessions: list[Session]
    errors: list[dict]
    skipped: int
    unknown_locations: list[str]


def _text(row: dict, name: str) -> str:
    value = row[name].strip()
    if not value:
        raise ValueError(f"{name} is empty")
    if len(value) > MAX_TEXT or not value.isprintable():
        raise ValueError(f"{name} is too long or has control characters")
    return value


def _time(row: dict, name: str) -> datetime:
    try:
        value = datetime.fromisoformat(row[name].strip())
    except ValueError:
        raise ValueError(f"{name} is not a date and time like 2026-10-01T09:00:00") from None
    if not 2000 <= value.year <= 2100:
        raise ValueError(f"{name} is outside the years 2000 to 2100")
    if value.tzinfo:
        value = value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def _number(row: dict, name: str, low: float, high: float, whole: bool = False):
    try:
        value = float(row[name].strip())
    except ValueError:
        raise ValueError(f"{name} is not a number") from None
    if not math.isfinite(value) or not low <= value <= high or (whole and value != int(value)):
        raise ValueError(f"{name} must be {'a whole number ' if whole else ''}between {low:g} and {high:g}")
    return int(value) if whole else value


def _session(row: dict) -> Session:
    login, logout = _time(row, "login_time"), _time(row, "logout_time")
    if not timedelta(0) <= logout - login <= timedelta(days=7):
        raise ValueError("logout_time must be within 7 days after login_time")
    location = _text(row, "location")
    given = [row.get("latitude", "").strip(), row.get("longitude", "").strip()]
    if all(given):
        latitude, longitude = _number(row, "latitude", -90, 90), _number(row, "longitude", -180, 180)
    elif any(given):
        raise ValueError("latitude and longitude must be given together")
    else:
        latitude, longitude = CITIES.get(location, (None, None))
    label = row.get("risk_label", "").strip().capitalize() or None
    if label not in (None, *RISK_LABELS):
        raise ValueError("risk_label must be Low, Medium, High or blank")
    return Session(
        user_id=_text(row, "user_id"), login_time=login, logout_time=logout,
        ip_address=_text(row, "ip_address"), location=location, latitude=latitude, longitude=longitude,
        device=_text(row, "device"),
        failed_attempts=_number(row, "failed_attempts", 0, 100_000, whole=True),
        files_accessed=_number(row, "files_accessed", 0, 10_000_000, whole=True),
        data_mb=_number(row, "data_mb", 0, 1e9),
        sensitive_files=_number(row, "sensitive_files", 0, 10_000_000, whole=True)
        if row.get("sensitive_files", "").strip() else 0,
        risk_label=label,
        scenario="upload",
    )


def _column(name: str) -> str:
    key = name.strip().lower().replace(" ", "_").replace("-", "_")
    return ALIASES.get(key, key)


def _rows(reader, columns: list[str]):
    """(line number, row or None if it has the wrong number of fields)."""
    count = 0
    for values in reader:
        if not values:
            continue
        count += 1
        if count > MAX_ROWS:
            raise CsvError(f"Too many rows: the limit is {MAX_ROWS:,}")
        yield reader.line_num, dict(zip(columns, values)) if len(values) == len(columns) else None


def parse(content: bytes, minimum: int = MIN_ROWS) -> Parsed:
    if len(content) > MAX_BYTES:
        raise CsvError("File is larger than 20 MB")
    if not content.strip():
        raise CsvError("The file is empty")
    try:
        if b"\0" in content:
            raise UnicodeError
        text = content.decode("utf-8-sig")
    except UnicodeError:
        raise CsvError("Not a UTF-8 text file") from None

    sessions, errors, skipped = [], [], 0
    try:
        reader = csv.reader(io.StringIO(text, newline=""))
        header = next(reader, None)
        if header is None:
            raise CsvError("The file is empty")
        columns = [_column(c) for c in header]
        repeated = sorted(c for c, n in Counter(columns).items() if n > 1 and c in REQUIRED + OPTIONAL)
        if repeated:
            raise CsvError(f"Columns given more than once: {', '.join(repeated)}")
        missing = [c for c in REQUIRED if c not in columns]
        if missing:
            raise CsvError(f"Missing columns: {', '.join(missing)}")
        for line, row in _rows(reader, columns):
            try:
                if row is None:
                    raise ValueError("wrong number of fields")
                sessions.append(_session(row))
            except ValueError as error:
                skipped += 1
                if len(errors) < MAX_REPORTED:
                    errors.append({"line": line, "error": str(error)})
    except csv.Error as error:
        raise CsvError(f"Could not read the CSV: {error}") from None

    total = len(sessions) + skipped
    if total == 0:
        raise CsvError("The file has headings but no data rows")
    if skipped / total > MAX_BAD_SHARE:
        raise CsvError(f"Too many bad rows: {skipped} of {total}", errors)
    if len(sessions) < minimum:
        raise CsvError(f"Need at least {minimum} good rows to learn from; got {len(sessions)}", errors)

    sessions.sort(key=lambda s: (s.login_time, s.user_id))
    by_user: dict[str, list[Session]] = {}
    for s in sessions:
        by_user.setdefault(s.user_id, []).append(s)
    users = [
        User(user_id, "Unknown", Counter(s.location for s in own).most_common(1)[0][0],
             tuple(sorted({s.device for s in own})))
        for user_id, own in sorted(by_user.items())
    ]
    unknown = sorted({s.location for s in sessions if s.latitude is None})
    return Parsed(users, sessions, errors, skipped, unknown)
