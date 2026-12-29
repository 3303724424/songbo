"""会话编排。

一个 Session 就是一次完整会话：基线 → 判断 → 建议 → 播放 → 复测 → 自评 → 结束。
每 tick 由外部时钟驱动（生产环境是 1s 定时器，联调/回放时手动推进），
所以状态机可以脱离 Web 框架单独测试。
"""

from __future__ import annotations

import time
import statistics
from collections import deque

from . import ALGORITHM_VERSION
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
from .scenarios import Scenario
from .schemas import (
    BaselineSelfReportRequest,
    DeviceStatus,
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
    SessionState.INTERVENTION_GUIDING,
    SessionState.INTERVENTION_RUNNING,
    SessionState.INTERVENTION_RETESTING,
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
        store: SessionLogStore,
        source_mode: SourceMode = SourceMode.SIMULATION,
        hub: FrameHub | None = None,
        intervention_seconds: float | None = None,
        soundscape_id: str | None = None,
        soundscape_version: str | None = None,
        operator: str | None = None,
        seed: int | None = None,
        data_mode: str = "simulated_device",
        questionnaire: dict | None = None,
        background_kind: str = "nature",
        background_volume: float = 0.22,
        total_seconds: float | None = None,
    ) -> None:
        self.id = session_id
        self.total_seconds = total_seconds
        self.tension_timeline = []
        self.heart_rate_timeline = []
        self.live_heart_rate_timeline: deque[dict] = deque(maxlen=180)
        self.next_retest_at = settings.continuous_playback_retest_interval_seconds
        self.settings = settings
        self.scenario = scenario
        self.source_mode = source_mode
        self.store = store
        self.hub = hub
        self.intervention_seconds = intervention_seconds or settings.intervention_seconds
        self.soundscape_id = soundscape_id
        self.soundscape_version = soundscape_version
        self.operator = operator
        self.data_mode = data_mode
        self.questionnaire = questionnaire or {}
        self.background_kind = background_kind
        self.background_volume = background_volume

        self.sim = Simulator(scenario, source_mode=source_mode, seed=seed)
        self.collector = BaselineCollector(settings)
        self.engine = StateEngine(settings)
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
        self.continuous_retest_elapsed = 0.0
        self.continuous_retest_heart_rates: list[float] = []
        self.continuous_retest_cycle = 0
        self.suggested_at: float | None = None
        self.suggestion_count = 0
        self.trigger_score = 0.0
        self.accepted_at: float | None = None
        # 就医提示：从确认播放那一刻起算，只对配置了 medical_alert 的场景生效。
        self.medical_alert_at: float | None = None

        self.retest_elapsed = 0.0
        self.retest_scores: list[float] = []
        self.trend: TrendResult | None = None
        self.baseline_self_report: BaselineSelfReportRequest | None = None
        self.self_report: SelfReportRequest | None = None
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
                "sourceMode": source_mode.value,
                "algorithmVersion": ALGORITHM_VERSION,
                "soundscapeId": soundscape_id,
                "soundscapeVersion": soundscape_version,
                "operator": operator,
                "interventionSeconds": self.intervention_seconds,
                "dataMode": self.data_mode,
                "questionnaire": self.questionnaire,
                "backgroundKind": self.background_kind,
                "backgroundVolume": self.background_volume,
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
        if self.total_seconds is not None and self.clock >= self.total_seconds:
            self._set_state(SessionState.ENDED, "所选体验时长已完成")
            return self.view()
        # 基线采集期间场景时间轴不推进：场景描述的是"基线之后"的状态变化。
        self.sim.advance(
            dt, self.visited, advance_phases=self.state is not SessionState.BASELINE_COLLECTING
        )
        frame = self._acquire_frame()
        self.last_frame = frame
        self.frames_total += 1
        gate = self.engine.quality_gate(frame, self.clock, None)
        self._log_frame(frame, gate)
        if self.source_mode is SourceMode.PPG and self.data_mode == 'real_device':
            self._record_live_heart_rate(frame)
        if self.total_seconds is not None and self.data_mode != 'questionnaire':
            bpm = frame.heartRateBpm if frame is not None and gate is QualityGate.OK else None
            bpm_source = None
            if frame is not None and frame.sourceMode is SourceMode.PPG:
                # 记录设备心率只需要心率有效，不必等 HRV 积累完成。
                if (gate in (QualityGate.OK, QualityGate.FIELD_MISSING)
                        and frame.deviceHeartRateBpm is not None):
                    bpm = frame.deviceHeartRateBpm
                    bpm_source = 'device'
                elif bpm is not None:
                    bpm_source = 'ppg_estimate'
            point = {'at': round(self.clock, 2),
                     'bpm': bpm,
                     'source': self.data_mode, 'phase': self.state.value}
            if bpm_source is not None:
                point['bpmSource'] = bpm_source
            self.heart_rate_timeline.append(point)
            self._log('heart_rate_sample', point)

        if self.state is SessionState.BASELINE_COLLECTING:
            self._update_emotion(None)
            self._tick_baseline(frame, gate, dt)
            return self.view()

        # 关键：每帧**只评估一次**。压力分、情绪、推荐全部读这一个 Assessment，
        # 不再各算一遍——否则三者会各自漂移，出现"情绪平静但压力分满格"。
        assessment = self.engine.assess(frame, self.baseline, self.clock, dt, None)
        self.last_assessment = assessment
        self._update_emotion(assessment)

        if self.total_seconds is not None and assessment.data_available:
            if not self.tension_timeline or self.clock - self.tension_timeline[-1]['at'] >= 20:
                self.tension_timeline.append({'at': self.clock, 'tension': round(max(0, min(10, assessment.stress_score * 2)), 1), 'event': self.state.value, 'source': self.data_mode})

        if self.state is SessionState.INTERVENTION_GUIDING:
            # 人声引导期间仍采集/计算心率，但绝不推进颂钵播放时钟，也不重新触发推荐。
            pass
        elif self.state is SessionState.INTERVENTION_RUNNING:
            self._tick_intervention(assessment, dt)
        elif self.state is SessionState.INTERVENTION_RETESTING:
            self._tick_continuous_retest(assessment, dt)
        elif self.state is SessionState.POST_SESSION:
            self._tick_post_session(assessment, dt)
        else:
            self._tick_monitoring(assessment, dt)

        self._check_medical_alert()
        return self.view()

    # ------------------------------------------------------------------ 用户操作 ----
    def intervention(
        self,
        action: InterventionAction,
        reason: str | None = None,
        elapsed_seconds: float | None = None,
        with_voice_guide: bool = False,
    ) -> SessionView:
        if action is InterventionAction.ACCEPT:
            self._require(SessionState.RELAXATION_SUGGESTED, action)
            self.intervention_elapsed = 0.0
            self.intervention_paused = False
            self.accepted_at = self.clock
            top = self.recommendations.top if self.recommendations else None
            if top is not None:
                # 推荐音频记进"放过"，下次降权；同时把编号写进播放日志。
                self.played_audio.add(top.audio_id)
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
            self._set_state(
                SessionState.INTERVENTION_GUIDING if with_voice_guide else SessionState.INTERVENTION_RUNNING,
                "正在播放人声引导，颂钵计时尚未开始" if with_voice_guide else "用户确认播放声景",
            )
        elif action is InterventionAction.BASELINE_COMPLETE:
            if self.total_seconds is not None and self.clock < 180:
                raise SessionError("个人基线需要采集满 180 秒")
            # 人声引导期间后端一直处于基线采集态；引导结束时由客户端通知
            # 本轮基线窗口已完成，立即生成推荐，不再等待 180 秒。
            if self.state not in (
                SessionState.BASELINE_COLLECTING,
                SessionState.STEADY,
                SessionState.RELAXATION_SUGGESTED,
            ):
                raise SessionError(f"操作 {action.value} 仅允许在基线采集或监测阶段执行")
            if self.state is SessionState.RELAXATION_SUGGESTED and self.baseline is not None:
                return self.view()
            model = self.collector.build()
            if model is None:
                raise SessionError(
                    f"引导期间有效数据不足：{self.collector.valid_samples} 帧，"
                    f"至少需要 {self.settings.baseline_min_samples} 帧"
                )
            self.baseline = model
            self._log("baseline_completed", {**model.to_dict(), "duringVoiceGuide": True})
            assessment = (
                self.engine.assess(self.last_frame, self.baseline, self.clock, 0.0, None)
                if self.last_frame is not None else None
            )
            self.last_assessment = assessment
            self._update_emotion(assessment)
            self.trigger_score = assessment.stress_score if assessment else 0.0
            self.suggested_at = self.clock
            self.suggestion_count += 1
            self.suggest_reason = "人声引导期间已完成个人基线，生成初始颂钵推荐"
            self._log(
                "intervention_suggested",
                {
                    "reason": self.suggest_reason,
                    "emotionLabel": self.emotion.label if self.emotion else None,
                    "stressScore": self.trigger_score,
                    "dataSource": self.source_mode.value,
                    "recommendation": self.recommendations.to_dict() if self.recommendations else None,
                    "duringVoiceGuide": True,
                },
            )
            self._set_state(SessionState.RELAXATION_SUGGESTED, self.suggest_reason)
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
            if self.state is not SessionState.INTERVENTION_RETESTING:
                self._require(SessionState.INTERVENTION_RUNNING, action)
            self.intervention_paused = True
            self._log("playback_paused", {"elapsedSeconds": self._elapsed(elapsed_seconds)})
        elif action is InterventionAction.RESUME:
            if self.state is SessionState.INTERVENTION_GUIDING:
                self.intervention_paused = False
                self._log("voice_guide_finished", {"elapsedSeconds": 0.0})
                self._set_state(SessionState.INTERVENTION_RUNNING, "人声引导结束，开始播放颂钵")
                return self.view()
            if self.state is not SessionState.INTERVENTION_RETESTING:
                self._require(SessionState.INTERVENTION_RUNNING, action)
            self.intervention_paused = False
            self._log("playback_resumed", {"elapsedSeconds": self._elapsed(elapsed_seconds)})
        elif action is InterventionAction.STOP:
            if self.state not in (
                SessionState.INTERVENTION_GUIDING,
                SessionState.INTERVENTION_RUNNING,
                SessionState.INTERVENTION_RETESTING,
            ):
                raise SessionError(f"操作 {action.value} 仅允许在人声引导、播放或周期复测中执行")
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
        if self.state is not SessionState.POST_SESSION and self.state is not SessionState.ENDED:
            raise SessionError("自评只能在复测阶段或结束阶段提交")
        self.self_report = report
        self._log("self_report", report.model_dump())
        # 用户提交时用截至此刻的全部复测帧重新计算，并将结果冻结为会话结论。
        self.trend = self.engine.evaluate_trend(self.retest_scores, self.trigger_score)
        self._log(
            "retest_finalized",
            {
                "trend": self.trend.value,
                "samples": len(self.retest_scores),
                "note": self._trend_note(),
            },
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

    def submit_baseline_self_report(self, report: BaselineSelfReportRequest) -> SessionView:
        """记录播放前主观感受，但不允许它影响任何实时判定。"""
        allowed = {
            SessionState.BASELINE_COLLECTING,
            SessionState.STEADY,
            SessionState.RELAXATION_SUGGESTED,
        }
        if self.state not in allowed:
            raise SessionError("播放前自评只能在基线采集或播放建议出现前提交")
        if report.tension is None and report.comfort is None:
            raise SessionError("请至少填写紧张度或舒适度中的一项")
        self.baseline_self_report = report
        self._log("baseline_self_report", report.model_dump())
        return self.view()

    def close(self, reason: str = "会话被关闭") -> SessionView:
        if self.state is SessionState.ENDED:
            return self.view()
        self._finalize_outcome()
        self._set_state(SessionState.ENDED, reason)
        self._log(
            "session_ended",
            {"trend": self.trend.value if self.trend else None, "frames": self.frames_total},
        )
        return self.view()

    # ------------------------------------------------------------------ 情绪 ----
    def _update_emotion(self, assessment: Assessment | None) -> None:
        """用本帧的 Assessment 更新情绪与推荐。

        规则：
        1. 基线未建立或数据不可用 → 清空情绪，界面显示"数据不足"，绝不猜；
        2. 否则直接用 Assessment 里那个 ``StateVector``——它和压力分同源，
           不接受第二套 z 聚合口径；
        3. 标签变化或满 ``emotion_snapshot_every`` 秒落一条日志（降采样）。
        """
        if self.source_mode is SourceMode.PPG and self.state is SessionState.INTERVENTION_RETESTING:
            # 收满复测窗口再发布一次推荐，期间旧颂钵与背景音保持播放。
            return
        if self.total_seconds is not None and self.state is SessionState.INTERVENTION_RUNNING and self.recommendations is not None:
            # 正式播放期间保持当前推荐，周期复测阶段才重新选择音频。
            return
        if assessment is None or not assessment.data_available or assessment.vector is None:
            self.emotion = None
            self.recommendations = None
            self._last_emotion_label = None
            return

        emotion = classify(
            assessment.vector,
            self.settings,
            previous_label=self._last_emotion_label,
            heart_rate_bpm=(self.last_frame.heartRateBpm if self.last_frame else None),
        )
        target_beat_band = self._target_beat_band()
        previous = self.recommendations
        previous_top = previous.top if previous is not None else None
        # 建议弹窗出现后及实际播放期间锁住同一份推荐，保证用户看到的编号、
        # 浏览器请求的文件和日志记录完全一致；普通监测阶段只做轻微粘滞。
        if (
            self.state in (
                SessionState.RELAXATION_SUGGESTED,
                SessionState.INTERVENTION_GUIDING,
                SessionState.INTERVENTION_RUNNING,
            )
            and previous is not None
            and previous.emotion_label == emotion.label
            and previous.target_beat_band == target_beat_band
            and previous_top is not None
        ):
            result = previous
        else:
            result = recommend(
                emotion,
                self.settings,
                limit=self.settings.emotion_recommend_top_n,
                recently_played=frozenset(self.played_audio),
                preferred_audio_id=(
                    previous_top.audio_id
                    if previous_top is not None and previous.emotion_label == emotion.label
                    else None
                ),
                target_beat_band=target_beat_band,
                requested_playback=self.total_seconds is not None,
            )

        changed = emotion.label != self._last_emotion_label
        self.emotion = emotion
        self.recommendations = result
        # 播放开始之后的情绪轨迹：用来回答"他是不是一直紧张着没缓解"。
        if self.state in (SessionState.INTERVENTION_RUNNING, SessionState.POST_SESSION):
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
                    "score": result.top.score,
                    "vadMatch": result.top.vad_match,
                    "reason": result.top.rationale,
                }
                payload["recommendationItems"] = [item.to_dict() for item in result.items]
                payload["recommendationFallback"] = result.fallback
                payload["rulesVersion"] = result.rules_version
                payload["catalogVersion"] = result.catalog_version
            self._log("emotion_updated", payload)

    def _target_beat_band(self) -> str | None:
        """心率分段 → 拍频段；高唤醒按周期复测轮次阶梯回落。"""
        if self.source_mode is SourceMode.PPG:
            zs = self.engine.smoothed_zscores()
            deviation = sum(dict(self.settings.metric_weights).get(k, 0) * z for k, z in zs.items())
            # 保留当前拍频音库，不用交接项目的 D0–D3 音库替换现有资源。
            if deviation > 0.8:
                return "theta"
            if deviation > 0.3:
                return "alpha"
            goal = self.questionnaire.get("goal")
            if goal == "恢复专注":
                return "beta"
            if goal == "准备入睡":
                return "theta" if deviation > -0.6 else "delta"
            return "alpha"
        bpm = self.last_frame.heartRateBpm if self.last_frame else None
        if bpm is None or bpm < 50:
            return None
        if bpm <= 65:
            return "delta"
        if bpm <= 80:
            return "alpha"
        if bpm <= self.settings.beat_band_high_bpm:
            return "beta"
        return ("beta", "alpha", "theta")[min(self.continuous_retest_cycle, 2)]

    def emotion_view(self) -> dict:
        """``GET /sessions/{id}/emotion`` 的返回：情绪 + 推荐，C 组直接渲染。"""
        note = (
            "个人基线尚未建立，暂不做情绪判断"
            if self.baseline is None
            else "当前数据不可用，已停止情绪判断"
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
                    "emotion": None,
                    "recommendation": None,
                    "note": note,
                    "qualityGate": self._current_gate().value,
                    "qualityGateTitle": self._current_gate_title(),
                    "qualityReason": self._current_quality_reason(),
                }
            )
            return payload
        payload["emotion"] = self.emotion.to_dict()
        payload["recommendation"] = (
            self.recommendations.to_dict() if self.recommendations is not None else None
        )
        payload["note"] = "情绪与推荐均由规则计算，可复述、可复现，不做诊断。"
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
                "scenario": self.scenario.key,
                "sourceMode": self.source_mode.value,
                "negativeLabels": sorted(NEGATIVE_LABELS),
            },
        )

    def outcome_view(self) -> dict:
        """``GET /sessions/{id}/outcome`` 的返回。"""
        payload: dict = {
            "sessionId": self.id,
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

    def _self_report_comparison(self) -> dict | None:
        """由后端计算前后自评差值，前端只负责展示。"""
        before = self.baseline_self_report
        after = self.self_report
        if before is None and after is None:
            return None
        if before is None:
            return {
                "available": False,
                "reason": "缺少播放前自评，无法计算主观变化",
                "role": "仅作会后体验记录，不参与实时心率判定或推荐",
            }
        if after is None:
            return {
                "available": False,
                "reason": "尚未提交播放后自评",
                "role": "仅作会后体验记录，不参与实时心率判定或推荐",
            }

        def change(current: int | None, initial: int | None) -> int | None:
            return current - initial if current is not None and initial is not None else None

        tension_change = change(after.tension, before.tension)
        comfort_change = change(after.comfort, before.comfort)
        observations: list[str] = []
        if tension_change is not None:
            observations.append(
                "主观紧张度下降" if tension_change < 0 else
                "主观紧张度上升" if tension_change > 0 else "主观紧张度无变化"
            )
        if comfort_change is not None:
            observations.append(
                "主观舒适度上升" if comfort_change > 0 else
                "主观舒适度下降" if comfort_change < 0 else "主观舒适度无变化"
            )
        return {
            "available": tension_change is not None or comfort_change is not None,
            "tensionBefore": before.tension,
            "tensionAfter": after.tension,
            "tensionChange": tension_change,
            "comfortBefore": before.comfort,
            "comfortAfter": after.comfort,
            "comfortChange": comfort_change,
            "summary": "；".join(observations) if observations else "自评项目不足，无法比较",
            "role": "仅作会前/会后体验对照，不参与实时心率判定或推荐",
        }

    def _trend_note(self) -> str | None:
        """把复测结论翻译成人话，避免把"场景设定"误读成"钵声没用"。

        心率持续偏高场景只有 rest + sustained_high
        两个阶段，播放结束后数据按脚本继续维持紧张，复测当然不改善。
        如果不说明，看起来就像"播放了但没效果"。
        """
        if self.trend is None:
            return None
        if self.source_mode is SourceMode.PPG:
            return "仅描述本次有效硬件数据的相对基线变化，缺失数据不补造"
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
                "要演示「播放后回落」请使用偏高或偏低播放后恢复场景"
            )
        elif not self.scenario.has_recovery_phase:
            parts.append("本场景未设计恢复阶段，播放后数据仍维持原水平")
        else:
            parts.append("本场景只设计了部分回落，尚未降到判定线以下")
        return "；".join(parts)

    def _retest_realtime_view(self) -> dict | None:
        """复测期间由后端根据已接收的有效帧持续生成说明。"""
        if self.state not in (SessionState.POST_SESSION, SessionState.ENDED):
            return None
        valid = [score for score in self.retest_scores if score is not None]
        samples = len(valid)
        mean = round(sum(valid) / samples, 3) if samples else None
        line = round(
            min(self.trigger_score - 0.4, self.settings.stress_score_threshold * 0.8), 3
        )
        current_score = (
            round(self.last_assessment.stress_score, 3)
            if self.last_assessment is not None and self.last_assessment.data_available
            else None
        )
        heart_rate = self.last_frame.heartRateBpm if self.last_frame is not None else None
        if samples < 5:
            note = f"复测已接收 {samples} 条有效数据，至少需要 5 条后才生成趋势结论"
        elif mean is not None and mean <= line:
            note = f"复测均值 {mean:.2f} 已低于判定线 {line:.2f}，当前数据支持「趋势更平稳」"
        else:
            note = f"复测均值 {mean:.2f} 尚未低于判定线 {line:.2f}，当前数据尚不支持「趋势更平稳」"
        return {
            "samples": samples,
            "meanStressScore": mean,
            "currentStressScore": current_score,
            "triggerStressScore": round(self.trigger_score, 3),
            "decisionLine": line,
            "currentHeartRateBpm": heart_rate,
            "note": note,
        }

    def _current_gate(self) -> QualityGate:
        # 基线没建起来时，逐帧的质量原因只是"成因"，根本阻塞是基线不可用。
        # 这条必须在没有 Assessment 的那一帧也成立，否则首帧会报错原因。
        if self.baseline is None and self.state is SessionState.DATA_UNAVAILABLE:
            return QualityGate.BASELINE_UNAVAILABLE
        if self.last_assessment is not None:
            return self.last_assessment.gate
        return self._last_gate

    def _current_gate_title(self) -> str:
        if self.scenario.judgement_name and self._current_gate() is not QualityGate.OK:
            return self.scenario.judgement_name
        return gate_title(self._current_gate())

    def _current_quality_reason(self) -> str | None:
        if self.scenario.rating_message and self._current_gate() is not QualityGate.OK:
            return self.scenario.rating_message
        if self.baseline is None and self.state is SessionState.DATA_UNAVAILABLE:
            return self._baseline_failure_reason or "个人基线尚未建立，无法做任何比较"
        if self.last_assessment is not None:
            return self.last_assessment.quality_reason
        return None

    # ------------------------------------------------------------------ 内部 tick ----
    def _tick_baseline(self, frame: VitalFrame | None, gate: QualityGate, dt: float) -> None:
        self.collector.add(frame, dt, gate)
        if self.total_seconds is not None and self.collector.elapsed < 180:
            return
        if not self.collector.finished:
            return
        model = self.collector.build()
        if model is None:
            if self.total_seconds is not None:
                return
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
        if self.total_seconds is not None:
            self.intervention(InterventionAction.BASELINE_COMPLETE)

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
        1. **平静永不触发**（规则表的 playSound=false）；
        2. 情绪一变就重新计时，跨标签抖动不能累加成一次触发；
        3. 拒绝后的冷却与静音沿用状态机已有策略，不另起一套。
        """
        if not assessment.data_available or self.baseline is None:
            self._reset_emotion_run()
            if self.state is not SessionState.DATA_UNAVAILABLE:
                self._set_state(
                    SessionState.DATA_UNAVAILABLE,
                    assessment.quality_reason or "数据不足",
                )
            return

        if self.state is SessionState.DATA_UNAVAILABLE:
            self._set_state(SessionState.STEADY, "数据恢复，继续监测")

        emotion = self.emotion

        # 「平静」不播放音声，也不提示——需求里的硬约束，放在最前面。
        if emotion is None or not emotion.play_sound:
            self._reset_emotion_run()
            return

        # 已在等待用户决定：不重复提示，但计时保留（用户拒绝后从原处续算）。
        if self.state is SessionState.RELAXATION_SUGGESTED:
            return

        # 情绪变了就重新计时。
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
        # 提示语必须先说情绪，再说有没有音频——这是需求的措辞顺序。
        reason = f"检测到持续「{emotion.display}」{sustained:.0f} 秒"
        if top is None:
            reason += "，但对应分类暂无可用音频，仅提示不做播放"
        self.suggest_reason = reason
        self._reset_emotion_run()

        payload = {
            "reason": reason,
            "emotionLabel": emotion.label,
            "emotionDisplay": emotion.display,
            "emotionSustainedSeconds": round(sustained, 1),
            "stressScore": assessment.stress_score,
            "adverseMetrics": assessment.adverse_metrics,
            "tensionSeconds": assessment.tension_seconds,
            "zscores": assessment.zscores,
            "dataSource": self.source_mode.value,
        }
        if assessment.vector is not None:
            payload["vector"] = assessment.vector.to_dict()
        # 触发时的情绪与推荐一并冻结进日志，事后能解释"为什么放这一段"。
        payload["emotion"] = emotion.to_dict()
        if self.recommendations is not None:
            payload["recommendation"] = self.recommendations.to_dict()
        self._log("intervention_suggested", payload)
        self._set_state(SessionState.RELAXATION_SUGGESTED, reason)

    def _tick_intervention(self, assessment: Assessment, dt: float) -> None:
        """播放期间照常评估，但不判定、不触发。

        v0.2.0 这里直接 return，导致整段播放期间 ``_window`` 停更、
        ``last_assessment`` 冻在触发那一刻，面板上的压力分是一条直线。
        现在照常评估，趋势曲线才连续。
        """
        if self.intervention_paused:
            return
        self.intervention_elapsed += dt
        if self.scenario.continuous_playback_until_stopped or self.total_seconds is not None:
            if self.intervention_elapsed >= self.next_retest_at:
                self._enter_continuous_retest()
            return
        if self.intervention_elapsed >= self.intervention_seconds:
            self._finish_playback()

    def _enter_continuous_retest(self) -> None:
        """到达复测间隔后后台采集心率，客户端保持当前音频播放。"""
        self.continuous_retest_elapsed = 0.0
        self.continuous_retest_heart_rates.clear()
        self.continuous_retest_cycle += 1
        self._set_state(
            SessionState.INTERVENTION_RETESTING,
            f"第 {self.continuous_retest_cycle} 次周期复测：保持播放并采集心率",
        )
        self._log(
            "continuous_retest_started",
            {
                "cycle": self.continuous_retest_cycle,
                "playbackSeconds": round(self.intervention_elapsed, 1),
                "retestSeconds": self.settings.post_session_retest_seconds,
            },
        )

    def _tick_continuous_retest(self, assessment: Assessment, dt: float) -> None:
        if self.intervention_paused:
            return
        self.intervention_elapsed += dt
        if assessment.data_available and self.last_frame and self.last_frame.heartRateBpm is not None:
            self.continuous_retest_heart_rates.append(float(self.last_frame.heartRateBpm))
        self.continuous_retest_elapsed += dt
        if self.continuous_retest_elapsed < self.settings.post_session_retest_seconds:
            return

        values = self.continuous_retest_heart_rates
        if self.source_mode is SourceMode.PPG:
            enough = len(values) >= max(10, self.settings.post_session_retest_seconds * 0.6)
            self.next_retest_at = self.intervention_elapsed + self.settings.continuous_playback_retest_interval_seconds
            self._set_state(SessionState.INTERVENTION_RUNNING, "复测完成，继续播放")
            if enough and assessment.data_available:
                previous = self.recommendations
                self.recommendations = None
                self._update_emotion(assessment)
                if self.recommendations is None or self.recommendations.top is None:
                    self.recommendations = previous
            self._log("hardware_retest_completed", {"samples": len(values), "updated": enough and assessment.data_available})
            return
        mean_hr = sum(values) / len(values) if values else None
        if self.scenario.key == "heart_rate_high":
            still_abnormal = mean_hr is not None and mean_hr > self.settings.heart_rate_high_bpm
        else:
            still_abnormal = mean_hr is not None and mean_hr < self.settings.heart_rate_low_bpm

        payload = {
            "cycle": self.continuous_retest_cycle,
            "samples": len(values),
            "meanHeartRateBpm": round(mean_hr, 2) if mean_hr is not None else None,
            "stillAbnormal": still_abnormal,
        }
        if still_abnormal:
            self._log("continuous_retest_continue", payload)
            self.next_retest_at = self.intervention_elapsed + self.settings.continuous_playback_retest_interval_seconds
            self._set_state(
                SessionState.INTERVENTION_RUNNING,
                "周期复测完成，持续播放并更新推荐",
            )
            return

        self._log("continuous_retest_resolved", payload)
        # 平静或数据不足均不意味着本次体验结束；无新候选时客户端保留原曲。
        self.next_retest_at = self.intervention_elapsed + self.settings.continuous_playback_retest_interval_seconds
        self._set_state(SessionState.INTERVENTION_RUNNING,
                        "周期复测完成，保持当前播放；等待用户结束体验")

    def _tick_post_session(self, assessment: Assessment, dt: float) -> None:
        if assessment.data_available:
            self.retest_scores.append(assessment.stress_score)
        self.retest_elapsed += dt
        if self.retest_elapsed >= self.settings.post_session_retest_seconds:
            previous = self.trend
            self.trend = self.engine.evaluate_trend(self.retest_scores, self.trigger_score)
            # 复测不是一次性快照：后续心率仍在变化时，趋势必须持续重算。
            # 只在首次形成结论或标签发生变化时记日志，避免每秒刷屏。
            if self.trend is not previous:
                self._log(
                    "retest_trend_updated",
                    {
                        "trend": self.trend.value,
                        "samples": len(self.retest_scores),
                        "triggerScore": self.trigger_score,
                        "retestMean": (
                            round(sum(self.retest_scores) / len(self.retest_scores), 3)
                            if self.retest_scores
                            else None
                        ),
                        "note": self._trend_note(),
                        "playbackCoupledToData": self.scenario.playback_coupled,
                        "scenario": self.scenario.key,
                    },
                )

    def _finish_playback(self, elapsed_seconds: float | None = None) -> None:
        self._log(
            "playback_finished",
            {
                "elapsedSeconds": self._elapsed(elapsed_seconds),
                "plannedSeconds": self.intervention_seconds,
                "soundscapeVersion": self.soundscape_version,
            },
        )
        self._enter_post_session("声景播放完成，进入复测")

    def _enter_post_session(self, reason: str) -> None:
        self.engine.reset_tension()
        self.retest_elapsed = 0.0
        self.retest_scores.clear()
        self._set_state(SessionState.POST_SESSION, reason)

    # ---------------------------------------------------------------- 就医提示 ----
    def _medical_elapsed(self) -> float | None:
        """确认播放后已经过去的秒数；没确认过播放时为 None。"""
        if self.accepted_at is None:
            return None
        return max(0.0, self.clock - self.accepted_at)

    def _check_medical_alert(self) -> None:
        """持续偏高/偏低场景：确认播放那一刻起算，无论中间做了什么（暂停/下一首/停止/复测/手动触发新判断），
        只要会话还没结束，5 分钟一到就弹一次就医提示。

        唯一不计时的是：从未点过「确认播放」(accepted_at is None) 或会话已彻底关闭。
        是否已经弹过用 medical_alert_at 去重（每会话一次）。
        """
        if not self.scenario.medical_alert or self.medical_alert_at is not None:
            return
        if self.state is SessionState.ENDED:
            return
        elapsed = self._medical_elapsed()
        if elapsed is None or elapsed < self.settings.medical_alert_seconds:
            return
        self.medical_alert_at = self.clock
        self._log(
            "medical_alert",
            {
                "message": self.scenario.medical_alert,
                "scenario": self.scenario.key,
                "elapsedSeconds": round(elapsed, 1),
                "thresholdSeconds": self.settings.medical_alert_seconds,
                "heartRateBpm": self.last_frame.heartRateBpm if self.last_frame else None,
            },
        )

    def _record_live_heart_rate(self, frame: VitalFrame | None) -> None:
        samples = self.live_heart_rate_timeline
        while samples and samples[0]['at'] < self.clock - 60:
            samples.popleft()
        if frame is None:
            # 同一设备包可能跨两个 tick；只存它一次，在超时后才标断点。
            if not samples or samples[-1]['bpm'] is None:
                return
            if self.clock - samples[-1]['at'] <= self.settings.frame_timeout_seconds:
                return

        bpm = None
        weak_signal = False
        if (frame is not None and frame.deviceStatus is DeviceStatus.CONNECTED
                and frame.motionLevel <= self.settings.max_motion_level):
            if frame.deviceHeartRateBpm is not None:
                bpm = frame.deviceHeartRateBpm
                weak_signal = frame.signalQuality < self.settings.min_signal_quality
            elif frame.signalQuality >= self.settings.min_signal_quality:
                bpm = frame.heartRateBpm
        if bpm is None and (not samples or samples[-1]['bpm'] is None):
            return
        samples.append({'at': round(self.clock, 2), 'bpm': bpm, 'weakSignal': weak_signal})

    # ------------------------------------------------------------------ 数据源 ----
    def _acquire_frame(self) -> VitalFrame | None:
        if self.hub is None or self.source_mode is SourceMode.SIMULATION:
            return self.sim.frame()

        frame, received_at = self.hub.latest()
        if frame is None:
            return None
        if self.source_mode is SourceMode.PPG:
            if frame.sourceMode is not SourceMode.PPG or not -2 <= time.time() - frame.timestamp / 1000 <= self.settings.frame_timeout_seconds:
                return disconnected_frame(frame)
            if frame.timestamp == getattr(self, "_last_ppg_timestamp", None):
                return None  # 同一包只采一次，不能重复凑够基线/复测样本。
            self._last_ppg_timestamp = frame.timestamp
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
                    "heartRateBpm": frame.heartRateBpm,
                    "deviceHeartRateBpm": frame.deviceHeartRateBpm,
                    "hrvRmssd": frame.hrvRmssd,
                    "spo2": frame.spo2,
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
        intervention_elapsed = self.intervention_elapsed if self.state in (
            SessionState.INTERVENTION_GUIDING,
            SessionState.INTERVENTION_RUNNING,
        ) else None
        emotion = self.emotion
        rec = self.recommendations
        top = rec.top if rec is not None else None
        vector = emotion.vector if emotion is not None else None
        medical_text = self.scenario.medical_alert
        medical_elapsed = self._medical_elapsed()
        return SessionView(
            totalSeconds=self.total_seconds,
            tensionTimeline=self.tension_timeline,
            heartRateTimeline=self.heart_rate_timeline,
            liveHeartRateTimeline=list(self.live_heart_rate_timeline),
            id=self.id,
            state=self.state,
            sourceMode=self.source_mode,
            scenario=self.scenario.key,
            scenarioTitle=self.scenario.title,
            judgementName=self.scenario.judgement_name,
            ratingMessage=self.scenario.rating_message,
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
            continuousPlaybackUntilStopped=self.scenario.continuous_playback_until_stopped,
            continuousRetestElapsed=(
                round(self.continuous_retest_elapsed, 1)
                if self.state is SessionState.INTERVENTION_RETESTING else None
            ),
            continuousRetestSeconds=(
                self.settings.post_session_retest_seconds
                if self.scenario.continuous_playback_until_stopped else None
            ),
            continuousRetestSamples=len(self.continuous_retest_heart_rates),
            continuousRetestMeanHeartRate=(
                round(statistics.mean(self.continuous_retest_heart_rates), 2)
                if self.continuous_retest_heart_rates else None
            ),
            suggestedAt=self.suggested_at,
            suggestionCount=self.suggestion_count,
            trend=self.trend,
            algorithmVersion=ALGORITHM_VERSION,
            soundscapeVersion=self.soundscape_version,
            events=self.events_count,
            emotionLabel=emotion.label if emotion else None,
            emotionDisplay=emotion.display if emotion else None,
            emotionSummary=emotion.summary if emotion else None,
            arousal=emotion.arousal if emotion else 0.0,
            comfort=emotion.comfort if emotion else 0.0,
            emotionIntensity=emotion.intensity if emotion else 0.0,
            emotionConfidence=emotion.confidence if emotion else 0.0,
            emotionDrivers=emotion.drivers if emotion else [],
            emotionVad=emotion.vad.to_list() if emotion else None,
            goalVad=emotion.goal_vad.to_list() if emotion else None,
            emotionAgreement=vector.agreement if vector else 0.0,
            emotionStability=vector.stability if vector else 0.0,
            # v2.0.0：平静不播放，面板要据此显示"无需音声"而不是"无推荐"。
            emotionPlaySound=emotion.play_sound if emotion else False,
            emotionSustainedSeconds=round(self._emotion_sustained_seconds(), 1),
            emotionSuggestAfterSeconds=self.settings.emotion_suggest_seconds,
            suggestReason=self.suggest_reason,
            recommendedAudioId=top.audio_id if top else None,
            recommendedAudioVersion=top.version if top else None,
            recommendations=[item.to_dict() for item in rec.items] if rec else [],
            recommendationRulesVersion=rec.rules_version if rec else None,
            audioCatalogVersion=rec.catalog_version if rec else None,
            recommendationFallback=rec.fallback if rec else False,
            emotionDisclaimer=disclaimer(),
            latestFrame=self.last_frame,
            baselineCenter=self.baseline.center if self.baseline is not None else None,
            scenarioPhase="hardware" if self.source_mode is SourceMode.PPG else self.sim.phase_name,
            dataIsSimulated=self.source_mode not in (SourceMode.RADAR, SourceMode.PPG),
            scenarioExpectedEmotions=list(self.scenario.expected_emotions),
            scenarioDataNote="真实 PPG 硬件数据" if self.source_mode is SourceMode.PPG else self.scenario.data_note or None,
            playbackCoupledToData=self.scenario.playback_coupled,
            medicalAlertText=medical_text,
            medicalAlertSeconds=(
                self.settings.medical_alert_seconds if medical_text else None
            ),
            medicalAlertElapsed=(
                round(medical_elapsed, 1) if medical_elapsed is not None else None
            ),
            medicalAlertActive=(
                medical_text is not None
                and medical_elapsed is not None
                and medical_elapsed >= self.settings.medical_alert_seconds
            ),
            trendNote=self._trend_note(),
            retestRealtime=self._retest_realtime_view(),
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
            needsFollowUp=self.outcome.needs_follow_up if self.outcome else False,
            baselineSelfReport=(
                self.baseline_self_report.model_dump() if self.baseline_self_report else None
            ),
            postSelfReport=self.self_report.model_dump() if self.self_report else None,
            selfReportComparison=self._self_report_comparison(),
            dataMode=self.data_mode,
            questionnaire=self.questionnaire,
            backgroundKind=self.background_kind,
            backgroundVolume=self.background_volume,
        )

    # ------------------------------------------------------------------ 工具 ----
    def _elapsed(self, reported: float | None) -> float:
        return round(reported if reported is not None else self.intervention_elapsed, 2)

    def _require(self, expected: SessionState, action: InterventionAction) -> None:
        if self.state is not expected:
            raise SessionError(
                f"当前状态 {self.state.value} 不允许操作 {action.value}（需要 {expected.value}）"
            )
