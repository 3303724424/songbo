"""会话结果评估：这次播放到底有没有观察到改善，以及能不能据此下结论。

为什么单独一个模块

「听完没效果」这句话有两个层次，混在一起会出事：

1. **这次会话的数据里观察到什么**——压力分降没降、情绪是不是一直挂在负面标签上。
   这一层任何数据都能算，包括模拟数据。
2. **能不能把这个观察当成"这个人的结论"**——只有真实雷达数据才可以。
   模拟数据由脚本驱动、与播放解耦，拿它去评价一个人是无效的。

所以 ``Outcome`` 同时带 ``verdict``（观察结果）和 ``conclusive``（能否下结论）。
面板和导出都按这两条分别展示，避免把"脚本没写恢复阶段"记成"这位用户对颂钵无反应"。

用词纪律

输出一律用「未观察到改善」「本次会话未观察到趋势变化」，
**不使用**「无效」「治疗失败」「无应答者」这类带诊断或疗效判断的说法。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .config import Settings
from .schemas import SourceMode, TrendResult

# 仅心率三分类中，躁动与低缓都视为尚未回到平静区间。
NEGATIVE_LABELS: frozenset[str] = frozenset({"agitated", "low"})


class OutcomeVerdict:
    """观察结果。用字符串常量而不是 Enum，方便直接进 JSON。"""

    NOT_ATTEMPTED = "not_attempted"  # 没接受播放，无从评估
    INSUFFICIENT_DATA = "insufficient_data"  # 复测样本不够或数据不可用
    IMPROVED = "improved"  # 趋势更平稳
    NO_CLEAR_CHANGE = "no_clear_change"  # 播放了，但没观察到改善


VERDICT_TEXT = {
    OutcomeVerdict.NOT_ATTEMPTED: "未播放，无法评估",
    OutcomeVerdict.INSUFFICIENT_DATA: "数据不足，无法评估",
    OutcomeVerdict.IMPROVED: "观察到趋势更平稳",
    OutcomeVerdict.NO_CLEAR_CHANGE: "未观察到明显改善",
}


@dataclass
class Outcome:
    verdict: str
    # 本次观察能否作为"这位用户"的结论。模拟数据一律 False。
    conclusive: bool
    reasons: list[str] = field(default_factory=list)
    stress_before: float | None = None
    stress_after: float | None = None
    stress_line: float | None = None
    negative_ratio: float | None = None
    # 播放后情绪是否一直挂在负面标签上（"一直情绪紧张"）
    persistent_negative: bool = False
    retest_samples: int = 0
    note: str = ""

    @property
    def needs_follow_up(self) -> bool:
        """是否值得记录下来、后续人工看一眼。

        只认"播放过 + 能下结论 + 未观察到改善"三者同时成立。
        模拟数据不会被标记——那是数据来源的问题，不是人的问题。
        """
        return (
            self.verdict == OutcomeVerdict.NO_CLEAR_CHANGE
            and self.conclusive
        )

    def to_dict(self) -> dict:
        return {
            "verdict": self.verdict,
            "verdictText": VERDICT_TEXT.get(self.verdict, self.verdict),
            "conclusive": self.conclusive,
            "needsFollowUp": self.needs_follow_up,
            "reasons": self.reasons,
            "stressBefore": self.stress_before,
            "stressAfter": self.stress_after,
            "stressLine": self.stress_line,
            "negativeRatio": self.negative_ratio,
            "persistentNegative": self.persistent_negative,
            "retestSamples": self.retest_samples,
            "note": self.note,
        }


def _ratio(values: list[str], target: frozenset[str]) -> float | None:
    usable = [v for v in values if v]
    if not usable:
        return None
    return sum(1 for v in usable if v in target) / len(usable)


def evaluate(
    *,
    settings: Settings,
    played: bool,
    trend: TrendResult | None,
    trigger_score: float,
    retest_scores: list[float],
    post_playback_labels: list[str],
    source_mode: SourceMode,
    playback_coupled: bool,
    has_recovery_phase: bool,
) -> Outcome:
    """算一次会话的观察结果。纯函数，输入全是标量/列表，便于单测。"""
    conclusive = source_mode in (SourceMode.RADAR, SourceMode.PPG)
    negative_ratio = _ratio(post_playback_labels, NEGATIVE_LABELS)
    samples = len([s for s in retest_scores if s is not None])
    valid = [s for s in retest_scores if s is not None]
    stress_after = round(sum(valid) / len(valid), 3) if valid else None
    stress_line = round(
        min(trigger_score - 0.4, settings.stress_score_threshold * 0.8), 3
    )

    base = Outcome(
        verdict=OutcomeVerdict.NOT_ATTEMPTED,
        conclusive=conclusive,
        stress_before=round(trigger_score, 3),
        stress_after=stress_after,
        stress_line=stress_line,
        negative_ratio=None if negative_ratio is None else round(negative_ratio, 3),
        retest_samples=samples,
    )

    if not played:
        base.reasons = ["用户未接受播放，没有可比较的复测数据"]
        base.note = "本次会话未播放，不参与效果评估"
        return base

    if trend is None or trend is TrendResult.INSUFFICIENT_DATA:
        base.verdict = OutcomeVerdict.INSUFFICIENT_DATA
        base.reasons = [f"复测有效样本 {samples} 条，不足以判断趋势"]
        base.note = "数据不足，不做任何效果结论"
        return base

    if trend is TrendResult.STEADIER:
        base.verdict = OutcomeVerdict.IMPROVED
        base.reasons = [f"复测压力分均值 {stress_after}，低于判定线 {stress_line}"]
        base.note = (
            "仅描述本次会话的趋势变化，不代表疗效"
            if conclusive
            else "当前为模拟数据，仅作为流程记录，不能用于评价用户"
        )
        return base

    # NO_CLEAR_CHANGE：把"为什么没改善"拆开说，别混成一句"没效果"
    base.verdict = OutcomeVerdict.NO_CLEAR_CHANGE
    persistent = (
        negative_ratio is not None
        and negative_ratio >= settings.outcome_persistent_negative_ratio
    )
    base.persistent_negative = persistent

    if persistent:
        base.reasons.append(
            f"播放后 {negative_ratio:.0%} 的判定仍处于负面情绪标签，情绪没有缓解"
        )
    if stress_after is not None and stress_after >= stress_line:
        base.reasons.append(
            f"复测压力分均值 {stress_after} 未降到判定线 {stress_line} 以下"
        )
    if not conclusive:
        if not playback_coupled:
            base.note = (
                "当前为模拟数据且本场景与播放解耦：数值由脚本生成，"
                "改善与否都反映不了真实效果；仅作为流程记录，不能用于评价用户"
            )
        elif not has_recovery_phase:
            base.note = (
                "当前为模拟数据，本场景未设计恢复阶段，不改善属预期；"
                "仅作为流程记录，不能用于评价用户"
            )
        else:
            base.note = "当前为模拟数据，仅作为流程记录，不能用于评价用户"
    else:
        base.note = (
            "真实数据下可记录为「本次会话未观察到改善」，"
            "但不构成对该用户的诊断或疗效判断"
        )
    return base


def summarise(outcomes: list[dict]) -> dict:
    """按场景和结论汇总多条会话结果。

    注意 ``evaluable`` 与 ``recorded`` 是两个口径：
    - ``recorded``：所有会话都计入，方便看全貌；
    - ``evaluable``：只有能下结论的才计入，模拟数据在这里是 0。
    混用会把模拟数据的固有行为算成"用户无反应"。
    """
    by_verdict: dict[str, int] = {}
    by_scenario: dict[str, dict] = {}
    for item in outcomes:
        verdict = item["outcome"]["verdict"]
        by_verdict[verdict] = by_verdict.get(verdict, 0) + 1
        scenario = item.get("scenario") or "unknown"
        bucket = by_scenario.setdefault(
            scenario,
            {
                "scenario": scenario,
                "sessions": 0,
                "evaluable": 0,
                "noClearChange": 0,
                "improved": 0,
                "persistentNegative": 0,
            },
        )
        bucket["sessions"] += 1
        if item["outcome"]["conclusive"]:
            bucket["evaluable"] += 1
            if verdict == OutcomeVerdict.NO_CLEAR_CHANGE:
                bucket["noClearChange"] += 1
            elif verdict == OutcomeVerdict.IMPROVED:
                bucket["improved"] += 1
        if item["outcome"]["persistentNegative"]:
            bucket["persistentNegative"] += 1

    return {
        "total": len(outcomes),
        "byVerdict": by_verdict,
        "byScenario": list(by_scenario.values()),
        "evaluable": sum(1 for x in outcomes if x["outcome"]["conclusive"]),
        "needsFollowUp": sum(1 for x in outcomes if x["outcome"]["needsFollowUp"]),
    }
