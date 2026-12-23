"""SQLite storage for datasets, users and login sessions."""

import json
import sqlite3
from dataclasses import astuple, fields
from datetime import date, datetime
from pathlib import Path

from app.records import Session, User

_COLUMNS = [f.name for f in fields(Session)]

_SCHEMA = f"""
CREATE TABLE IF NOT EXISTS datasets (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL,
    created_at TEXT NOT NULL, is_active INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS users (
    dataset_id INTEGER NOT NULL, user_id TEXT NOT NULL, role TEXT NOT NULL,
    home_city TEXT NOT NULL, devices TEXT NOT NULL,
    PRIMARY KEY (dataset_id, user_id)
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY, dataset_id INTEGER NOT NULL, {", ".join(_COLUMNS)}
);
CREATE INDEX IF NOT EXISTS events_by_time ON events (dataset_id, login_time);
-- Events added while the app runs, with the verdict given at the time (replayed into device memory).
CREATE TABLE IF NOT EXISTS live_events (event_id INTEGER PRIMARY KEY, suspicious INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS triage_log (
    id INTEGER PRIMARY KEY, event_id INTEGER NOT NULL, action TEXT NOT NULL, at TEXT NOT NULL
);
"""


def connect(path: str | Path) -> sqlite3.Connection:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.executescript(_SCHEMA)
    return conn


def save_dataset(conn, name: str, kind: str, users: list[User], sessions: list[Session]) -> int:
    """Store a dataset and make it the active one, all or nothing."""
    with conn:
        conn.execute("UPDATE datasets SET is_active = 0")
        dataset_id = conn.execute(
            "INSERT INTO datasets (name, kind, created_at, is_active) VALUES (?, ?, ?, 1)",
            (name, kind, datetime.now().isoformat(timespec="seconds")),
        ).lastrowid
        conn.executemany(
            "INSERT INTO users VALUES (?, ?, ?, ?, ?)",
            [(dataset_id, u.user_id, u.role, u.home_city, json.dumps(u.devices)) for u in users],
        )
        _insert_events(conn, dataset_id, sessions)
    return dataset_id


def _insert_events(conn, dataset_id: int, sessions: list[Session]) -> int:
    """Insert sessions; returns the last new id."""
    sql = (f"INSERT INTO events (dataset_id, {', '.join(_COLUMNS)}) "
           f"VALUES ({', '.join('?' * (len(_COLUMNS) + 1))})")
    last = 0
    for s in sessions:
        values = (v.isoformat() if isinstance(v, (date, datetime)) else v for v in astuple(s))
        last = conn.execute(sql, (dataset_id, *values)).lastrowid
    return last


def active_dataset_id(conn) -> int | None:
    row = conn.execute("SELECT id FROM datasets WHERE is_active = 1").fetchone()
    return row[0] if row else None


def load_users(conn, dataset_id: int) -> list[User]:
    rows = conn.execute(
        "SELECT user_id, role, home_city, devices FROM users WHERE dataset_id = ? ORDER BY rowid", (dataset_id,)
    )
    return [User(uid, role, city, tuple(json.loads(devices))) for uid, role, city, devices in rows]


def load_events(conn, dataset_id: int) -> list[tuple[int, Session, bool | None]]:
    """(id, session, suspicious) in arrival order; suspicious is None for imported history."""
    rows = conn.execute(
        f"SELECT e.id, l.suspicious, {', '.join(f'e.{c}' for c in _COLUMNS)} FROM events e "
        "LEFT JOIN live_events l ON l.event_id = e.id WHERE e.dataset_id = ? ORDER BY e.id",
        (dataset_id,),
    )
    events = []
    for event_id, suspicious, *row in rows:
        values = dict(zip(_COLUMNS, row))
        values["login_time"] = datetime.fromisoformat(values["login_time"])
        values["logout_time"] = datetime.fromisoformat(values["logout_time"])
        events.append((event_id, Session(**values), None if suspicious is None else bool(suspicious)))
    return events


def load_sessions(conn, dataset_id: int) -> list[Session]:
    sessions = [session for _, session, _ in load_events(conn, dataset_id)]
    return sorted(sessions, key=lambda s: (s.login_time, s.user_id))


def add_live_event(conn, dataset_id: int, session: Session, suspicious: bool) -> int:
    with conn:
        event_id = _insert_events(conn, dataset_id, [session])
        conn.execute("INSERT INTO live_events VALUES (?, ?)", (event_id, int(suspicious)))
    return event_id


def add_triage(conn, event_id: int, action: str) -> dict:
    at = datetime.now().isoformat(timespec="seconds")
    with conn:
        conn.execute("INSERT INTO triage_log (event_id, action, at) VALUES (?, ?, ?)", (event_id, action, at))
    return {"action": action, "at": at}


def load_triage(conn) -> dict[int, list[dict]]:
    history: dict[int, list[dict]] = {}
    for event_id, action, at in conn.execute("SELECT event_id, action, at FROM triage_log ORDER BY id"):
        history.setdefault(event_id, []).append({"action": action, "at": at})
    return history
