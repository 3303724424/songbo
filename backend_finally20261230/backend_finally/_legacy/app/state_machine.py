"""状态判定引擎。

对应文档第 4 节状态机：

============ ============================================ ==============
状态          条件                                          动作
============ ============================================ ==============
steady       数据可用，趋势接近基线                        持续监测
relaxation_  多项趋势持续 2-3 分钟不利变化                  通知 UI 询问
suggested
intervention_用户确认后正在播放                              记录播放和继续采集
running
post_session  播放结束                                      复测并等待自评
data_        体动、低质量、缺失、断连、基线不可用           停止判断，不触发
unavailable
============ ============================================ ==============

本模块只做"判定"，不改变会话状态；状态合并由 session.py 完成。
四道防误触发闸门：
1. 质量门禁：体动/低质量/缺失/断连/基线不可用直接判数据不足，计数器归零；
2. 多项同时不利：至少 min_adverse_metrics 个指标越过 z 阈值；
3. 持续时长：tension 计时器必须连续（可衰减）累积到 tension_seconds_to_suggest；
4. 冷却：触发/拒绝后冷却期内不再打扰。

v0.3.0：压力分与情绪层共用同一个 ``StateVector``（``app.vector``），
不再各自维护一套 z 聚合口径——这正是"情绪说平静、压力分却满格"的根源。
"""

from __future__ import annotations

import statistics
from collections import deque
from dataclasses import dataclass, field

from .config import Settings
from .schemas import METRIC_FIELDS, QualityGate, TrendResult, VitalFrame

# v3.0.0：放松度只依赖这两个指标，缺任一即无法判断
REQUIRED_METRICS: tuple[str, ...] = ("heartRateBpm", "hrvRmssd")
from .vector import StateVector, build_vector, quality_of

_GATE_REASON_TEXT = {
    QualityGate.DEVICE_NOT_CONNECTED: "雷达未连接或正在重连",
    QualityGate.LOW_SIGNAL_QUALITY: "信号质量低于阈值",
    QualityGate.MOTION_ARTIFACT: "体动过强，信号不可用",
    QualityGate.FIELD_MISSING: "关键生理字段缺失",
    QualityGate.FRAME_STALE: "数据超时未更新",
    QualityGate.NO_SOURCE: "没有可用的数据来源",
    QualityGate.BASELINE_UNAVAILABLE: "个人基线尚未建立，无法做任何比较",
}

# 面板用的短标题：让四类"数据不足"在界面上就能分清，
# 而不是统统显示同一句"数据不足"。
GATE_TITLE = {
    QualityGate.OK: "数据正常",
    QualityGate.DEVICE_NOT_CONNECTED: "设备断连",
    QualityGate.LOW_SIGNAL_QUALITY: "信号质量不足",
    QualityGate.MOTION_ARTIFACT: "体动过强",
    QualityGate.FIELD_MISSING: "关键字段缺失",
    QualityGate.FRAME_STALE: "数据超时",
    QualityGate.NO_SOURCE: "没有数据来源",
    QualityGate.BASELINE_UNAVAILABLE: "基线不可用",
}


def gate_title(gate: QualityGate) -> str:
    return GATE_TITLE.get(gate, "数据不足")


@dataclass
class Assessment:
    """一帧数据的判定结果，直接用于日志与 UI 展示。"""

    gate: QualityGate
    quality_reason: str | None
    stress_score: float
    adverse_metrics: list[str]
    zscores: dict[str, float]
    tension_seconds: float
    suggestion_due: bool
    cooldown_remaining: float
    reason: str
    gate_title: str = "数据不足"
    vector: StateVector | None = None

    @property
    def data_available(self) -> bool:
        return self.gate is QualityGate.OK


