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
        placeholders = ", ".join("?" * (len(_COLUMNS) + 1))
        conn.executemany(
            f"INSERT INTO events (dataset_id, {', '.join(_COLUMNS)}) VALUES ({placeholders})",
            [(dataset_id, *(v.isoformat() if isinstance(v, (date, datetime)) else v for v in astuple(s)))
             for s in sessions],
        )
    return dataset_id


def active_dataset_id(conn) -> int | None:
    row = conn.execute("SELECT id FROM datasets WHERE is_active = 1").fetchone()
    return row[0] if row else None


def load_users(conn, dataset_id: int) -> list[User]:
    rows = conn.execute(
        "SELECT user_id, role, home_city, devices FROM users WHERE dataset_id = ? ORDER BY rowid", (dataset_id,)
    )
    return [User(uid, role, city, tuple(json.loads(devices))) for uid, role, city, devices in rows]


def load_sessions(conn, dataset_id: int) -> list[Session]:
    rows = conn.execute(
        f"SELECT {', '.join(_COLUMNS)} FROM events WHERE dataset_id = ? ORDER BY login_time, user_id, id",
        (dataset_id,),
    )
    sessions = []
    for row in rows:
        values = dict(zip(_COLUMNS, row))
        values["login_time"] = datetime.fromisoformat(values["login_time"])
        values["logout_time"] = datetime.fromisoformat(values["logout_time"])
        sessions.append(Session(**values))
    return sessions
