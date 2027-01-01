"""Append-only per-session research recordings, separate from rolling analysis buffers."""
from __future__ import annotations

import csv
import io
import json
import math
import os
from pathlib import Path

FILES = {
    "raw": ("ppg_raw.csv", ("batch", "sample_index", "received_at_unix", "phase", "source",
                            "fs_hz", "adc", "device_hr", "device_hrv", "hrv_unit")),
    "vitals": ("vitals.csv", ("received_at_unix", "phase", "source", "hr", "rmssd", "br",
                             "device_hrv", "hrv_unit", "ppg_prv_rmssd", "ppg_sdnn",
                             "ppg_pnn50", "quality", "observed_fs", "hrv_usable",
                             "br_usable", "br_reason", "br_display_status")),
    "frames": ("physiology.csv", ("phase", "t", "at", "src", "recordingSource",
                                  "hr", "rmssd", "br", "quality", "hrvValidPct", "rr")),
    "tension": ("tension_trend.csv", ("t", "at", "score", "source", "status", "level",
                                      "physiologyScore")),
}


def directory(root: Path, session_id: str) -> Path:
    # IDs originate from the server; also guard internal calls.
    if not session_id or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for c in session_id):
        raise ValueError("Invalid recording session ID")
    return root / session_id


def path(root: Path, session_id: str, kind: str) -> Path:
    return directory(root, session_id) / FILES[kind][0]


def _cell(value):
    if isinstance(value, float) and not math.isfinite(value):
        return ""
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False)
    return value


def append(root: Path, session_id: str, kind: str, rows) -> None:
    """One buffered write then flush to disk for each received/processed batch."""
    target = path(root, session_id, kind)
    target.parent.mkdir(exist_ok=True, parents=True)
    fields = FILES[kind][1]
    # Render before opening so errors do not produce a partial CSV row.
    buf = io.StringIO(newline="")
    writer = csv.DictWriter(buf, fieldnames=fields, extrasaction="ignore")
    if not target.exists() or target.stat().st_size == 0:
        writer.writeheader()
    for row in rows:
        writer.writerow({k: _cell(row.get(k)) for k in fields})
    with target.open("a", encoding="utf-8", newline="") as f:
        f.write(buf.getvalue())
        f.flush()
        os.fsync(f.fileno())


def csv_bytes(kind: str, rows) -> bytes:
    buf = io.StringIO(newline="")
    fields = FILES[kind][1]
    writer = csv.DictWriter(buf, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: _cell(row.get(k)) for k in fields})
    return buf.getvalue().encode("utf-8-sig")


def snapshot_rows(snapshot: dict, kind: str):
    """Export historical snapshots without pretending missing raw data exists."""
    if kind == "tension":
        return snapshot.get("tensionTrend") or []
    if kind != "frames":
        return None
    rows = []
    for field, phase, start_key in (
        ("baselineFrames", "baseline", "baselineStartedAt"),
        ("playFrames", "playing", "playbackStartedAt"),
    ):
        start = snapshot.get(start_key)
        for f in snapshot.get(field) or []:
            row = {**f, "phase": phase}
            if row.get("at") is None and isinstance(start, (int, float)) and isinstance(f.get("t"), (int, float)):
                row["at"] = start + f["t"]
            rows.append(row)
    return rows


def vital_row(result: dict, *, phase: str, source: str, now: float):
    ppg = result.get("ppgHrv") or {}
    resp = result.get("respiration") or {}
    return {**result, "received_at_unix": now, "phase": phase, "source": source,
            "device_hrv": result.get("deviceHrv"), "hrv_unit": result.get("deviceHrvUnit"),
            "ppg_prv_rmssd": ppg.get("rmssd"), "ppg_sdnn": ppg.get("sdnn"),
            "ppg_pnn50": ppg.get("pnn50"), "observed_fs": result.get("observedFs"),
            "hrv_usable": result.get("hrvUsable"), "br_usable": resp.get("usable"),
            "br_reason": resp.get("reason"), "br_display_status": resp.get("displayStatus")}
