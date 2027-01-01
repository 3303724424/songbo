"""生命体征报警。

与放松提示是**两条独立通道**：

| | 放松提示 | 生命体征报警 |
| --- | --- | --- |
| 判据 | 相对个人基线的放松度 | 绝对危险值 |
| 时机 | 档位持续 60 秒 | 危急 3 秒 / 警戒 10 秒 |
| 是否受冷却影响 | 是 | **否** |
| 用户拒绝后是否静音 | 是 | **否** |

报警不看会话状态：基线采集期间、播放期间、复测期间都要评估——
危险不会因为"正在放音乐"而暂停。

阈值是安全筛查线，不是诊断标准。确认窗口与清除回差用来避免
单帧伪影（雷达漏拍、体动、接触不良）造成报警风暴。
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from .config import Settings

ALARM_RULES_VERSION = "alarm-rules-1.0.0"

ALARM_DISCLAIMER = (
    "报警阈值为安全筛查线，不构成诊断；如出现胸痛、晕厥、呼吸困难等不适，"
    "请立即就医，以医生判断为准。"
)


class AlarmSeverity(str, Enum):
    WARNING = "warning"
    CRITICAL = "critical"


_SEVERITY_RANK = {AlarmSeverity.WARNING: 1, AlarmSeverity.CRITICAL: 2}


@dataclass(frozen=True)
class AlarmRule:
    id: str
    metric: str  # heartRateBpm / hrvRmssd
    direction: str  # high / low
    severity: AlarmSeverity
    threshold: float
    confirm_seconds: float
    clear_threshold: float
    title: str
    message: str
    advice: str

    def hit(self, value: float) -> bool:
        return value >= self.threshold if self.direction == "high" else value <= self.threshold

    def cleared(self, value: float) -> bool:
        return value < self.clear_threshold if self.direction == "high" else value > self.clear_threshold

    def describe(self, value: float, held_seconds: float) -> str:
        unit = "次/分" if self.metric == "heartRateBpm" else "ms"
        relation = "≥" if self.direction == "high" else "≤"
        return (
            f"{'心率' if self.metric == 'heartRateBpm' else 'HRV(RMSSD)'} "
            f"{value:.0f} {unit} {relation} {self.threshold:.0f}"
            f"（已持续 {held_seconds:.0f} 秒）"
        )


def build_rules(settings: Settings) -> tuple[AlarmRule, ...]:
    """按严重程度从高到低排列，便于取"当前最高级别"。

    同一指标同一方向同时只保留一个等级：临界触发时会把同向的警戒规则
    顶掉，避免理由里同时出现"心率 155 偏高"和"心率 155 过高"。
    """
    hr_clear = max(1.0, settings.alarm_hr_clear_margin)
    hrv_clear = max(0.5, settings.alarm_hrv_clear_margin)
    hrv_high_clear = max(1.0, settings.alarm_hrv_high_clear_margin)

    return (
        AlarmRule(
            id="hr_critical_high",
            metric="heartRateBpm",
            direction="high",
            severity=AlarmSeverity.CRITICAL,
            threshold=settings.alarm_hr_critical_high,
            confirm_seconds=settings.alarm_confirm_critical_seconds,
            clear_threshold=settings.alarm_hr_critical_high - hr_clear,
            title="心率过高",
            message=(
                f"心率已超过 {settings.alarm_hr_critical_high:.0f} 次/分的安全上限。"
            ),
            advice=(
                "请立即停止活动、坐下休息并复测。若伴随胸痛、头晕、呼吸困难或意识异常，"
                "请立即就医或呼叫急救。"
            ),
        ),
        AlarmRule(
            id="hr_critical_low",
            metric="heartRateBpm",
            direction="low",
            severity=AlarmSeverity.CRITICAL,
            threshold=settings.alarm_hr_critical_low,
            confirm_seconds=settings.alarm_confirm_critical_seconds,
            clear_threshold=settings.alarm_hr_critical_low + hr_clear,
            title="心率过低",
            message=(
                f"心率已低于 {settings.alarm_hr_critical_low:.0f} 次/分的安全下限。"
            ),
            advice=(
                "请立即坐下或平卧并复测。若伴随晕厥、眼前发黑、乏力或胸闷，"
                "请立即就医或呼叫急救。"
            ),
        ),
        AlarmRule(
            id="hrv_critical_low",
            metric="hrvRmssd",
            direction="low",
            severity=AlarmSeverity.CRITICAL,
            threshold=settings.alarm_hrv_critical_low,
            confirm_seconds=settings.alarm_confirm_hrv_seconds,
            clear_threshold=settings.alarm_hrv_critical_low + hrv_clear,
            title="HRV 极低",
            message=(
                f"HRV(RMSSD) 已低于 {settings.alarm_hrv_critical_low:.0f} ms。"
                "极低 HRV 常见于高应激、严重疲劳或睡眠不足，也可能是信号质量差。"
            ),
            advice=(
                "请先核对佩戴位置与信号质量，静息 1 分钟后复测。"
                "若持续偏低并伴心悸、胸闷、气短，请就医。"
            ),
        ),
        AlarmRule(
            id="hr_warning_high",
            metric="heartRateBpm",
            direction="high",
            severity=AlarmSeverity.WARNING,
            threshold=settings.alarm_hr_warning_high,
            confirm_seconds=settings.alarm_confirm_warning_seconds,
            clear_threshold=settings.alarm_hr_warning_high - hr_clear,
            title="心率偏高",
            message=f"心率已超过 {settings.alarm_hr_warning_high:.0f} 次/分的警戒线。",
            advice="请暂停活动、做缓慢深呼吸，1 分钟后复测；持续不降请就医。",
        ),
        AlarmRule(
            id="hr_warning_low",
            metric="heartRateBpm",
            direction="low",
            severity=AlarmSeverity.WARNING,
            threshold=settings.alarm_hr_warning_low,
            confirm_seconds=settings.alarm_confirm_warning_seconds,
            clear_threshold=settings.alarm_hr_warning_low + hr_clear,
            title="心率偏低",
            message=f"心率已低于 {settings.alarm_hr_warning_low:.0f} 次/分的警戒线。",
            advice="请确认是否服用降压/减慢心率药物，坐下休息后复测；伴头晕请就医。",
        ),
        AlarmRule(
            id="hrv_warning_low",
            metric="hrvRmssd",
            direction="low",
            severity=AlarmSeverity.WARNING,
            threshold=settings.alarm_hrv_warning_low,
            confirm_seconds=settings.alarm_confirm_hrv_seconds,
            clear_threshold=settings.alarm_hrv_warning_low + hrv_clear,
            title="HRV 偏低",
            message=(
                f"HRV(RMSSD) 已低于 {settings.alarm_hrv_warning_low:.0f} ms，"
                "提示恢复不足或应激偏高。"
            ),
            advice="建议延长静息、补充睡眠；若持续偏低并伴不适，请就医。",
        ),
        AlarmRule(
            id="hrv_warning_high",
            metric="hrvRmssd",
            direction="high",
            severity=AlarmSeverity.WARNING,
            threshold=settings.alarm_hrv_warning_high,
            confirm_seconds=settings.alarm_confirm_warning_seconds,
            clear_threshold=settings.alarm_hrv_warning_high - hrv_high_clear,
            title="HRV 异常偏高",
            message=(
                f"HRV(RMSSD) 已超过 {settings.alarm_hrv_warning_high:.0f} ms。"
                "异常偏高多来自漏拍、体动伪影或心律不齐，不能当作放松良好。"
            ),
            advice="请核对佩戴与信号，静息后复测；若反复出现且伴心悸、漏搏感，请就医。",
        ),
    )


@dataclass(frozen=True)
class AlarmEvent:
    kind: str  # triggered / escalated / cleared / acknowledged
    rule_id: str | None
    at: float
    severity: AlarmSeverity | None = None
    value: float | None = None

    def to_dict(self) -> dict:
        return {
            "kind": self.kind,
            "ruleId": self.rule_id,
            "at": round(self.at, 2),
            "severity": self.severity.value if self.severity else None,
            "value": None if self.value is None else round(self.value, 1),
        }


@dataclass
class AlarmSnapshot:
    active: bool
    severity: AlarmSeverity | None
    title: str | None
    message: str | None
    advice: str | None
    reasons: list[str]
    triggered_at: float | None
    acknowledged: bool
    data_stale: bool
    count: int
    active_rule_ids: list[str]
    rules_version: str = ALARM_RULES_VERSION
    disclaimer: str = ALARM_DISCLAIMER

    def to_dict(self) -> dict:
        return {
            "active": self.active,
            "severity": self.severity.value if self.severity else None,
            "title": self.title,
            "message": self.message,
            "advice": self.advice,
            "reasons": self.reasons,
            "triggeredAt": self.triggered_at,
            "acknowledged": self.acknowledged,
            "dataStale": self.data_stale,
            "count": self.count,
            "activeRuleIds": self.active_rule_ids,
            "rulesVersion": self.rules_version,
            "disclaimer": self.disclaimer,
        }


class AlarmMonitor:
    """逐帧评估报警规则。纯状态机，不依赖会话其它部分，便于单测。"""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.rules = build_rules(settings)
        self._since: dict[str, float] = {r.id: 0.0 for r in self.rules}
        self._clear_since: dict[str, float] = {r.id: 0.0 for r in self.rules}
        self._active_since: dict[str, float] = {}
        self._active: set[str] = set()
        self._acknowledged = False
        self._triggered_at: float | None = None
        self._count = 0
        self._invalid_seconds = 0.0
        self._data_stale = False
        self._clock = 0.0
        self._last_values: dict[str, float] = {}

    # ------------------------------------------------------------------ 状态 ----
    @property
    def active(self) -> bool:
        return bool(self._active)

    @property
    def severity(self) -> AlarmSeverity | None:
        active_rules = [r for r in self.rules if r.id in self._active]
        if not active_rules:
            return None
        return max((r.severity for r in active_rules), key=lambda s: _SEVERITY_RANK[s])

    def snapshot(self) -> AlarmSnapshot:
        active_rules = [r for r in self.rules if r.id in self._active]
        severity = self.severity
        # 同级里按规则表顺序取第一条作为标题，理由列出全部活动规则。
        top = next((r for r in active_rules if r.severity == severity), None)

        reasons: list[str] = []
        for rule in active_rules:
            value = self._last_values.get(rule.metric)
            if value is None:
                continue
            started = self._active_since.get(rule.id, self._clock)
            held = max(0.0, self._clock - started)
            reasons.append(rule.describe(value, held))

        return AlarmSnapshot(
            active=bool(active_rules),
            severity=severity,
            title=top.title if top else None,
            message=top.message if top else None,
            advice=top.advice if top else None,
            reasons=reasons,
            triggered_at=self._triggered_at,
            acknowledged=self._acknowledged,
            data_stale=self._data_stale and bool(active_rules),
            count=self._count,
            active_rule_ids=[r.id for r in active_rules],
        )

    # ------------------------------------------------------------------ 评估 ----
    def update(
        self,
        heart_rate: float | None,
        hrv_rmssd: float | None,
        valid: bool,
        clock: float,
        dt: float,
    ) -> list[AlarmEvent]:
        """推进一帧。``valid`` 为假时冻结计时，不清除已有报警。"""
        events: list[AlarmEvent] = []
        self._clock = clock

        if not valid:
            # 数据不可用时不累计确认时长，也不拿"没数据"当成恢复。
            # 已经报出来的危险必须由有效数据证明解除。
            self._invalid_seconds += dt
            if self._active and self._invalid_seconds >= self.settings.alarm_stale_seconds:
                self._data_stale = True
            return events

        self._invalid_seconds = 0.0
        self._data_stale = False
        values = {"heartRateBpm": heart_rate, "hrvRmssd": hrv_rmssd}
        for name, value in values.items():
            if value is not None:
                self._last_values[name] = float(value)

        # 先处理已在报警的规则：满足清除条件并稳定足够久才解除。
        for rule in self.rules:
            value = values.get(rule.metric)
            if rule.id not in self._active or value is None:
                continue
            if rule.cleared(value):
                self._clear_since[rule.id] += dt
                if self._clear_since[rule.id] >= self.settings.alarm_clear_seconds:
                    self._active.discard(rule.id)
                    self._active_since.pop(rule.id, None)
                    self._clear_since[rule.id] = 0.0
                    self._since[rule.id] = 0.0
                    events.append(
                        AlarmEvent("cleared", rule.id, clock, rule.severity, value)
                    )
                    if not self._active:
                        # 一个报警周期结束，下一次触发重新计数、重新要求确认。
                        self._acknowledged = False
            else:
                self._clear_since[rule.id] = 0.0

        # 再处理未报警的规则：连续满足确认窗口才触发。
        for rule in self.rules:
            if rule.id in self._active:
                continue
            # 同指标同方向已有更高等级在报警时，低等级规则不累计也不触发，
            # 否则 HRV=7 会同时报「极低」和「偏低」，理由里出现两条同义项。
            if any(
                other.id in self._active
                and other.metric == rule.metric
                and other.direction == rule.direction
                and _SEVERITY_RANK[other.severity] > _SEVERITY_RANK[rule.severity]
                for other in self.rules
            ):
                self._since[rule.id] = 0.0
                continue
            value = values.get(rule.metric)
            if value is None or not rule.hit(value):
                self._since[rule.id] = 0.0
                continue

            self._since[rule.id] += dt
            if self._since[rule.id] < rule.confirm_seconds:
                continue

            # "是不是同一次报警"要在压掉低等级之前判断：
            # 先 discard 再判断，会把升级误算成新一次报警（count 多 1）。
            was_active = bool(self._active)
            # 同指标同方向只保留最高等级：临界触发时压掉警戒。
            superseded = [
                other
                for other in self.rules
                if other.id in self._active
                and other.metric == rule.metric
                and other.direction == rule.direction
                and _SEVERITY_RANK[other.severity] < _SEVERITY_RANK[rule.severity]
            ]
            for other in superseded:
                self._active.discard(other.id)
                self._active_since.pop(other.id, None)
                self._clear_since[other.id] = 0.0
                events.append(
                    AlarmEvent("cleared", other.id, clock, other.severity, value)
                )

            self._active.add(rule.id)
            # 报警是"满足确认窗口"才成立的，所以已持续时长从窗口起点算，
            # 否则刚触发那一刻会显示"已持续 0 秒"，看起来像误报。
            self._active_since[rule.id] = clock - rule.confirm_seconds
            self._since[rule.id] = 0.0
            # 新事件一律要求重新确认：升级不是"已读"就能带过的。
            self._acknowledged = False
            if not was_active:
                self._count += 1
                self._triggered_at = clock
                kind = "triggered"
            elif superseded:
                kind = "escalated"
            else:
                kind = "triggered"
            events.append(AlarmEvent(kind, rule.id, clock, rule.severity, value))

        return events

    # ------------------------------------------------------------------ 确认 ----
    def acknowledge(self, clock: float) -> AlarmEvent | None:
        """确认报警：只关闭声音与重复提示，报警本身保持到数据证明解除。"""
        if not self._active or self._acknowledged:
            return None
        self._acknowledged = True
        return AlarmEvent("acknowledged", None, clock, self.severity, None)
