"""MySQL implementation of the experience record repository."""

from __future__ import annotations

import json
import os


def mysql_connection_config() -> dict:
    required = ("SONGBO_MYSQL_HOST", "SONGBO_MYSQL_USER", "SONGBO_MYSQL_PASSWORD", "SONGBO_MYSQL_DATABASE")
    missing = [name for name in required if not os.environ.get(name)]
    if missing:
        raise RuntimeError("MySQL 配置缺失：" + ", ".join(missing))
    return {
            "host": os.environ["SONGBO_MYSQL_HOST"],
            "port": int(os.environ.get("SONGBO_MYSQL_PORT", "3306")),
            "user": os.environ["SONGBO_MYSQL_USER"],
            "password": os.environ["SONGBO_MYSQL_PASSWORD"],
            "database": os.environ["SONGBO_MYSQL_DATABASE"],
            "charset": "utf8mb4",
            "connection_timeout": 5,
        }


class MySQLRecordRepository:
    def __init__(self) -> None:
        self.config = mysql_connection_config()
        conn = self._connect()
        try:
            cursor = conn.cursor()
            try:
                cursor.execute("""CREATE TABLE IF NOT EXISTS experience_records (
                    user_id VARCHAR(64) NOT NULL,
                    record_id VARCHAR(128) NOT NULL,
                    session_id VARCHAR(128) NULL,
                    occurred_at BIGINT NOT NULL,
                    payload LONGTEXT NOT NULL,
                    PRIMARY KEY (user_id, record_id),
                    INDEX idx_records_user_date (user_id, occurred_at DESC)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""")
                conn.commit()
            finally:
                cursor.close()
        finally:
            conn.close()

    def _connect(self):
        try:
            import mysql.connector
        except ImportError as exc:
            raise RuntimeError("请先安装 requirements-mysql.txt") from exc
        return mysql.connector.connect(**self.config)

    def save(self, user_id: str, record: dict) -> dict:
        conn = self._connect()
        try:
            cursor = conn.cursor()
            try:
                cursor.execute("""INSERT INTO experience_records
                    (user_id, record_id, session_id, occurred_at, payload)
                    VALUES (%s, %s, %s, %s, %s)
                    ON DUPLICATE KEY UPDATE session_id=%s, occurred_at=%s, payload=%s""",
                    (user_id, record["id"], record.get("sessionId"), int(record["at"]),
                     json.dumps(record, ensure_ascii=False, separators=(",", ":")),
                     record.get("sessionId"), int(record["at"]),
                     json.dumps(record, ensure_ascii=False, separators=(",", ":"))))
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                cursor.close()
        finally:
            conn.close()
        return record

    def list(self, user_id: str) -> list[dict]:
        conn = self._connect()
        try:
            cursor = conn.cursor()
            try:
                cursor.execute("SELECT payload FROM experience_records WHERE user_id=%s ORDER BY occurred_at DESC, record_id DESC", (user_id,))
                rows = cursor.fetchall()
            finally:
                cursor.close()
        finally:
            conn.close()
        return [json.loads(row[0]) for row in rows]
