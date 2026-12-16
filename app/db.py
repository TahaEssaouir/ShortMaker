"""SQLite persistence for face profiles.

Generated shorts/jobs are kept in memory only (session-side lifecycle) and are
never stored in the database.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator

from .config import DB_PATH

_lock = threading.Lock()


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def connection() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with _lock, connection() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS face_profiles (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                embeddings TEXT NOT NULL,
                photos TEXT NOT NULL DEFAULT '[]',
                thumbnail TEXT,
                created_at TEXT NOT NULL
            );

            DROP INDEX IF EXISTS idx_jobs_created_at;
            DROP TABLE IF EXISTS jobs;
            """
        )


def _json_load(value: str | None, fallback: Any) -> Any:
    if not value:
        return fallback
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return fallback


def _profile_row(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "name": row["name"],
        "embeddings": _json_load(row["embeddings"], []),
        "photos": _json_load(row["photos"], []),
        "thumbnail": row["thumbnail"],
        "created_at": row["created_at"],
    }


# --- Face profiles -----------------------------------------------------------


def create_profile(
    name: str,
    embeddings: list[list[float]],
    photos: list[str],
    thumbnail: str | None,
) -> dict[str, Any]:
    profile_id = uuid.uuid4().hex
    with _lock, connection() as conn:
        conn.execute(
            "INSERT INTO face_profiles (id, name, embeddings, photos, thumbnail, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                profile_id,
                name,
                json.dumps(embeddings),
                json.dumps(photos),
                thumbnail,
                now_iso(),
            ),
        )
    return get_profile(profile_id)  # type: ignore[return-value]


def get_profile(profile_id: str) -> dict[str, Any] | None:
    with connection() as conn:
        row = conn.execute(
            "SELECT * FROM face_profiles WHERE id = ?", (profile_id,)
        ).fetchone()
    return _profile_row(row) if row else None


def list_profiles() -> list[dict[str, Any]]:
    with connection() as conn:
        rows = conn.execute(
            "SELECT * FROM face_profiles ORDER BY created_at DESC"
        ).fetchall()
    return [_profile_row(row) for row in rows]


def delete_profile(profile_id: str) -> bool:
    with _lock, connection() as conn:
        cursor = conn.execute("DELETE FROM face_profiles WHERE id = ?", (profile_id,))
    return cursor.rowcount > 0
