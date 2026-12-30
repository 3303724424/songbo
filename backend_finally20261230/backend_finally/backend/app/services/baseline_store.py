"""Opt-in local storage of resting baseline summaries, keyed by explicit user ID."""
from __future__ import annotations

import hashlib
import json
import os
import threading
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "resting_baselines"
_lock = threading.RLock()


def _path(user_id: str) -> Path:
    return DATA_DIR / (hashlib.sha256(user_id.encode("utf-8")).hexdigest() + ".json")


def load(user_id: str | None) -> dict:
    if not user_id:
        return {}
    with _lock:
        try:
            data = json.loads(_path(user_id).read_text(encoding="utf-8"))
            return {k: float(data[k]) for k in ("hr", "rmssd", "br")
                    if isinstance(data.get(k), (int, float)) and 0 < data[k] < 1000}
        except (OSError, ValueError, TypeError):
            return {}


def save(user_id: str | None, detail: dict) -> None:
    if not user_id or detail.get("provisional") or detail.get("source") != "watch":
        return
    values = {k: detail["values"][k] for k in ("hr", "rmssd", "br")
              if k in detail.get("values", {})}
    if "hr" not in values:
        return
    with _lock:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        path = _path(user_id)
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps(values, allow_nan=False), encoding="utf-8")
        os.replace(temp, path)
