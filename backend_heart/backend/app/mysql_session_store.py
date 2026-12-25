"""MySQL-backed append-only session event log."""

from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from typing import Iterator

from .mysql_records import mysql_connection_config


class MySQLSessionLogStore:
    def __init__(self) -> None:
        self.config = mysql_connection_config()
        self._lock = threading.RLock()
        self._seq: dict[str, int] = {}
        self._connection = None
        conn = self._connect()
        try:
            cursor = conn.cursor()
            try:
                cursor.execute("""CREATE TABLE IF NOT EXISTS session_events (
                    session_id VARCHAR(64) NOT NULL,
                    seq INT UNSIGNED NOT NULL,
                    event_at VARCHAR(40) NOT NULL,
                    event_type VARCHAR(80) NOT NULL,
                    record_json LONGTEXT NOT NULL,
                    PRIMARY KEY (session_id, seq),
                    INDEX idx_session_type (session_id, event_type)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""")
                conn.commit()
            finally:
                cursor.close()
        finally:
            conn.close()

    def _connect(self):
        import mysql.connector
        return mysql.connector.connect(**self.config)

    def append(self, session_id: str, event_type: str, payload: dict) -> dict:
        with self._lock:
            seq = self._seq.get(session_id, 0) + 1
            record = {
                "seq": seq,
                "at": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
                "sessionId": session_id,
                "type": event_type,
                "payload": payload,
            }
            data = json.dumps(record, ensure_ascii=False)
            for attempt in range(2):
                try:
                    if self._connection is None or not self._connection.is_connected():
                        self._connection = self._connect()
                    cursor = self._connection.cursor()
                    try:
                        cursor.execute("""INSERT INTO session_events
                            (session_id, seq, event_at, event_type, record_json)
                            VALUES (%s, %s, %s, %s, %s)
                            ON DUPLICATE KEY UPDATE record_json=record_json""",
                            (session_id, seq, record["at"], event_type, data))
                        self._connection.commit()
                    finally:
                        cursor.close()
                    self._seq[session_id] = seq
                    return record
                except Exception:
                    if self._connection is not None:
                        try:
                            self._connection.close()
                        except Exception:
                            pass
                    self._connection = None
                    if attempt:
                        raise
            raise RuntimeError("会话日志写入失败")

    def exists(self, session_id: str) -> bool:
        conn = self._connect()
        try:
            cursor = conn.cursor()
            try:
                cursor.execute("SELECT 1 FROM session_events WHERE session_id=%s LIMIT 1", (session_id,))
                return cursor.fetchone() is not None
            finally:
                cursor.close()
        finally:
            conn.close()

    def iter_lines(self, session_id: str) -> Iterator[str]:
        conn = self._connect()
        try:
            cursor = conn.cursor()
            try:
                cursor.execute("SELECT record_json FROM session_events WHERE session_id=%s ORDER BY seq", (session_id,))
                while rows := cursor.fetchmany(256):
                    for row in rows:
                        yield row[0]
            finally:
                cursor.close()
        finally:
            conn.close()

    def read(self, session_id: str) -> list[dict]:
        return [json.loads(line) for line in self.iter_lines(session_id)]

    def list_sessions(self) -> list[str]:
        conn = self._connect()
        try:
            cursor = conn.cursor()
            try:
                cursor.execute("SELECT DISTINCT session_id FROM session_events ORDER BY session_id")
                return [row[0] for row in cursor.fetchall()]
            finally:
                cursor.close()
        finally:
            conn.close()
