"""会话编排。

一个 Session 就是一次完整会话：基线 → 判断 → 建议 → 播放 → 复测 → 自评 → 结束。
每 tick 由外部时钟驱动（生产环境是 1s 定时器，联调/回放时手动推进），
所以状态机可以脱离 Web 框架单独测试。
"""

from __future__ import annotations

import secrets
import time
from collections import deque

from . import ALGORITHM_VERSION
from .alarm import AlarmSeverity, AlarmMonitor
from .baseline import BaselineCollector, BaselineModel
from .config import Settings
from .datasource import FrameHub, disconnected_frame, sanitize
from .emotion import (
    EmotionResult,
    RecommendationResult,
    classify,
    disclaimer,
    recommend,
)
from .outcome import NEGATIVE_LABELS, VERDICT_TEXT, Outcome, evaluate as evaluate_outcome
from .scenarios import Scenario, UserProfile
from .schemas import (
    METRIC_FIELDS,
    InterventionAction,
    QualityGate,
    SelfReportRequest,
    SessionState,
    SessionView,
    SourceMode,
    TrendResult,
    VitalFrame,
)
from .simulator import Simulator
from .state_machine import Assessment, StateEngine, gate_title
from .store import SessionLogStore

# 正常帧每 N 帧落一条日志（降采样），质量变化时立即记录。
_FRAME_LOG_EVERY = 10

_LIVE_STATES = (
    SessionState.BASELINE_COLLECTING,
    SessionState.STEADY,
    SessionState.DATA_UNAVAILABLE,
    SessionState.RELAXATION_SUGGESTED,
    SessionState.INTERVENTION_RUNNING,
    SessionState.POST_SESSION,
)


class SessionError(RuntimeError):
    """非法操作（状态不允许），API 层转成 409。"""


