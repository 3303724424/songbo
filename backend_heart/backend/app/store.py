"""会话日志。

文档要求"保存完整会话日志：数据来源、模拟场景、算法版本、触发原因、
用户操作、声景版本和自评结果"，并且可追溯
"数据来源 → 判断原因 → 播放内容 → 复测结果"。

实现：每个会话一个 JSONL 文件，一行一个事件，append-only，随时可导出。
"""

from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

PROTECTED_PREFIXES = ("_",)


class SessionLogStore:
    def __init__(self, root: Path | str) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._seq: dict[str, int] = {}

    # ------------------------------------------------------------------ 写入 ----
    def append(self, session_id: str, event_type: str, payload: dict) -> dict:
        record = {
            "seq": self._next_seq(session_id),
            "at": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "sessionId": session_id,
            "type": event_type,
            "payload": payload,
        }
        line = json.dumps(record, ensure_ascii=False)
        with self._lock:
            with self.path(session_id).open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        return record

    # ------------------------------------------------------------------ 读取 ----
    def path(self, session_id: str) -> Path:
        safe = "".join(ch for ch in session_id if ch.isalnum() or ch in "-_")
        return self.root / f"{safe}.jsonl"

    def read(self, session_id: str) -> list[dict]:
        p = self.path(session_id)
        if not p.exists():
            return []
        with p.open("r", encoding="utf-8") as fh:
            return [json.loads(line) for line in fh if line.strip()]

    def exists(self, session_id: str) -> bool:
        return self.path(session_id).exists()

    def iter_lines(self, session_id: str) -> Iterator[str]:
        p = self.path(session_id)
        if p.exists():
            with p.open("r", encoding="utf-8") as fh:
                for line in fh:
                    if line.strip():
                        yield line.rstrip("\r\n")

    def list_sessions(self) -> list[str]:
        return sorted(p.stem for p in self.root.glob("*.jsonl"))

    # ------------------------------------------------------------------ 内部 ----
    def _next_seq(self, session_id: str) -> int:
        with self._lock:
            self._seq[session_id] = self._seq.get(session_id, 0) + 1
            return self._seq[session_id]
