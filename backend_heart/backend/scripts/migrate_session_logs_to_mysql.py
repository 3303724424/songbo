"""Stream legacy JSONL session events into MySQL without deleting source files.

Repeated --apply runs are safe: (session_id, seq) is the primary key and
INSERT IGNORE only inserts missing events. One malformed source line is reported
and skipped, leaving the original JSONL file unchanged for inspection.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.manager import DEFAULT_LOG_DIR  # noqa: E402
from app.mysql_session_store import MySQLSessionLogStore  # noqa: E402

INSERT_SQL = """INSERT IGNORE INTO session_events
    (session_id, seq, event_at, event_type, record_json)
    VALUES (%s, %s, %s, %s, %s)"""


def main() -> None:
    parser = argparse.ArgumentParser(description="Copy legacy JSONL session logs to MySQL")
    parser.add_argument("--source", type=Path, default=DEFAULT_LOG_DIR)
    parser.add_argument("--apply", action="store_true", help="Write to MySQL; otherwise only scan")
    parser.add_argument("--limit-files", type=int, default=0, help="For a small initial verification run")
    args = parser.parse_args()
    files = sorted(args.source.glob("*.jsonl"))
    if args.limit_files:
        files = sorted(files, key=lambda p: p.stat().st_size)[:args.limit_files]
    if not files:
        parser.error(f"No JSONL files in {args.source}")
    print(f"Source files: {len(files)}. Originals will not be modified.", flush=True)

    store = MySQLSessionLogStore() if args.apply else None
    conn = store._connect() if store else None
    cursor = conn.cursor() if conn else None
    valid_total = inserted_total = bad_total = 0
    try:
        for index, path in enumerate(files, 1):
            batch: list[tuple] = []
            batch_bytes = 0
            valid_file = bad_file = inserted_file = 0
            def flush() -> None:
                nonlocal batch_bytes, inserted_file, inserted_total
                if not batch or cursor is None or conn is None:
                    batch.clear()
                    batch_bytes = 0
                    return
                cursor.executemany(INSERT_SQL, batch)
                conn.commit()
                inserted_file += cursor.rowcount
                inserted_total += cursor.rowcount
                batch.clear()
                batch_bytes = 0

            with path.open("r", encoding="utf-8") as source:
                for line_number, line in enumerate(source, 1):
                    if not line.strip():
                        continue
                    try:
                        record = json.loads(line)
                        if (record.get("sessionId") != path.stem
                                or not isinstance(record.get("seq"), int)
                                or record["seq"] < 1
                                or not isinstance(record.get("type"), str)
                                or not isinstance(record.get("at"), str)):
                            raise ValueError("event fields do not match file")
                    except (ValueError, TypeError, AttributeError) as exc:
                        bad_file += 1
                        bad_total += 1
                        print(f"SKIP {path.name}:{line_number} ({type(exc).__name__})", flush=True)
                        continue
                    valid_file += 1
                    valid_total += 1
                    raw = line.rstrip("\r\n")
                    batch.append((path.stem, record["seq"], record["at"], record["type"], raw))
                    batch_bytes += len(line.encode("utf-8"))
                    if len(batch) >= 250 or batch_bytes >= 512_000:
                        flush()
            flush()
            if cursor is not None:
                cursor.execute("SELECT COUNT(*) FROM session_events WHERE session_id=%s", (path.stem,))
                stored = cursor.fetchone()[0]
                if stored < valid_file:
                    raise RuntimeError(f"Verification failed for {path.name}: {stored} < {valid_file}")
            print(f"[{index}/{len(files)}] {path.name}: valid={valid_file}, inserted={inserted_file}, skipped={bad_file}", flush=True)
        print(f"DONE valid={valid_total}, inserted={inserted_total}, skipped={bad_total}", flush=True)
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()


if __name__ == "__main__":
    main()