@dataclass
class StateEngine:
    settings: Settings
    _window: deque[tuple[float, dict[str, float]]] = field(default_factory=deque)
    # 最近一帧缺了哪些必需指标，用于把"字段缺失"说得具体一点
    _missing_fields: list[str] = field(default_factory=list)
    tension_seconds: float = 0.0
    cooldown_until: float = 0.0
    decline_count: int = 0
    silenced: bool = False
    last_assessment: Assessment | None = None

    # ---------------------------------------------------------------- 质量门 ----
    def quality_gate(
        self, frame: VitalFrame | None, clock: float, frame_clock: float | None
    ) -> QualityGate:
        if frame is None:
            return QualityGate.NO_SOURCE
        if frame.deviceStatus.value != "connected":
            return QualityGate.DEVICE_NOT_CONNECTED
        if frame.signalQuality < self.settings.min_signal_quality:
            return QualityGate.LOW_SIGNAL_QUALITY
        if frame.motionLevel > self.settings.max_motion_level:
            return QualityGate.MOTION_ARTIFACT
        # v3.0.0：只用心率与 HRV 算放松度。**缺任何一个都无法判断**——
        # HRV 是放松度的主力（权重 0.65），缺了它只剩心率，
        # 算出来的"放松度"其实只是心率倒数，不该拿去驱动播放。
        # 所以这里比原来更严：原来允许缺 2 个，现在缺 1 个就报。
        missing = [name for name in REQUIRED_METRICS if getattr(frame, name) is None]
        if missing:
            self._missing_fields = missing
            return QualityGate.FIELD_MISSING
        self._missing_fields = []
        if frame_clock is not None and abs(clock - frame_clock) > self.settings.frame_timeout_seconds:
            return QualityGate.FRAME_STALE
        return QualityGate.OK

    # ------------------------------------------------------------------ 判定 ----
    def assess(
        self,
        frame: VitalFrame | None,
        baseline,
        clock: float,
        dt: float,
        frame_clock: float | None = None,
    ) -> Assessment:
        gate = self.quality_gate(frame, clock, frame_clock)

        if gate is not QualityGate.OK or baseline is None:
            # 停止判断：清空持续计数，禁止触发播放。
            self.tension_seconds = 0.0
            self._window.clear()
            # 基线不可用是"更根本"的阻塞：连比较基准都没有，逐帧的质量原因
            # 只是它的成因。所以基线缺失时优先报基线不可用，
            # 否则四类异常场景会全部显示成同一句"信号质量低于阈值"。
            effective_gate = gate if baseline is not None else QualityGate.BASELINE_UNAVAILABLE
            if baseline is None:
                reason = (
                    "基线采集期间有效数据不足，未建立个人基线，暂不做任何判断"
                    if gate is QualityGate.OK
                    or gate is QualityGate.LOW_SIGNAL_QUALITY
                    or gate is QualityGate.MOTION_ARTIFACT
                    else _GATE_REASON_TEXT[gate]
                )
            else:
                reason = _GATE_REASON_TEXT[gate]
                # 字段缺失要说清缺的是哪个：只保留心率与 HRV 之后，
                # "缺少 HRV"和"缺少心率"的处置完全不同（前者要查传感器/算法，
                # 后者要查佩戴），笼统一句"关键字段缺失"没法排查。
                if gate is QualityGate.FIELD_MISSING and self._missing_fields:
                    zh = {"heartRateBpm": "心率", "hrvRmssd": "HRV"}
                    names = "、".join(zh.get(n, n) for n in self._missing_fields)
                    reason = f"缺少{names}，无法计算放松度"
            result = Assessment(
                gate=effective_gate,
                quality_reason=reason,
                stress_score=0.0,
                adverse_metrics=[],
                zscores={},
                tension_seconds=0.0,
                suggestion_due=False,
                cooldown_remaining=max(0.0, self.cooldown_until - clock),
                reason=reason,
                gate_title=gate_title(effective_gate),
                vector=None,
            )
            self.last_assessment = result
            return result

        zs = baseline.zscores(frame)
        self._push_window(clock, zs)

        vector = build_vector(
            self.smoothed_zscores(),
            self.settings,
            stability=self.stability(),
            quality=quality_of(frame.signalQuality, frame.motionLevel),
        )
        adverse = sorted(
            name for name, z in vector.zscores.items() if z >= self.settings.z_adverse
        )
        score = vector.stress

        sustaining = (
            len(adverse) >= self.settings.min_adverse_metrics
            and score >= self.settings.stress_score_threshold
        )
        if sustaining:
            self.tension_seconds += dt
        else:
            # 允许短暂回落，但持续不利才累积；用衰减而不是归零，避免抖动静默重置。
            self.tension_seconds = max(
                0.0, self.tension_seconds - dt * self.settings.tension_decay_ratio
            )

        cooldown_remaining = max(0.0, self.cooldown_until - clock)
        suggestion_due = (
            not self.silenced
            and self.tension_seconds >= self.settings.tension_seconds_to_suggest
            and cooldown_remaining <= 0.0
        )

        if self.silenced:
            reason = "用户已多次拒绝播放，本次会话不再主动提示，仅继续监测"
        elif suggestion_due:
            reason = (
                f"连续 {self.tension_seconds:.0f}s 多项指标偏离自身基线"
                f"（{', '.join(adverse)}），建议询问是否播放声景"
            )
        elif adverse:
            reason = (
                f"检测到不利趋势（{', '.join(adverse)}），持续 {self.tension_seconds:.0f}s，继续观察"
            )
        else:
            reason = "趋势接近自身基线，持续监测"

        result = Assessment(
            gate=QualityGate.OK,
            quality_reason=None,
            stress_score=round(score, 3),
            adverse_metrics=adverse,
            zscores=vector.zscores,
            tension_seconds=round(self.tension_seconds, 2),
            suggestion_due=suggestion_due,
            cooldown_remaining=round(cooldown_remaining, 1),
            reason=reason,
            gate_title=gate_title(QualityGate.OK),
            vector=vector,
        )
        self.last_assessment = result
        return result

    # ------------------------------------------------------------ 状态联动 ----
    def smoothed_zscores(self) -> dict[str, float]:
        """当前平滑后的 z 分数（不利方向为正）。

        情绪层与压力分复用同一个平滑窗口，避免两套时间参数各自漂移，
        保证「紧张判定」和「情绪判定」看的是同一份证据。
        """
        return {k: round(v, 3) for k, v in self._smoothed().items()}

    def mark_suggested(self, clock: float) -> None:
        """已发出播放建议：重置持续计时并进入冷却，避免连环打扰。"""
        self.tension_seconds = 0.0
        self.cooldown_until = clock + self.settings.suggest_cooldown_seconds

    def mark_declined(self, clock: float) -> None:
        """用户拒绝：冷却时间比普通触发长，且累计到上限后彻底静音。

        v0.2.0 拒绝后只沿用普通的 300s 冷却，演示压缩到 60s，
        于是出现"刚点了不要，一分钟后又被问一次"。拒绝要更被尊重。
        """
        self.tension_seconds = 0.0
        self.decline_count += 1
        self.cooldown_until = clock + self.settings.decline_cooldown_seconds
        if self.decline_count >= self.settings.max_declines_before_silence:
            self.silenced = True

    def reset_tension(self) -> None:
        self.tension_seconds = 0.0

    # ------------------------------------------------------------ 趋势结果 ----
    def evaluate_trend(self, retest_scores: list[float], trigger_score: float) -> TrendResult:
        """结果页只允许三种表述，禁止诊断性结论。"""
        valid = [s for s in retest_scores if s is not None]
        if len(valid) < 5:
            return TrendResult.INSUFFICIENT_DATA
        mean = sum(valid) / len(valid)
        if mean <= min(trigger_score - 0.4, self.settings.stress_score_threshold * 0.8):
            return TrendResult.STEADIER
        return TrendResult.NO_CLEAR_CHANGE

    # ------------------------------------------------------------ 内部实现 ----
    def _push_window(self, clock: float, zs: dict[str, float]) -> None:
        self._window.append((clock, zs))
        horizon = clock - self.settings.smoothing_seconds
        while self._window and self._window[0][0] < horizon:
            self._window.popleft()

    def _smoothed(self) -> dict[str, float]:
        if not self._window:
            return {}
        totals: dict[str, float] = {}
        counts: dict[str, int] = {}
        for _, zs in self._window:
            for name, value in zs.items():
                totals[name] = totals.get(name, 0.0) + value
                counts[name] = counts.get(name, 0) + 1
        return {name: totals[name] / counts[name] for name in totals}

    def volatility(self) -> float:
        """平滑窗口内各指标 z 的标准差均值，作为"状态波动"的度量。

        这是 D（掌控感）维度的独立输入之一：波动越大，状态越不稳。
        窗口样本不足时返回 0（视为稳定），避免启动瞬间误判为"失控"。
        """
        if len(self._window) < 3:
            return 0.0
        series: dict[str, list[float]] = {}
        for _, zs in self._window:
            for name, value in zs.items():
                series.setdefault(name, []).append(value)
        spreads = [statistics.pstdev(values) for values in series.values() if len(values) >= 3]
        if not spreads:
            return 0.0
        return sum(spreads) / len(spreads)

    def stability(self) -> float:
        """波动 → 稳定性 0..1（1 表示非常平稳）。"""
        from .vector import stability_of

        return stability_of(self.volatility(), self.settings)
