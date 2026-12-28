"""会话管理。

负责：创建会话、统一时钟推进、会话表、A 组数据接入 hub、日志追溯视图。
不依赖 FastAPI，方便被 pytest 直接驱动。
"""

from __future__ import annotations

import uuid
import os
from dataclasses import replace
from pathlib import Path
from typing import Iterable

from .config import Settings, resolve
from .datasource import FrameHub
from .outcome import summarise
from .scenarios import get as get_scenario
from .schemas import SessionCreateRequest, SessionView, SourceMode
from .session import Session, SessionError
from .store import SessionLogStore
from .mysql_session_store import MySQLSessionLogStore

DEFAULT_LOG_DIR = Path(__file__).resolve().parent.parent / "data" / "sessions"


class SessionManager:
    def __init__(self, log_dir: Path | str | None = None) -> None:
        self.store = (MySQLSessionLogStore()
                      if log_dir is None and os.environ.get("SONGBO_DATABASE_BACKEND", "sqlite").lower() == "mysql"
                      else SessionLogStore(log_dir or DEFAULT_LOG_DIR))
        self.hub = FrameHub()
        self.ppg_hub = FrameHub()
        self.sessions: dict[str, Session] = {}

    # ------------------------------------------------------------------ 创建 ----
    def create(self, req: SessionCreateRequest, session_id: str | None = None) -> Session:
        settings: Settings = resolve(req.demoMode)
        if req.dataMode == "real_device" and req.sourceMode is not SourceMode.PPG:
            raise SessionError("真实手环会话必须使用 PPG 数据源")
        if req.sourceMode is SourceMode.PPG:
            if req.dataMode != "real_device":
                raise SessionError("PPG 数据源必须标记为真实手环")
            from .ppg_adapter import device_status
            if not device_status(self.ppg_hub)["connected"]:
                raise SessionError("未收到有效手环数据，请检查硬件采集服务与佩戴状态")
            settings = replace(settings, baseline_seconds=180, baseline_min_samples=30,
                required_metrics=("heartRateBpm", "hrvRmssd"),
                metric_weights=(("heartRateBpm", 0.7), ("hrvRmssd", 0.3)),
                metric_scale_floor=(("heartRateBpm", 3.0), ("hrvRmssd", 5.0)),
                emotion_arousal_primary_weight=0.7,
                emotion_comfort_primary="hrvRmssd", emotion_comfort_primary_weight=0.3)
        try:
            scenario = get_scenario("steady" if req.sourceMode is SourceMode.PPG else req.scenario)
        except KeyError as exc:
            raise SessionError(str(exc)) from exc

        if session_id is not None:
            session_id = str(session_id)
            if not session_id or not all(ch.isalnum() or ch in "-_" for ch in session_id):
                raise SessionError("session_id 只能包含字母、数字、- 和 _")
        else:
            session_id = uuid.uuid4().hex[:12]
        hub = None if req.sourceMode is SourceMode.SIMULATION else self.hub
        if req.sourceMode is SourceMode.PPG:
            hub = self.ppg_hub
        session = Session(
            session_id=session_id,
            settings=settings,
            scenario=scenario,
            store=self.store,
            source_mode=req.sourceMode,
            hub=hub,
            intervention_seconds=req.interventionSeconds,
            soundscape_id=req.soundscapeId,
            soundscape_version=req.soundscapeVersion,
            operator=req.operator,
            seed=req.seed,
            data_mode=req.dataMode,
            questionnaire=req.questionnaire,
            background_kind=req.backgroundKind,
            background_volume=req.backgroundVolume,
            total_seconds=req.totalSeconds,
        )
        self.sessions[session_id] = session
        return session

    # ------------------------------------------------------------------ 查询 ----
    def get(self, session_id: str) -> Session:
        try:
            return self.sessions[session_id]
        except KeyError:
            raise SessionError(f"会话不存在：{session_id}") from None

    def views(self) -> list[SessionView]:
        return [s.view() for s in self.sessions.values()]

    def live(self) -> Iterable[Session]:
        return [s for s in self.sessions.values() if s.state.value not in ("idle", "ended")]

    # ------------------------------------------------------------------ 时钟 ----
    def tick_all(self, dt: float) -> list[SessionView]:
        out = []
        for session in list(self.live()):
            out.append(session.tick(dt))
        return out

    # ------------------------------------------------------------ 结果评估 ----
    def outcomes(self, verdict: str | None = None, follow_up_only: bool = False) -> dict:
        """汇总所有已出结果的会话，用于"哪些人听完没观察到改善"的排查。

        每条都带 ``conclusive``：模拟数据虽然是 ``no_clear_change``，
        但 ``conclusive=False``，不会被算进 ``needsFollowUp``。
        """
        items: list[dict] = []
        for session in self.sessions.values():
            view = session.outcome_view()
            if view.get("outcome") is None:
                continue
            items.append(view)

        if verdict:
            items = [x for x in items if x["outcome"]["verdict"] == verdict]
        if follow_up_only:
            items = [x for x in items if x["outcome"]["needsFollowUp"]]

        items.sort(key=lambda x: x["sessionId"])
        return {"items": items, "summary": summarise(items)}

    # ------------------------------------------------------------ 日志追溯 ----
    def trace(self, session_id: str) -> dict:
        """把日志提炼成"数据来源 → 判断原因 → 播放内容 → 复测结果"的链路。"""
        events = self.store.read(session_id)
        if not events:
            raise SessionError(f"会话日志为空：{session_id}")

        started = next((e for e in events if e["type"] == "session_started"), None)
        suggested = next((e for e in events if e["type"] == "intervention_suggested"), None)
        accepted = next((e for e in events if e["type"] in ("intervention_accepted", "intervention_declined")), None)
        playback = next((e for e in events if e["type"] in ("playback_finished", "intervention_stopped")), None)
        # 复测会持续重算：优先取用户提交时冻结的结果，否则取最新实时趋势。
        retest_events = [
            e for e in events
            if e["type"] in ("retest_finalized", "retest_trend_updated", "retest_completed")
        ]
        retest = retest_events[-1] if retest_events else None
        report = next((e for e in events if e["type"] == "self_report"), None)
        states = [e for e in events if e["type"] == "state_changed"]

        return {
            "sessionId": session_id,
            "dataSource": {
                "sourceMode": started["payload"].get("sourceMode") if started else None,
                "scenario": started["payload"].get("scenario") if started else None,
                "algorithmVersion": started["payload"].get("algorithmVersion") if started else None,
            },
            "emotion": {
                "label": (suggested["payload"].get("emotion") or {}).get("label")
                if suggested
                else None,
                "display": (suggested["payload"].get("emotion") or {}).get("display")
                if suggested
                else None,
                "arousal": (suggested["payload"].get("emotion") or {}).get("arousal")
                if suggested
                else None,
                "comfort": (suggested["payload"].get("emotion") or {}).get("comfort")
                if suggested
                else None,
                # 触发那一刻的连续状态向量：VAD 与压力分同源，可交叉核对
                "vad": (suggested["payload"].get("emotion") or {}).get("vad")
                if suggested
                else None,
                "goalVad": (suggested["payload"].get("emotion") or {}).get("goalVad")
                if suggested
                else None,
                "stress": (suggested["payload"].get("vector") or {}).get("stress")
                if suggested
                else None,
                "atTrigger": True if suggested else False,
            },
            "recommendation": {
                "rulesVersion": (suggested["payload"].get("recommendation") or {}).get(
                    "rulesVersion"
                )
                if suggested
                else None,
                "top": ((suggested["payload"].get("recommendation") or {}).get("items") or [None])[0]
                if suggested
                else None,
                "playedAudioId": accepted["payload"].get("audioId") if accepted else None,
                "playedAudioVersion": accepted["payload"].get("audioVersion") if accepted else None,
            },
            "trigger": {
                "reason": suggested["payload"].get("reason") if suggested else None,
                "stressScore": suggested["payload"].get("stressScore") if suggested else None,
                "adverseMetrics": suggested["payload"].get("adverseMetrics") if suggested else None,
                "tensionSeconds": suggested["payload"].get("tensionSeconds") if suggested else None,
                "at": suggested["at"] if suggested else None,
            },
            "userDecision": {
                "action": accepted["type"] if accepted else None,
                "payload": accepted["payload"] if accepted else None,
            },
            "playback": {
                "type": playback["type"] if playback else None,
                "payload": playback["payload"] if playback else None,
            },
            "retest": {
                "trend": retest["payload"].get("trend") if retest else None,
                "samples": retest["payload"].get("samples") if retest else None,
            },
            "selfReport": report["payload"] if report else None,
            "stateTimeline": [
                {
                    "from": e["payload"].get("from"),
                    "to": e["payload"].get("to"),
                    "reason": e["payload"].get("reason"),
                    "clock": e["payload"].get("clock"),
                }
                for e in states
            ],
        }
