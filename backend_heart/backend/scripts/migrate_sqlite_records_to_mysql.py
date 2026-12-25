"""Copy saved experience records from local SQLite to MySQL without deleting the source.

Dry-run is the default. Set SONGBO_MYSQL_* in the environment and pass --apply
after reviewing the count. The MySQL repository uses an upsert, so reruns are safe.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.records_db import DEFAULT_DB  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="复制 SQLite 体验记录到 MySQL")
    parser.add_argument("--sqlite-path", type=Path, default=DEFAULT_DB)
    parser.add_argument("--apply", action="store_true", help="实际写入 MySQL；默认只检查")
    args = parser.parse_args()
    if not args.sqlite_path.is_file():
        parser.error(f"SQLite 文件不存在：{args.sqlite_path}")
    with sqlite3.connect(args.sqlite_path) as conn:
        rows = conn.execute("SELECT user_id, payload FROM experience_records ORDER BY user_id, record_id").fetchall()
    print(f"SQLite 体验记录：{len(rows)} 条；源文件不会被删除")
    if not args.apply:
        print("预览完成。确认后加 --apply 才会写入 MySQL。")
        return
    from app.mysql_records import MySQLRecordRepository
    target = MySQLRecordRepository()
    for user_id, payload in rows:
        target.save(user_id, json.loads(payload))
    print(f"已写入 MySQL：{len(rows)} 条（重复执行按用户和记录 ID 更新）")


if __name__ == "__main__":
    main()
