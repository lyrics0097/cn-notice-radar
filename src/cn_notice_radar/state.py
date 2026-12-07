"""SQLite-backed deduplication, first-run baseline guard, and circuit breaker store."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class SQLiteStateStore:
    """Persistent idempotency and source health state store."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS seen_notices (
                    source_id TEXT NOT NULL,
                    uid TEXT NOT NULL,
                    title TEXT NOT NULL,
                    url TEXT NOT NULL,
                    first_seen_at TEXT NOT NULL,
                    PRIMARY KEY (source_id, uid)
                );

                CREATE TABLE IF NOT EXISTS source_meta (
                    source_id TEXT PRIMARY KEY,
                    initialized INTEGER NOT NULL DEFAULT 0,
                    consecutive_failures INTEGER NOT NULL DEFAULT 0,
                    last_run_at TEXT NOT NULL DEFAULT '',
                    last_error TEXT NOT NULL DEFAULT ''
                );
                """
            )

    def get_source_meta(self, source_id: str) -> dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT source_id, initialized, consecutive_failures, last_run_at, last_error "
                "FROM source_meta WHERE source_id = ?",
                (source_id,),
            ).fetchone()
        if row is None:
            return {
                "source_id": source_id,
                "initialized": False,
                "consecutive_failures": 0,
                "last_run_at": "",
                "last_error": "",
            }
        return {
            "source_id": row["source_id"],
            "initialized": bool(row["initialized"]),
            "consecutive_failures": int(row["consecutive_failures"]),
            "last_run_at": row["last_run_at"],
            "last_error": row["last_error"],
        }

    def list_source_metas(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT source_id, initialized, consecutive_failures, last_run_at, last_error "
                "FROM source_meta ORDER BY source_id"
            ).fetchall()
        return [
            {
                "source_id": r["source_id"],
                "initialized": bool(r["initialized"]),
                "consecutive_failures": int(r["consecutive_failures"]),
                "last_run_at": r["last_run_at"],
                "last_error": r["last_error"],
            }
            for r in rows
        ]

    def is_initialized(self, source_id: str) -> bool:
        return bool(self.get_source_meta(source_id)["initialized"])

    def is_seen(self, source_id: str, uid: str) -> bool:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM seen_notices WHERE source_id = ? AND uid = ?",
                (source_id, uid),
            ).fetchone()
        return row is not None

    def mark_seen(self, source_id: str, uid: str, title: str, url: str) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO seen_notices (source_id, uid, title, url, first_seen_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (source_id, uid, title, url, _utc_now_iso()),
            )

    def mark_source_success(self, source_id: str, initialized: bool = True) -> None:
        now = _utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO source_meta (source_id, initialized, consecutive_failures, last_run_at, last_error)
                VALUES (?, ?, 0, ?, '')
                ON CONFLICT(source_id) DO UPDATE SET
                    initialized = CASE WHEN excluded.initialized = 1 THEN 1 ELSE source_meta.initialized END,
                    consecutive_failures = 0,
                    last_run_at = excluded.last_run_at,
                    last_error = ''
                """,
                (source_id, 1 if initialized else 0, now),
            )

    def record_source_failure(self, source_id: str, error: str) -> int:
        now = _utc_now_iso()
        with self._connect() as conn:
            cur = self.get_source_meta(source_id)
            failures = cur["consecutive_failures"] + 1
            conn.execute(
                """
                INSERT INTO source_meta (source_id, initialized, consecutive_failures, last_run_at, last_error)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(source_id) DO UPDATE SET
                    consecutive_failures = excluded.consecutive_failures,
                    last_run_at = excluded.last_run_at,
                    last_error = excluded.last_error
                """,
                (source_id, 1 if cur["initialized"] else 0, failures, now, error[:500]),
            )
        return failures

    def reset_breaker(self, source_id: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE source_meta SET consecutive_failures = 0, last_error = '' WHERE source_id = ?",
                (source_id,),
            )