class Session:
    def __init__(
        self,
        session_id: str,
        settings: Settings,
        scenario: Scenario,
        profile: UserProfile,
        store: SessionLogStore,
        source_mode: SourceMode = SourceMode.SIMULATION,
        hub: FrameHub | None = None,
        intervention_seconds: float | None = None,
        soundscape_id: str | None = None,
        soundscape_version: str | None = None,
        operator: str | None = None,
        seed: int | None = None,
    ) -> None:
        self.id = session_id
        self.settings = settings
        self.scenario = scenario
        self.profile = profile
        self.source_mode = source_mode
        self.store = store
        self.hub = hub
        self.intervention_seconds = intervention_seconds or settings.intervention_seconds
        self.soundscape_id = soundscape_id
        self.soundscape_version = soundscape_version
        self.operator = operator

        self.sim = Simulator(profile, scenario, source_mode=source_mode, seed=seed)
        self.collector = BaselineCollector(settings)
        self.engine = StateEngine(settings)
        # 生命体征报警：与放松提示完全独立的通道，每帧都评估。
        self.alarm = AlarmMonitor(settings)
        self.baseline: BaselineModel | None = None

        self.state = SessionState.IDLE
        self.clock = 0.0
        self.visited: set[str] = {SessionState.IDLE.value}
        self.events_count = 0
        self.frames_total = 0
        self._frame_log_counter = 0
        self._last_gate = QualityGate.OK

        self.last_frame: VitalFrame | None = None
        self.last_assessment: Assessment | None = None

        self.intervention_elapsed = 0.0
        self.intervention_paused = False
        self.suggested_at: float | None = None
        self.suggestion_count = 0
        self.trigger_score = 0.0
        self.accepted_at: float | None = None
        # --- 换曲（一轮多首，每首 5 分钟）---
        # 轮次从 1 开始；round_started_at 是本首的起点（相对 intervention_elapsed）。
        # current_audio 锁定"这一首正在放的音频"：推荐每帧都在重算，
        # 不能让播放中的曲目跟着推荐结果实时漂移。
        self.playback_round = 0
        self.round_started_at = 0.0
        self.current_audio: dict | None = None
        self.current_audio_id: str | None = None
        self.round_logs: list[dict] = []

        self.retest_elapsed = 0.0
        self.retest_scores: list[float] = []
        self.retest_relaxations: list[float] = []
        # 播放前的最近窗口：单帧触发值噪声大，结果评估改用均值。
        self.recent_stress: deque[float] = deque(maxlen=15)
        self.recent_relaxation: deque[float] = deque(maxlen=15)
        self.pre_stress_avg: float | None = None
        self.pre_relaxation_avg: float | None = None
        self.trend: TrendResult | None = None
        # 受试者自评：由本人在专属链接提交，操作端没有代填入口。
        # token 足够长且不可猜，避免操作者"顺手"打开别人的链接。
        self.self_report_token = secrets.token_urlsafe(18)
        self.self_report: dict | None = None
        self.stop_reason: str | None = None

        # --- 情绪层（B 组自研转换 + 推荐）---
        self.emotion: EmotionResult | None = None
        self.recommendations: RecommendationResult | None = None
        self._last_emotion_label: str | None = None
        self._last_emotion_log_at: float = -1e9
        self.played_audio: set[str] = set()
        # 非平静情绪的连续计时（v2.0.0）。触发条件是"某种情绪成立并持续"，
        # 情绪一变就重新计时，避免跨标签抖动把两个短片段累加成一次触发。
        self.emotion_run_label: str | None = None
        self.emotion_run_start: float | None = None
        # 最近一次提示的原因（含情绪名与持续时长），供面板直接显示。
        self.suggest_reason: str | None = None
        # 基线建立失败的具体原因。必须留着：失败那一帧还没有 Assessment，
        # 若只靠逐帧质量门禁回退，界面会把"基线不可用"报成"信号质量不足"，
        # 四类数据不足就又糊成两条了。
        self._baseline_failure_reason: str | None = None

        # --- 会话结果评估 ---
        # 记录"播放开始之后"出现过的情绪标签，用来判断是不是一直挂在负面状态上。
        self.post_playback_labels: list[str] = []
        self.outcome: Outcome | None = None
        self._outcome_logged = False

        self._log(
            "session_started",
            {
                "scenario": scenario.key,
                "scenarioTitle": scenario.title,
                "profileId": profile.id,
                "sourceMode": source_mode.value,
                "algorithmVersion": ALGORITHM_VERSION,
                "soundscapeId": soundscape_id,
                "soundscapeVersion": soundscape_version,
                "operator": operator,
                "interventionSeconds": self.intervention_seconds,
                "settings": settings.to_dict(),
            },
        )

    # ------------------------------------------------------------------ 生命周期 ----
    def start(self) -> SessionView:
        if self.state is not SessionState.IDLE:
            raise SessionError(f"会话已开始（当前状态 {self.state.value}）")
        self._set_state(SessionState.BASELINE_COLLECTING, "开始采集个人基线")
        return self.view()

    def tick(self, dt: float) -> SessionView:
        if self.state not in _LIVE_STATES:
            return self.view()

        self.clock += dt
        # 基线采集期间场景时间轴不推进：场景描述的是"基线之后"的状态变化。
        self.sim.advance(
            dt, self.visited, advance_phases=self.state is not SessionState.BASELINE_COLLECTING
        )
        frame = self._acquire_frame()
        self.last_frame = frame
        self.frames_total += 1
        gate = self.engine.quality_gate(frame, self.clock, None)
        self._log_frame(frame, gate)
        # 报警必须在状态分支之前：基线期、播放期、复测期都不能漏。
        self._update_alarm(frame, gate, dt)

        if self.state is SessionState.BASELINE_COLLECTING:
            self._update_emotion(None)
            self._tick_baseline(frame, gate, dt)
            return self.view()

        # 关键：每帧**只评估一次**。压力分、情绪、推荐全部读这一个 Assessment，
        # 不再各算一遍——否则三者会各自漂移，出现"情绪平静但压力分满格"。
        assessment = self.engine.assess(frame, self.baseline, self.clock, dt, None)
        self.last_assessment = assessment
        self._update_emotion(assessment)

        # 播放前的最近 15 个有效帧：接受播放时取均值作为"基线对照"，
        # 避免用单帧触发值下结论（单帧噪声足以把结论翻过来）。
        if (
            assessment.data_available
            and self.emotion is not None
            and self.state in (SessionState.STEADY, SessionState.RELAXATION_SUGGESTED)
        ):
            self.recent_stress.append(assessment.stress_score)
            self.recent_relaxation.append(self.emotion.relaxation)

        if self.state is SessionState.INTERVENTION_RUNNING:
            self._tick_intervention(assessment, dt)
        elif self.state is SessionState.POST_SESSION:
            self._tick_post_session(assessment, dt)
        else:
            self._tick_monitoring(assessment, dt)

        return self.view()

    # ------------------------------------------------------------------ 用户操作 ----
    def intervention(
        self,
        action: InterventionAction,
        reason: str | None = None,
        elapsed_seconds: float | None = None,
    ) -> SessionView:
        if action is InterventionAction.ACCEPT:
            self._require(SessionState.RELAXATION_SUGGESTED, action)
            self.intervention_elapsed = 0.0
            self.intervention_paused = False
            self.accepted_at = self.clock
            if self.recent_stress:
                self.pre_stress_avg = round(
                    sum(self.recent_stress) / len(self.recent_stress), 3
                )
            if self.recent_relaxation:
                self.pre_relaxation_avg = round(
                    sum(self.recent_relaxation) / len(self.recent_relaxation), 3
                )
            top = self.recommendations.top if self.recommendations else None
            if top is not None:
                # 推荐音频记进"放过"，下次降权；同时把编号写进播放日志。
                self.played_audio.add(top.audio_id)
            # 第一首：锁定当前曲目，轮次从 1 开始
            self.playback_round = 1
            self.round_started_at = 0.0
            self.current_audio = top.to_dict() if top else None
            self.current_audio_id = top.audio_id if top else None
            self.round_logs = []
            self._log(
                "intervention_accepted",
                {
                    "soundscapeId": self.soundscape_id,
                    "soundscapeVersion": self.soundscape_version,
                    "interventionSeconds": self.intervention_seconds,
                    "reason": reason,
                    "emotionLabel": self.emotion.label if self.emotion else None,
                    "audioId": top.audio_id if top else None,
                    "audioVersion": top.version if top else None,
                    "audioScore": top.score if top else None,
                    "audioRationale": top.rationale if top else None,
                    "rulesVersion": (
                        self.recommendations.rules_version if self.recommendations else None
                    ),
                    "catalogVersion": (
                        self.recommendations.catalog_version if self.recommendations else None
                    ),
                },
            )
            self._set_state(SessionState.INTERVENTION_RUNNING, "用户确认播放声景")
        elif action is InterventionAction.DECLINE:
            self._require(SessionState.RELAXATION_SUGGESTED, action)
            self.engine.mark_declined(self.clock)
            self._log(
                "intervention_declined",
                {
                    "reason": reason,
                    "declineCount": self.engine.decline_count,
                    "cooldownSeconds": self.settings.decline_cooldown_seconds,
                    "silencedForSession": self.engine.silenced,
                },
            )
            self._set_state(
                SessionState.STEADY,
                "用户选择暂不播放"
                + (
                    "，本次会话不再主动提示"
                    if self.engine.silenced
                    else f"，{self.settings.decline_cooldown_seconds:.0f}s 内不再询问"
                ),
            )
        elif action is InterventionAction.PAUSE:
            self._require(SessionState.INTERVENTION_RUNNING, action)
            self.intervention_paused = True
            self._log("playback_paused", {"elapsedSeconds": self._elapsed(elapsed_seconds)})
        elif action is InterventionAction.RESUME:
            self._require(SessionState.INTERVENTION_RUNNING, action)
            self.intervention_paused = False
            self._log("playback_resumed", {"elapsedSeconds": self._elapsed(elapsed_seconds)})
        elif action is InterventionAction.STOP:
            self._require(SessionState.INTERVENTION_RUNNING, action)
            self.stop_reason = reason or "用户主动停止"
            self._log(
                "intervention_stopped",
                {
                    "reason": self.stop_reason,
                    "elapsedSeconds": self._elapsed(elapsed_seconds),
                    "soundscapeVersion": self.soundscape_version,
                },
            )
            self._enter_post_session("用户主动停止播放，进入复测")
        elif action is InterventionAction.FINISH:
            self._require(SessionState.INTERVENTION_RUNNING, action)
            self._finish_playback(elapsed_seconds)
        else:  # pragma: no cover - 枚举已穷举
            raise SessionError(f"不支持的播放操作：{action}")
        return self.view()

    def submit_self_report(self, report: SelfReportRequest) -> SessionView:
        """受试者本人提交自评。

        只允许在复测阶段、且只能提交一次。操作端没有对应接口——
        自评如果由操作者代填，就不再是"受试者的主观报告"，后面的
        算法与主观一致性分析也失去意义。
        """
        if self.state is not SessionState.POST_SESSION:
            raise SessionError("自评只能在复测阶段提交")
        if self.trend is None:
            # 复测没跑完就提交，结果评估只能拿到 0 条样本，必然判"数据不足"。
            # 与其收一份注定无效的自评，不如等复测结束再开放。
            raise SessionError("复测尚未完成，请稍候再提交自评")
        if self.self_report is not None:
            raise SessionError("自评已提交，不能修改")
        self.self_report = report.model_dump()
        self._log(
            "self_report",
            {
                **report.model_dump(),
                "channel": "subject",
                "submittedAt": round(self.clock, 2),
            },
        )
        if self.trend is None:
            self.trend = self.engine.evaluate_trend(self.retest_scores, self.trigger_score)
            self._log(
                "retest_completed",
                {"trend": self.trend.value, "samples": len(self.retest_scores)},
            )
        self._finalize_outcome()
        self._set_state(SessionState.ENDED, "会话结束")
        self._log(
            "session_ended",
            {
                "trend": self.trend.value,
                "selfReport": report.model_dump(),
                "soundscapeVersion": self.soundscape_version,
                "stopReason": self.stop_reason,
                "frames": self.frames_total,
            },
        )
        return self.view()

    def self_report_meta(self) -> dict:
        """受试者自评页的元信息。

        刻意不返回放松档位、推荐音频或结果判定——受试者一旦看到
        算法结论，自评就不再独立，后续"算法 vs 主观"的对照也失效。
        """
        submitted = self.self_report is not None
        available = (
            self.state is SessionState.POST_SESSION
            and self.trend is not None
            and not submitted
        )
        if submitted:
            note = "自评已提交，不能修改。"
        elif self.state is SessionState.POST_SESSION and self.trend is None:
            note = "正在复测，复测完成后即可填写。"
        elif self.state is SessionState.POST_SESSION:
            note = "请根据刚才的真实感受作答，提交后不能修改。"
        elif self.state is SessionState.ENDED:
            note = "本次会话已结束，自评入口已关闭。"
        else:
            note = "请先完成本次声景体验，复测阶段再填写自评。"
        return {
            "available": available,
            "submitted": submitted,
            "state": self.state.value,
            "scenarioTitle": self.scenario.title,
            "questions": {
                "tension": "刚才的紧张程度（0 完全放松，10 非常紧张）",
                "comfort": "刚才的舒适程度（0 很不舒服，10 非常舒适）",
                "willingness": "再次使用的意愿（0 不愿意，10 非常愿意）",
                "discomfort": "如有不适，请简要描述（可留空）",
            },
            "note": note,
            "disclaimer": "仅用于本次体验记录，不做诊断，不承诺疗效。",
        }

    def close(self, reason: str = "会话被关闭") -> SessionView:
        if self.state is SessionState.ENDED:
            return self.view()
        self._finalize_outcome()
        alarm = self.alarm.snapshot()
        if alarm.active:
            # 结束时仍未解除的报警必须留痕：这不是"关闭会话就没事了"。
            self._log(
                "alarm_at_session_end",
                {
                    "title": alarm.title,
                    "severity": alarm.severity.value if alarm.severity else None,
                    "reasons": alarm.reasons,
                    "acknowledged": alarm.acknowledged,
                    "activeRuleIds": alarm.active_rule_ids,
                    "note": "会话结束时报警仍未解除，已停止监测",
                },
            )
        self._set_state(SessionState.ENDED, reason)
        self._log(
            "session_ended",
            {"trend": self.trend.value if self.trend else None, "frames": self.frames_total},
        )
        return self.view()

    # ------------------------------------------------------------------ 报警 ----
    def _update_alarm(self, frame: VitalFrame | None, gate: QualityGate, dt: float) -> None:
        """每帧评估绝对危险值。

        和放松提示的三点不同：
        1. 不看会话状态——基线期、播放期、复测期都要评估；
        2. 不看冷却与静音——用户拒绝的是"放音乐"，不是"别告诉我心率 160"；
        3. 数据不可用时不累计、不清除，已报出的报警只能由有效数据解除。
        """
        valid = frame is not None and gate is QualityGate.OK
        events = self.alarm.update(
            frame.heartRateBpm if frame is not None else None,
            frame.hrvRmssd if frame is not None else None,
            valid,
            self.clock,
            dt,
        )
        if not events:
            return

        snap = self.alarm.snapshot()
        for event in events:
            payload = event.to_dict()
            payload.update(
                {
                    "title": snap.title,
                    "message": snap.message,
                    "advice": snap.advice,
                    "activeRuleIds": snap.active_rule_ids,
                    "heartRateBpm": frame.heartRateBpm if frame is not None else None,
                    "hrvRmssd": frame.hrvRmssd if frame is not None else None,
                    "signalQuality": frame.signalQuality if frame is not None else None,
                    "motionLevel": frame.motionLevel if frame is not None else None,
                    "dataSource": self.source_mode.value,
                }
            )
            self._log(f"alarm_{event.kind}", payload)

        # 危急报警优先于播放：先把声景暂停，让人能处理报警。
        # 不自动恢复播放——解除警报后让用户自己决定要不要继续。
        if (
            snap.severity is AlarmSeverity.CRITICAL
            and self.state is SessionState.INTERVENTION_RUNNING
            and not self.intervention_paused
        ):
            self.intervention_paused = True
            self._log(
                "intervention_paused_by_alarm",
                {
                    "reason": "危急报警触发，自动暂停声景",
                    "alarmTitle": snap.title,
                    "activeRuleIds": snap.active_rule_ids,
                },
            )

    def acknowledge_alarm(self) -> SessionView:
        """确认报警：只关闭声音提醒，报警状态保持到数据证明解除。"""
        event = self.alarm.acknowledge(self.clock)
        if event is not None:
            snap = self.alarm.snapshot()
            payload = event.to_dict()
            payload.update(
                {
                    "title": snap.title,
                    "activeRuleIds": snap.active_rule_ids,
                    "note": "已确认，报警仍保持到指标回到安全范围",
                }
            )
            self._log("alarm_acknowledged", payload)
        return self.view()

    # ------------------------------------------------------------------ 情绪 ----
    def _update_emotion(self, assessment: Assessment | None) -> None:
        """用本帧的 Assessment 更新放松度与推荐。

        规则：
        1. 基线未建立或数据不可用 → 清空，界面显示"数据不足"，绝不猜；
        2. 否则直接用 Assessment 里那个 ``StateVector``——它和压力分同源，
           不接受第二套 z 聚合口径；
        3. 档位变化或满 ``emotion_snapshot_every`` 秒落一条日志（降采样）。
        """
        if assessment is None or not assessment.data_available or assessment.vector is None:
            self.emotion = None
            self.recommendations = None
            self._last_emotion_label = None
            return

        emotion = classify(
            assessment.vector, self.settings, previous_label=self._last_emotion_label
        )
        result = recommend(
            emotion,
            self.settings,
            limit=self.settings.emotion_recommend_top_n,
            recently_played=frozenset(self.played_audio),
        )

        changed = emotion.label != self._last_emotion_label
        self.emotion = emotion
        self.recommendations = result
        # 播放开始之后的档位轨迹：用来回答"他是不是一直紧张着没缓解"。
        if self.state in (
            SessionState.INTERVENTION_RUNNING,
            SessionState.POST_SESSION,
        ):
            self.post_playback_labels.append(emotion.label)
        if changed or self.clock - self._last_emotion_log_at >= self.settings.emotion_snapshot_every:
            self._last_emotion_log_at = self.clock
            self._last_emotion_label = emotion.label
            payload = {
                "clock": round(self.clock, 2),
                "phase": self.state.value,
                "changed": changed,
                "zscores": assessment.vector.zscores,
                "stress": assessment.vector.stress,
                "vector": assessment.vector.to_dict(),
            }
            payload.update(emotion.to_dict())
            if result.top is not None:
                payload["recommended"] = {
                    "audioId": result.top.audio_id,
                    "levelZh": result.top.level_zh,
                    "calmness": result.top.calmness,
                    "score": result.top.score,
                    "reason": result.top.rationale,
                }
                payload["recommendationItems"] = [item.to_dict() for item in result.items]
                payload["recommendationFallback"] = result.fallback
                payload["rulesVersion"] = result.rules_version
                payload["catalogVersion"] = result.catalog_version
            self._log("emotion_updated", payload)

    def emotion_view(self) -> dict:
        """``GET /sessions/{id}/relaxation`` 的返回：放松度 + 推荐，C 组直接渲染。"""
        note = (
            "个人基线尚未建立，暂不判断放松程度"
            if self.baseline is None
            else "当前数据不可用，已停止判断"
        )
        payload: dict = {
            "sessionId": self.id,
            "clock": round(self.clock, 2),
            "state": self.state.value,
            "available": self.emotion is not None,
            "algorithmVersion": ALGORITHM_VERSION,
            "disclaimer": disclaimer(),
        }
        if self.emotion is None:
            payload.update(
                {
                    "relaxation": None,
                    "recommendation": None,
                    "note": note,
                    "qualityGate": self._current_gate().value,
                    "qualityGateTitle": self._current_gate_title(),
                    "qualityReason": self._current_quality_reason(),
                }
            )
            return payload
        payload["relaxation"] = self.emotion.to_dict()
        payload["recommendation"] = (
            self.recommendations.to_dict() if self.recommendations is not None else None
        )
        payload["note"] = "放松度与推荐均由规则计算，可复述、可复现，不做诊断。"
        return payload

    # ------------------------------------------------------- 门禁信息（视图用）----
    def _finalize_outcome(self) -> None:
        """算出本次会话的观察结果并落日志（只算一次）。

        与 ``trend`` 分开：trend 只说"趋势变没变"，outcome 还要回答
        "能不能据此评价这个人"。模拟数据一律 ``conclusive=False``。
        """
        if self._outcome_logged:
            return
        self._outcome_logged = True
        self.outcome = evaluate_outcome(
            settings=self.settings,
            played=self.accepted_at is not None,
            trend=self.trend,
            trigger_score=self.trigger_score,
            stress_before=self.pre_stress_avg,
            relaxation_before=self.pre_relaxation_avg,
            relaxation_after=(
                sum(self.retest_relaxations) / len(self.retest_relaxations)
                if self.retest_relaxations
                else None
            ),
            retest_scores=self.retest_scores,
            post_playback_labels=self.post_playback_labels,
            source_mode=self.source_mode,
            playback_coupled=self.scenario.playback_coupled,
            has_recovery_phase=self.scenario.has_recovery_phase,
        )
        self._log(
            "session_outcome",
            {
                **self.outcome.to_dict(),
                "profileId": self.profile.id,
                "scenario": self.scenario.key,
                "sourceMode": self.source_mode.value,
                "negativeLabels": sorted(NEGATIVE_LABELS),
            },
        )

    def outcome_view(self) -> dict:
        """``GET /sessions/{id}/outcome`` 的返回。"""
        payload: dict = {
            "sessionId": self.id,
            "profileId": self.profile.id,
            "scenario": self.scenario.key,
            "scenarioTitle": self.scenario.title,
            "sourceMode": self.source_mode.value,
            "state": self.state.value,
            "played": self.accepted_at is not None,
            "playbackCoupled": self.scenario.playback_coupled,
        }
        if self.outcome is None:
            payload["outcome"] = None
            payload["note"] = "会话尚未进入复测，暂无结果"
            return payload
        payload["outcome"] = self.outcome.to_dict()
        return payload

    def _trend_note(self) -> str | None:
        """把复测结论翻译成人话，避免把"场景设定"误读成"钵声没用"。

        这是审核提的"需要信息标识"：sustained_tension 的剧本只有 rest + tension
        两个阶段，播放结束后数据按脚本继续维持紧张，复测当然不改善。
        如果不说明，看起来就像"播放了但没效果"。
        """
        if self.trend is None:
            return None
        trigger = self.trigger_score
        valid = [s for s in self.retest_scores if s is not None]
        mean = sum(valid) / len(valid) if valid else 0.0

        if self.trend is TrendResult.INSUFFICIENT_DATA:
            return f"复测有效样本只有 {len(valid)} 条（少于 5 条），不给趋势结论"

        if self.trend is TrendResult.STEADIER:
            return f"复测压力分均值 {mean:.2f}，明显低于触发时的 {trigger:.2f}"

        # NO_CLEAR_CHANGE：必须说清是"数据没变"还是"本来就不会变"
        parts = [f"复测均值 {mean:.2f}，未低于判定线 {min(trigger - 0.4, self.settings.stress_score_threshold * 0.8):.2f}"]
        if not self.scenario.playback_coupled:
            parts.append(
                "本场景的模拟数据由脚本生成、与播放解耦，播放不会改变后续数值，"
                "所以不改善属于预期，不代表算法失效；"
                "要演示「播放后回落」请用 recover_after_playback 场景"
            )
        elif not self.scenario.has_recovery_phase:
            parts.append("本场景未设计恢复阶段，播放后数据仍维持原水平")
        else:
            parts.append("本场景只设计了部分回落，尚未降到判定线以下")
        return "；".join(parts)

    def _current_gate(self) -> QualityGate:
        # 基线没建起来时，逐帧的质量原因只是"成因"，根本阻塞是基线不可用。
        # 这条必须在没有 Assessment 的那一帧也成立，否则首帧会报错原因。
        if self.baseline is None and self.state is SessionState.DATA_UNAVAILABLE:
            return QualityGate.BASELINE_UNAVAILABLE
        if self.last_assessment is not None:
            return self.last_assessment.gate
        return self._last_gate

    def _current_gate_title(self) -> str:
        return gate_title(self._current_gate())

    def _current_quality_reason(self) -> str | None:
        if self.baseline is None and self.state is SessionState.DATA_UNAVAILABLE:
            return self._baseline_failure_reason or "个人基线尚未建立，无法做任何比较"
        if self.last_assessment is not None:
            return self.last_assessment.quality_reason
        return None

    # ------------------------------------------------------------------ 内部 tick ----
    def _tick_baseline(self, frame: VitalFrame | None, gate: QualityGate, dt: float) -> None:
        self.collector.add(frame, dt, gate)
        if not self.collector.finished:
            return
        model = self.collector.build()
        if model is None:
            ratio = self.collector.valid_ratio
            self._log(
                "baseline_failed",
                {
                    "reason": "有效数据不足",
                    "validRatio": round(ratio, 3),
                    "samples": self.collector.valid_samples,
                    "totalFrames": self.collector.total_frames,
                    "requiredSamples": self.settings.baseline_min_samples,
                    "requiredRatio": self.settings.baseline_min_valid_ratio,
                    "qualityGate": gate.value,
                },
            )
            self._set_state(
                SessionState.DATA_UNAVAILABLE,
                f"基线采集失败：{self.collector.valid_samples}/"
                f"{self.collector.total_frames} 帧有效（{ratio:.0%}），"
                f"未达最低要求，不做任何判断",
            )
            self._baseline_failure_reason = (
                f"基线采集期间 {self.collector.valid_samples}/"
                f"{self.collector.total_frames} 帧有效（{ratio:.0%}），"
                f"低于要求的 {self.settings.baseline_min_valid_ratio:.0%} 与 "
                f"{self.settings.baseline_min_samples} 帧样本"
            )
            return
        self.baseline = model
        self._log("baseline_completed", model.to_dict())
        self._set_state(SessionState.STEADY, "个人基线已建立，开始监测")

    def _reset_emotion_run(self) -> None:
        """清空「某情绪已持续多久」的计时。平静、数据不足、情绪切换时调用。"""
        self.emotion_run_label = None
        self.emotion_run_start = None

    def _emotion_sustained_seconds(self) -> float:
        if self.emotion_run_start is None:
            return 0.0
        return max(0.0, self.clock - self.emotion_run_start)

    def _tick_monitoring(self, assessment: Assessment, dt: float) -> None:
        """监测态：先判情绪，再看它持续多久，最后才决定要不要提示。

        v2.0.0 起触发条件从"压力分越线"改成"某种情绪成立并持续"。
        理由：产品动作是「先告知是哪种情绪，再从对应分类播放音声」，
        情绪本身就是触发条件；压力分降级为展示与追溯用的指标。

        三条不可让的约束：
        1. **只有紧张与偏紧才主动提示**（规则表的 suggest=false 表示只给候选不打扰）；
        2. 档位一变就重新计时，跨档抖动不能累加成一次触发；
        3. 拒绝后的冷却与静音沿用状态机已有策略，不另起一套。
        """
        if not assessment.data_available or self.baseline is None:
            self._reset_emotion_run()
            # 已经在等用户决定时，**数据短暂抖动不能把提示撤掉**：
            # 撤掉之后状态回 steady、冷却到期又弹一次，用户看到的是
            # "弹窗闪一下消失，过一会儿又弹"，比不弹更糟。
            # 质量原因仍会通过 view.qualityGate / qualityReason 报出来。
            if self.state is not SessionState.RELAXATION_SUGGESTED and (
                self.state is not SessionState.DATA_UNAVAILABLE
            ):
                self._set_state(
                    SessionState.DATA_UNAVAILABLE,
                    assessment.quality_reason or "数据不足",
                )
            return

        if self.state is SessionState.DATA_UNAVAILABLE:
            self._set_state(SessionState.STEADY, "数据恢复，继续监测")

        emotion = self.emotion

        # 平和与放松不主动提示——需求是"按程度播放对应音频"，
        # 但已经平和了还弹窗就变成打扰。它们仍会在面板上给出候选，可手动播。
        if emotion is None or not emotion.suggest:
            self._reset_emotion_run()
            return

        # 生命体征报警期间不弹放松建议：一个弹窗都不能保证被看到，
        # 更不能让两个弹窗互相遮挡。报警解除后档位计时重新开始。
        if self.alarm.active:
            self._reset_emotion_run()
            return

        # 已在等待用户决定：不重复提示，但计时保留（用户拒绝后从原处续算）。
        if self.state is SessionState.RELAXATION_SUGGESTED:
            return

        # 档位变了就重新计时。
        if self.emotion_run_label != emotion.label:
            self.emotion_run_label = emotion.label
            self.emotion_run_start = self.clock
            return

        sustained = self._emotion_sustained_seconds()
        if sustained < self.settings.emotion_suggest_seconds:
            return

        # 冷却 / 静音：拒绝过一次就不再打扰（沿用状态机的既有策略）。
        if self.engine.silenced or assessment.cooldown_remaining > 0:
            return

        self.trigger_score = assessment.stress_score
        self.suggested_at = self.clock
        self.suggestion_count += 1
        self.engine.mark_suggested(self.clock)

        top = self.recommendations.top if self.recommendations else None
        # 提示语先说放松程度，再说放哪一档音频——顺序是需求的一部分。
        reason = (
            f"检测到持续「{emotion.display}」{sustained:.0f} 秒"
            f"（放松度 {emotion.relaxation:+.2f}）"
        )
        if top is None:
            reason += "，但对应音频档暂无可用素材，仅提示不做播放"
        self.suggest_reason = reason
        self._reset_emotion_run()

        payload = {
            "reason": reason,
            "relaxationKey": emotion.label,
            "relaxationLabel": emotion.display,
            "relaxationLevel": emotion.level,
            # 标量叫 Value，下面 emotion.to_dict() 占 "relaxation" 放详情，
            # 两个同名会互相覆盖（这里踩过一次）。
            "relaxationValue": emotion.relaxation,
            "relaxationSustainedSeconds": round(sustained, 1),
            "targetCalmness": emotion.target_calmness,
            "stressScore": assessment.stress_score,
            "adverseMetrics": assessment.adverse_metrics,
            "tensionSeconds": assessment.tension_seconds,
            "zscores": assessment.zscores,
            "dataSource": self.source_mode.value,
        }
        if assessment.vector is not None:
            payload["vector"] = assessment.vector.to_dict()
        # 触发时的判定与推荐一并冻结进日志，事后能解释"为什么放这一段"。
        payload["relaxation"] = emotion.to_dict()
        if self.recommendations is not None:
            payload["recommendation"] = self.recommendations.to_dict()
        self._log("intervention_suggested", payload)
        self._set_state(SessionState.RELAXATION_SUGGESTED, reason)

    def _tick_intervention(self, assessment: Assessment, dt: float) -> None:
        """播放期间照常评估，并在每首结束时做一次节点评估与换曲。

        复测不打断播放：节点评估只看最近窗口，颂钵不停、背景不断，
        听感上只是"这一段换了音色"，这也是把自然声垫在下面的原因。
        """
        if self.intervention_paused:
            return
        self.intervention_elapsed += dt
        if self.intervention_elapsed - self.round_started_at >= self.intervention_seconds:
            self._finish_round(assessment)

    def _finish_round(self, assessment: Assessment) -> None:
        """一首播完：记节点评估；到轮数就收尾，否则换下一首。"""
        window = list(self.recent_stress)[-5:] or [assessment.stress_score]
        entry = {
            "round": self.playback_round,
            "atSeconds": round(self.intervention_elapsed, 1),
            "audioId": self.current_audio_id,
            "level": self.emotion.label if self.emotion else None,
            "levelZh": self.emotion.label_zh if self.emotion else None,
            "calmness": (self.current_audio or {}).get("calmness"),
            "stress": round(sum(window) / len(window), 3),
            "relaxation": round(self.emotion.relaxation, 3) if self.emotion else None,
            "samples": len(self.recent_stress),
        }
        self.round_logs.append(entry)
        self._log("playback_round_completed", entry)

        if self.playback_round >= self.settings.session_rounds:
            self._finish_playback()
            return

        self.playback_round += 1
        self.round_started_at = self.intervention_elapsed
        self._advance_audio()

    def _advance_audio(self) -> None:
        """换下一首：优先取不是刚播过的那一条。

        推荐是逐帧重算的，`recommendations.items` 里可能仍是刚播完的那首
        （只扣了 0.15 重复分，未必掉出第一），所以要显式跳过。
        真找不到替代就保持当前曲继续放，不能让播放中断。
        """
        items = list(self.recommendations.items) if self.recommendations else []
        pick = next((i for i in items if i.audio_id != self.current_audio_id), None)
        if pick is None:
            return
        self.played_audio.add(pick.audio_id)
        self.current_audio = pick.to_dict()
        self.current_audio_id = pick.audio_id
        self._log(
            "playback_round_started",
            {
                "round": self.playback_round,
                "atSeconds": round(self.intervention_elapsed, 1),
                "audioId": pick.audio_id,
                "levelZh": pick.level_zh,
                "calmness": pick.calmness,
                "score": pick.score,
                "why": pick.rationale,
            },
        )

    def _tick_post_session(self, assessment: Assessment, dt: float) -> None:
        if assessment.data_available:
            self.retest_scores.append(assessment.stress_score)
            if self.emotion is not None:
                self.retest_relaxations.append(self.emotion.relaxation)
        self.retest_elapsed += dt
        if self.trend is None and self.retest_elapsed >= self.settings.post_session_retest_seconds:
            self.trend = self.engine.evaluate_trend(self.retest_scores, self.trigger_score)
            self._log(
                "retest_completed",
                {
                    "trend": self.trend.value,
                    "samples": len(self.retest_scores),
                    "triggerScore": self.trigger_score,
                    "retestMean": (
                        round(sum(self.retest_scores) / len(self.retest_scores), 3)
                        if self.retest_scores
                        else None
                    ),
                    # 记录"为什么是这个结论"，避免事后把场景设定当成疗效结论
                    "note": self._trend_note(),
                    "playbackCoupledToData": self.scenario.playback_coupled,
                    "scenario": self.scenario.key,
                },
            )
            self._finalize_outcome()

    def _finish_playback(self, elapsed_seconds: float | None = None) -> None:
        self._log(
            "playback_finished",
            {
                "elapsedSeconds": self._elapsed(elapsed_seconds),
                # 计划时长是一整轮：单首 × 轮数
                "plannedSeconds": self.intervention_seconds * self.settings.session_rounds,
                "singleTrackSeconds": self.intervention_seconds,
                "rounds": self.playback_round,
                "roundLogs": self.round_logs,
                "soundscapeVersion": self.soundscape_version,
            },
        )
        self._enter_post_session("声景播放完成，进入复测")

    def _enter_post_session(self, reason: str) -> None:
        self.engine.reset_tension()
        self.retest_elapsed = 0.0
        self.retest_scores.clear()
        self.retest_relaxations.clear()
        self._set_state(SessionState.POST_SESSION, reason)

    # ------------------------------------------------------------------ 数据源 ----
    def _acquire_frame(self) -> VitalFrame | None:
        if self.hub is None or self.source_mode is SourceMode.SIMULATION:
            return self.sim.frame()

        frame, received_at = self.hub.latest()
        if frame is None:
            return None
        if (
            received_at is not None
            and time.monotonic() - received_at > self.settings.frame_timeout_seconds
        ):
            # A 组数据断流，按断连处理，判定为数据不足而不是拿旧值继续判断。
            return disconnected_frame(frame)

        if self.source_mode is SourceMode.RADAR_PLUS_SIMULATION:
            return self._merge_hybrid(frame)
        return sanitize(frame)

    def _merge_hybrid(self, radar_frame: VitalFrame) -> VitalFrame:
        """混合模式：雷达有的用雷达，雷达没有的用模拟值，并逐字段标来源。"""
        data = radar_frame.model_dump()
        sources = dict(data.get("fieldSources") or {})
        sim_frame = self.sim.frame()
        for name in METRIC_FIELDS:
            if data.get(name) is None:
                value = getattr(sim_frame, name)
                if value is not None:
                    data[name] = value
                    sources[name] = "simulation"
        data["fieldSources"] = sources
        data["scenario"] = self.scenario.key
        return VitalFrame(**data)

    # ------------------------------------------------------------------ 日志 ----
    def _log(self, event_type: str, payload: dict) -> None:
        self.events_count += 1
        self.store.append(self.id, event_type, payload)

    def _log_frame(self, frame: VitalFrame | None, gate: QualityGate) -> None:
        self._frame_log_counter += 1
        gate_changed = gate is not self._last_gate
        if not gate_changed and self._frame_log_counter % _FRAME_LOG_EVERY != 0:
            return
        self._last_gate = gate
        payload = {
            "phase": self.state.value,
            "qualityGate": gate.value,
            "clock": round(self.clock, 2),
        }
        if frame is not None:
            payload.update(
                {
                    "timestamp": frame.timestamp,
                    "sourceMode": frame.sourceMode.value,
                    "respBpm": frame.respBpm,
                    "heartRateBpm": frame.heartRateBpm,
                    "hrvRmssd": frame.hrvRmssd,
                    "edaUs": frame.edaUs,
                    "motionLevel": frame.motionLevel,
                    "signalQuality": frame.signalQuality,
                    "deviceStatus": frame.deviceStatus.value,
                    "fieldSources": frame.fieldSources,
                }
            )
        self._log("frame", payload)

    def _set_state(self, new: SessionState, reason: str) -> None:
        if new is self.state:
            return
        old = self.state
        self.state = new
        self.visited.add(new.value)
        payload = {
            "from": old.value,
            "to": new.value,
            "reason": reason,
            "clock": round(self.clock, 2),
        }
        if self.last_assessment is not None:
            payload["stressScore"] = self.last_assessment.stress_score
            payload["adverseMetrics"] = self.last_assessment.adverse_metrics
            payload["tensionSeconds"] = self.last_assessment.tension_seconds
        self._log("state_changed", payload)

    # ------------------------------------------------------------------ 视图 ----
    def view(self) -> SessionView:
        intervention_elapsed = (
            self.intervention_elapsed if self.state is SessionState.INTERVENTION_RUNNING else None
        )
        round_remaining = None
        if self.state is SessionState.INTERVENTION_RUNNING and self.playback_round:
            round_remaining = max(
                0.0, self.intervention_seconds - (self.intervention_elapsed - self.round_started_at)
            )
        emotion = self.emotion
        rec = self.recommendations
        top = rec.top if rec is not None else None
        vector = emotion.vector if emotion is not None else None
        alarm = self.alarm.snapshot()
        return SessionView(
            id=self.id,
            state=self.state,
            sourceMode=self.source_mode,
            scenario=self.scenario.key,
            scenarioTitle=self.scenario.title,
            profileId=self.profile.id,
            clock=round(self.clock, 2),
            baselineProgress=round(self.collector.progress, 3),
            baselineReady=self.baseline is not None,
            baselineSamples=self.collector.total_frames,
            qualityGate=self._current_gate(),
            qualityReason=self._current_quality_reason(),
            qualityGateTitle=self._current_gate_title(),
            tensionSeconds=self.engine.tension_seconds,
            adverseMetrics=self.last_assessment.adverse_metrics if self.last_assessment else [],
            stressScore=self.last_assessment.stress_score if self.last_assessment else 0.0,
            stressScoreFromVector=vector.stress if vector is not None else 0.0,
            interventionElapsed=intervention_elapsed,
            interventionSeconds=self.intervention_seconds,
            playbackRound=self.playback_round,
            playbackRoundTotal=self.settings.session_rounds,
            roundSecondsRemaining=(
                round(round_remaining, 1) if round_remaining is not None else None
            ),
            currentAudio=self.current_audio,
            roundLogs=list(self.round_logs),
            suggestedAt=self.suggested_at,
            suggestionCount=self.suggestion_count,
            trend=self.trend,
            algorithmVersion=ALGORITHM_VERSION,
            soundscapeVersion=self.soundscape_version,
            events=self.events_count,
            relaxationLevel=emotion.level if emotion else 2,
            relaxationLabel=emotion.display if emotion else None,
            relaxationKey=emotion.label if emotion else None,
            relaxation=emotion.relaxation if emotion else 0.0,
            relaxationSummary=emotion.summary if emotion else None,
            relaxationRule=emotion.rule if emotion else None,
            emotionConfidence=emotion.confidence if emotion else 0.0,
            emotionDrivers=emotion.drivers if emotion else [],
            emotionAgreement=vector.agreement if vector else 0.0,
            emotionStability=vector.stability if vector else 0.0,
            targetCalmness=emotion.target_calmness if emotion else 0.5,
            targetFrequencyHz=emotion.target_frequency_hz if emotion else None,
            # 平和与放松只给候选、不弹窗，用 suggest 区分
            relaxationSuggest=emotion.suggest if emotion else False,
            relaxationSustainedSeconds=round(self._emotion_sustained_seconds(), 1),
            relaxationSuggestAfterSeconds=self.settings.emotion_suggest_seconds,
            suggestReason=self.suggest_reason,
            alarmActive=alarm.active,
            alarmSeverity=alarm.severity.value if alarm.severity else None,
            alarmTitle=alarm.title,
            alarmMessage=alarm.message,
            alarmAdvice=alarm.advice,
            alarmReasons=alarm.reasons,
            alarmTriggeredAt=alarm.triggered_at,
            alarmAcknowledged=alarm.acknowledged,
            alarmDataStale=alarm.data_stale,
            alarmCount=alarm.count,
            alarmRulesVersion=alarm.rules_version,
            alarmDisclaimer=alarm.disclaimer,
            selfReportPath=f"/self-report/{self.self_report_token}",
            selfReportSubmitted=self.self_report is not None,
            selfReportValues=self.self_report,
            recommendedAudioId=top.audio_id if top else None,
            recommendedAudioVersion=top.version if top else None,
            recommendations=[item.to_dict() for item in rec.items] if rec else [],
            recommendationRulesVersion=rec.rules_version if rec else None,
            audioCatalogVersion=rec.catalog_version if rec else None,
            recommendationFallback=rec.fallback if rec else False,
            emotionDisclaimer=disclaimer(),
            latestFrame=self.last_frame,
            baselineCenter=self.baseline.center if self.baseline is not None else None,
            scenarioPhase=self.sim.phase_name,
            dataIsSimulated=self.source_mode is not SourceMode.RADAR,
            scenarioExpectedEmotions=list(self.scenario.expected_emotions),
            scenarioDataNote=self.scenario.data_note or None,
            playbackCoupledToData=self.scenario.playback_coupled,
            trendNote=self._trend_note(),
            zscoresClipped=[
                name
                for name, value in (self.last_assessment.zscores.items() if self.last_assessment else [])
                if abs(value) >= self.settings.z_clip - 1e-9
            ],
            outcomeVerdict=self.outcome.verdict if self.outcome else None,
            outcomeVerdictText=(
                VERDICT_TEXT.get(self.outcome.verdict) if self.outcome else None
            ),
            outcomeConclusive=self.outcome.conclusive if self.outcome else None,
            outcomeReasons=self.outcome.reasons if self.outcome else [],
            outcomeRelaxationDelta=(
                self.outcome.relaxation_delta if self.outcome else None
            ),
            outcomeConfidence=self.outcome.confidence if self.outcome else 0.0,
            needsFollowUp=self.outcome.needs_follow_up if self.outcome else False,
        )

    # ------------------------------------------------------------------ 工具 ----
    def _elapsed(self, reported: float | None) -> float:
        return round(reported if reported is not None else self.intervention_elapsed, 2)

    def _require(self, expected: SessionState, action: InterventionAction) -> None:
        if self.state is not expected:
            raise SessionError(
                f"当前状态 {self.state.value} 不允许操作 {action.value}（需要 {expected.value}）"
            )
