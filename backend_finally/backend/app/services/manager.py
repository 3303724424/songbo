"""会话管理器：内存 + 落盘（data/sessions/<id>.json）。"""

from __future__ import annotations

import json
import os
import threading
import time
import uuid
from pathlib import Path

from ..core.config import BASE, DEMO
from .session import Session
from . import baseline_store

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
SESS_DIR = DATA_DIR / "sessions"
STATS_FILE = DATA_DIR / "stats.json"


class SessionManager:
    def __init__(self) -> None:
        self._sessions: dict[str, Session] = {}
        self._lock = threading.RLock()
        SESS_DIR.mkdir(parents=True, exist_ok=True)

    # ---------------- stats ----------------
    def _load_stats(self) -> dict:
        if STATS_FILE.is_file():
            try:
                return json.loads(STATS_FILE.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {"sessions": 0}

    def _bump_count(self) -> int:
        with self._lock:
            st = self._load_stats()
            st["sessions"] = int(st.get("sessions", 0)) + 1
            STATS_FILE.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
            return st["sessions"]

    # ---------------- crud ----------------
    def create(self, user_name: str = "体验者", demo: bool = False,
               user_id: str | None = None, remember_baseline: bool = False) -> Session:
        with self._lock:
            sid = uuid.uuid4().hex[:12]
            s = Session(
                id=sid,
                user_name=(user_name or "体验者").strip()[:40],
                demo=bool(demo),
                state="wait_device",
                created_at=time.time(),
                settings=DEMO if demo else BASE,
                session_count=self._bump_count(),
                baseline_user_id=user_id if remember_baseline else None,
                historical_baseline=baseline_store.load(user_id) if remember_baseline else None,
            )
            self._sessions[sid] = s
            s._log("session_created", {"userName": s.user_name, "demo": s.demo})
            return s

    def get(self, session_id: str) -> Session | None:
        return self._sessions.get(session_id)

    def save(self, s: Session) -> None:
        """落盘会话快照（结束时调用；帧数据完整保留供报告复核）。"""
        with s._lock:
            SESS_DIR.mkdir(parents=True, exist_ok=True)
            data = {
                "id": s.id,
                "userName": s.user_name,
                "demo": s.demo,
                "dataMode": s.mini_mode,
                "actualPlaybackSeconds": s.mini_finished_elapsed,
                "state": s.state,
                "createdAt": s.created_at,
                "device": s.device,
                "answers": s.answers,
                "moodBefore": s.mood_before,
                "moodAfter": s.mood_after,
                "feedback": s.feedback,
                "baselineStartedAt": s.baseline_started_at,
                "baselineFrames": s.baseline_frames,
                "playbackStartedAt": s.playback_started_at,
                "playFrames": s.play_frames,
                "wuyin": s.wuyin,
                "recommendation": s.recommendation,
                "report": s.report,
                "tension": s.tension,
                "tensionTrend": s.tension_trend,
                "tensionTrendIntervalSeconds": 5,
                "phyBaseline": s.phy_baseline,
                "vitals": s.vitals,
                "adaptive": s.adaptive,
                "sessionCount": s.session_count,
                "recording": {"error": s.recording_error, "checkpointIntervalSeconds": 10},
            }
            destination = SESS_DIR / f"{s.id}.json"
            temp = destination.with_suffix(".json.tmp")
            with temp.open("w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False, indent=2)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(temp, destination)


manager = SessionManager()

