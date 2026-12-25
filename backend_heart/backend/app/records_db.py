"""Durable experience records. The repository interface keeps storage replaceable."""

from __future__ import annotations

import json
import os
import sqlite3
import threading
from contextlib import closing
from pathlib import Path
from typing import Protocol


DEFAULT_DB = Path(__file__).resolve().parent.parent / "data" / "songbo.sqlite3"


class RecordRepository(Protocol):
    def save(self, user_id: str, record: dict) -> dict: ...

    def list(self, user_id: str) -> list[dict]: ...


class SQLiteRecordRepository:
    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path or os.environ.get("SONGBO_DATABASE_PATH") or DEFAULT_DB)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        with closing(self._connect()) as conn, conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("""CREATE TABLE IF NOT EXISTS experience_records (
                user_id TEXT NOT NULL,
                record_id TEXT NOT NULL,
                session_id TEXT,
                occurred_at INTEGER NOT NULL,
                payload TEXT NOT NULL,
                PRIMARY KEY (user_id, record_id)
            )""")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_records_user_date ON experience_records(user_id, occurred_at DESC)")

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=10)
        conn.execute("PRAGMA busy_timeout=10000")
        return conn

    def save(self, user_id: str, record: dict) -> dict:
        record_id = str(record["id"])
        payload = json.dumps(record, ensure_ascii=False, separators=(",", ":"))
        with self._lock, closing(self._connect()) as conn, conn:
            conn.execute("""INSERT INTO experience_records(user_id, record_id, session_id, occurred_at, payload)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(user_id, record_id) DO UPDATE SET
                session_id=excluded.session_id, occurred_at=excluded.occurred_at, payload=excluded.payload""",
                (user_id, record_id, record.get("sessionId"), int(record["at"]), payload))
        return record

    def list(self, user_id: str) -> list[dict]:
        with self._lock, closing(self._connect()) as conn:
            rows = conn.execute("SELECT payload FROM experience_records WHERE user_id=? ORDER BY occurred_at DESC, record_id DESC", (user_id,)).fetchall()
        return [json.loads(row[0]) for row in rows]


def create_records_repository() -> RecordRepository:
    backend = os.environ.get("SONGBO_DATABASE_BACKEND", "sqlite").lower()
    if backend == "mysql":
        from .mysql_records import MySQLRecordRepository
        return MySQLRecordRepository()
    if backend == "sqlite":
        if os.environ.get("SONGBO_ENV", "").lower() == "production":
            raise RuntimeError("生产环境请配置 SONGBO_DATABASE_BACKEND=mysql")
        return SQLiteRecordRepository()
    raise RuntimeError(f"不支持的数据库类型：{backend}")
