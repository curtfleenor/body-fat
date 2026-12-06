"""Local history of body-fat estimates. Photos are never stored."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEFAULT_DB = ROOT / "data" / "estimates.db"


def connect(path: Path = DEFAULT_DB) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS estimates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            sex TEXT NOT NULL,
            age INTEGER NOT NULL,
            height_in REAL NOT NULL,
            weight_lb REAL NOT NULL,
            low REAL NOT NULL,
            high REAL NOT NULL,
            midpoint REAL NOT NULL,
            confidence TEXT NOT NULL,
            cues_json TEXT NOT NULL,
            limitations_json TEXT NOT NULL,
            note TEXT NOT NULL DEFAULT ''
        )
        """
    )
    return conn


def insert(conn: sqlite3.Connection, row: dict) -> dict:
    created = datetime.now(timezone.utc).isoformat(timespec="seconds")
    cur = conn.execute(
        """
        INSERT INTO estimates (
            created_at, sex, age, height_in, weight_lb,
            low, high, midpoint, confidence, cues_json, limitations_json, note
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            created,
            row["sex"],
            row["age"],
            row["height_in"],
            row["weight_lb"],
            row["low"],
            row["high"],
            row["midpoint"],
            row["confidence"],
            json.dumps(row["cues"]),
            json.dumps(row["limitations"]),
            row.get("note") or "",
        ),
    )
    conn.commit()
    return get(conn, cur.lastrowid)


def list_all(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM estimates ORDER BY id DESC"
    ).fetchall()
    return [_public(r) for r in rows]


def get(conn: sqlite3.Connection, estimate_id: int) -> dict:
    row = conn.execute(
        "SELECT * FROM estimates WHERE id = ?", (estimate_id,)
    ).fetchone()
    if row is None:
        raise KeyError(estimate_id)
    return _public(row)


def delete(conn: sqlite3.Connection, estimate_id: int) -> bool:
    cur = conn.execute("DELETE FROM estimates WHERE id = ?", (estimate_id,))
    conn.commit()
    return cur.rowcount > 0


def _public(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "created_at": row["created_at"],
        "sex": row["sex"],
        "age": row["age"],
        "height_in": row["height_in"],
        "weight_lb": row["weight_lb"],
        "low": row["low"],
        "high": row["high"],
        "midpoint": row["midpoint"],
        "confidence": row["confidence"],
        "cues": json.loads(row["cues_json"]),
        "limitations": json.loads(row["limitations_json"]),
        "note": row["note"],
    }
