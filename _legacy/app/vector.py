"""状态向量：情绪判定、压力评分、推荐排序三者共用的唯一真源。

为什么需要这个模块（v0.3.0 重构）

v0.2.0 里同一份 z 分数被算了三遍：

- 状态机 ``stressScore = Σ(w·max(0,z)) / Σw``
- 情绪层 ``arousal / comfort`` 两级合成
- 推荐层只看情绪标签 + 强度

三套口径互不校验，于是出现了"情绪说平静、压力分满格"这类自相矛盾的输出。
本模块把它收成一个 ``StateVector``：**一帧只算一次，三处共用**。

坐标约定（全文唯一）

``z`` 一律是"不利方向为正"：z > 0 表示该指标比个人基线更差。
因此——

- 唤醒度 ``arousal``：所有指标 z 的正向部分加权（z 越大越激活），单向强度，反向不抵消；
- 舒适度 ``comfort``：所有指标 z 的反向加权（z 越大越不舒适），双向坐标，保留负号。

v0.2.0 的 ``_AROUSAL_DIR`` / ``_COMFORT_DIR`` 曾按"原始值方向"再翻一次符号，
而 z 本身已经是翻转过的（``METRIC_DIRECTION``），结果 HRV 被翻了两次：
HRV 下降（本该更紧张）被算成"更舒适"，HRV 上升被算成"高度激活"。
现在方向直接从 ``METRIC_DIRECTION`` 派生，不再有第二份方向表。

VAD 三维（v0.3.0 起为连续量）

======== ===========================================================  ========
维度      计算方式                                                   取值
======== ===========================================================  ========
V 效价    tanh(comfort / scale)                                      -1 .. 1
A 唤醒    floor + (1-floor)·tanh(arousal / scale)                    0 .. 1
D 掌控感  -1 + 2·(w_stab·stability + w_agree·agreement + w_qual·quality)  -1 .. 1
======== ===========================================================  ========

D 的输入与 V、A **相互独立**：V 来自舒适度、A 来自唤醒度、D 来自
"指标波动大小 / 方向一致性 / 信号质量"三个可测量。需要说清楚的是，
D 在这里是"状态可控性"的工程代理量，不是心理学量表意义上的掌控感，
接口与文档都按代理量标注，避免过度解读。
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from .config import Settings
from .schemas import METRIC_DIRECTION

# z 空间里各指标对两个轴的方向。因为 z 已经是"不利方向为正"，
# 所以两个轴的方向对所有指标都一致——这正是"不该有第二份方向表"的意思。
AROUSAL_DIRECTION = +1  # z 越大越激活
COMFORT_DIRECTION = -1  # z 越大越不舒适

_METRIC_ZH = {
    "respBpm": "呼吸率",
    "heartRateBpm": "心率",
    "hrvRmssd": "HRV",
    "edaUs": "皮肤电导",
}


# ------------------------------------------------------------------- VAD ----
@dataclass(frozen=True)
class Vad:
    """一个三维情绪向量。V、D 取值 -1..1，A 取值 0..1。"""

    valence: float
    arousal: float
    dominance: float

    def to_list(self) -> list[float]:
        return [round(self.valence, 3), round(self.arousal, 3), round(self.dominance, 3)]

    def to_dict(self) -> dict:
        return {
            "valence": round(self.valence, 3),
            "arousal": round(self.arousal, 3),
            "dominance": round(self.dominance, 3),
        }


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


# --------------------------------------------------------------- 两轴合成 ----
def _axis(
    zscores: dict[str, float],
    present: list[str],
    primary: str,
    primary_weight: float,
    direction: int,
    signed: bool,
) -> tuple[float, dict[str, float]]:
    """单轴合成，返回 (轴值, 逐指标贡献)。

    ``signed=False``（唤醒度）：只累计正向分量，反向记 0——唤醒是"单向强度"，
    用户比基线更放松时不该被算成"负激活"。
    ``signed=True``（舒适度）：保留符号——舒适是"双向坐标"，
    低于基线必须能被表达，否则"恢复不足"这一支永远判不到。
    """
    flipped = {n: direction * zscores[n] for n in present}

    def take(value: float) -> float:
        return value if signed else max(0.0, value)

    others = [n for n in flipped if n != primary]
    rest = sum(take(flipped[n]) for n in others) / len(others) if others else 0.0

    contributions: dict[str, float] = {}
    if primary in flipped:
        value = primary_weight * take(flipped[primary]) + (1.0 - primary_weight) * rest
        share = (1.0 - primary_weight) / len(others) if others else 0.0
        for name in flipped:
            weight = primary_weight if name == primary else share
            contributions[name] = round(weight * take(flipped[name]), 3)
    else:
        # 主力指标缺失（例如雷达模式没有 HRV）：用其余指标均值兜底，不做缩水。
        value = rest
        for name in flipped:
            contributions[name] = round(take(flipped[name]) / len(others), 3) if others else 0.0
    return value, contributions


def map_axes(
    zscores: dict[str, float], settings: Settings
) -> tuple[dict[str, float], dict[str, dict[str, float]]]:
    """z 分数（不利方向为正）→ (arousal, comfort) 及逐指标贡献。

        arousal = 0.60·max(0, 心率 z) + 0.40·mean(其余指标 z 的正向部分)
        comfort = -(0.65·HRV z + 0.35·mean(其余指标 z))

    主力指标加权更高（心率占唤醒 60%，HRV 占舒适 65%），其余指标做交叉验证。
    刻意不沿用状态机早期那种带符号加权平均：那会让"心率升 +2、HRV 降 -2"
    在分子里互相抵消成 0，而生理上二者都代表更紧张。
    """
    present = [name for name in zscores if name in METRIC_DIRECTION]
    if not present:
        return {"arousal": 0.0, "comfort": 0.0}, {}

    arousal, a_contrib = _axis(
        zscores,
        present,
        settings.emotion_arousal_primary,
        settings.emotion_arousal_primary_weight,
        AROUSAL_DIRECTION,
        signed=False,
    )
    comfort, c_contrib = _axis(
        zscores,
        present,
        settings.emotion_comfort_primary,
        settings.emotion_comfort_primary_weight,
        COMFORT_DIRECTION,
        signed=True,
    )

    contributions = {
        name: {
            "z": round(zscores[name], 3),
            "toArousal": a_contrib.get(name, 0.0),
            "toComfort": c_contrib.get(name, 0.0),
            # 方向按 z 空间给出：+1 表示"z 变大 → 该轴变大"
            "directionOnArousal": AROUSAL_DIRECTION,
            "directionOnComfort": COMFORT_DIRECTION,
        }
        for name in present
    }
    return {"arousal": round(arousal, 3), "comfort": round(comfort, 3)}, contributions


# ------------------------------------------------------------- 派生量计算 ----
def agreement_of(zscores: dict[str, float], comfort: float, settings: Settings) -> float:
    """指标方向与舒适度结论的一致度（0..1）。

    comfort > 0（比基线更舒适）时，支撑它的证据应当是 z < 0（指标更好）；
    comfort < 0 时反之。v0.2.0 这里判成了 ``v * sign > 0``，符号写反，
    导致"所有指标都变差"被算成方向不一致、置信度反而降低。
    """
    if not zscores:
        return 0.0
    sign = 1.0 if comfort >= 0 else -1.0
    counted = 0
    supporting = 0
    for value in zscores.values():
        # 噪声级偏离不参与投票，否则平稳时全由抖动决定一致度。
        if abs(value) < settings.emotion_driver_min_z:
            continue
        counted += 1
        if value * sign < 0:
            supporting += 1
    if counted == 0:
        return 1.0  # 没有任何实质性偏离，不存在反面证据
    return supporting / counted


def stability_of(volatility: float, settings: Settings) -> float:
    """窗口内波动 → 稳定性（0..1）。波动越大越不稳定。"""
    scale = max(1e-6, settings.emotion_stability_volatility_scale)
    return clamp(1.0 - volatility / scale, 0.0, 1.0)


def quality_of(signal_quality: float | None, motion_level: float | None) -> float:
    """信号质量与体动 → 数据可信度（0..1），供 D 维度与置信度使用。"""
    quality = 1.0
    if signal_quality is not None:
        quality = clamp(signal_quality / 100.0, 0.0, 1.0)
    if motion_level is not None:
        quality *= clamp(1.0 - motion_level, 0.0, 1.0)
    return quality


def weighted_stress(zscores: dict[str, float], settings: Settings) -> float:
    """压力分：按生理可信度加权的"不利偏离"均值，量纲与 v0.2.0 一致。

    只累计不利方向（向好不抵扣），权重来自 ``metric_weights``。
    与 ``arousal`` 同源同窗口，区别只是聚合权重与单调方向：
    arousal 强调心率（自主神经激活主指标），stress 按四指标的可信度等权。
    两者必须同向变化——这是"一致的链路"的硬约束，测试里有断言。
    """
    total_weight = 0.0
    acc = 0.0
    for name, z in zscores.items():
        weight = 0.0
        for key, value in settings.metric_weights:
            if key == name:
                weight = value
                break
        if weight <= 0:
            continue
        total_weight += weight
        acc += weight * max(0.0, z)
    if total_weight <= 0:
        return 0.0
    return acc / total_weight


def to_vad(
    arousal: float,
    comfort: float,
    stability: float,
    agreement: float,
    quality: float,
    settings: Settings,
) -> Vad:
    """两轴 + 三个独立输入 → 连续 VAD。"""
    valence = math.tanh(comfort / max(1e-6, settings.emotion_vad_valence_scale))
    floor = clamp(settings.emotion_vad_arousal_floor, 0.0, 0.9)
    activation = math.tanh(max(0.0, arousal) / max(1e-6, settings.emotion_vad_arousal_scale))
    arousal_dim = clamp(floor + (1.0 - floor) * activation, 0.0, 1.0)

    w_stab = settings.emotion_dominance_stability_weight
    w_agree = settings.emotion_dominance_agreement_weight
    w_qual = settings.emotion_dominance_quality_weight
    total = w_stab + w_agree + w_qual
    dominance = -1.0 + 2.0 * (
        (w_stab * stability + w_agree * agreement + w_qual * quality) / max(1e-6, total)
    )
    return Vad(
        valence=round(clamp(valence, -1.0, 1.0), 3),
        arousal=round(arousal_dim, 3),
        dominance=round(clamp(dominance, -1.0, 1.0), 3),
    )


# ------------------------------------------------------------- 状态向量 ----
@dataclass(frozen=True)
class StateVector:
    """一帧的完整状态。情绪、压力、推荐都只读这一个对象。"""

    arousal: float
    comfort: float
    stress: float
    intensity: float
    confidence: float
    agreement: float
    stability: float
    quality: float
    vad: Vad
    zscores: dict[str, float] = field(default_factory=dict)
    contributions: dict[str, dict[str, float]] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "arousal": round(self.arousal, 3),
            "comfort": round(self.comfort, 3),
            "stress": round(self.stress, 3),
            "intensity": round(self.intensity, 3),
            "confidence": round(self.confidence, 3),
            "agreement": round(self.agreement, 3),
            "stability": round(self.stability, 3),
            "quality": round(self.quality, 3),
            "vad": self.vad.to_dict(),
        }


def build_vector(
    zscores: dict[str, float],
    settings: Settings,
    *,
    stability: float = 1.0,
    quality: float = 1.0,
) -> StateVector:
    """一帧只调一次，得到情绪/压力/推荐共用的 StateVector。"""
    # 只保留 settings.active_metrics 里的指标。v3.0.0 起只有心率与 HRV，
    # 即使数据流里还带着呼吸率/皮肤电导，也不让它们进入任何聚合——
    # 否则 comfort 的"其余指标均值"会偷偷把停用的指标算进去。
    active = set(settings.active_metrics or ())
    if active:
        zscores = {k: v for k, v in zscores.items() if k in active}

    axes, contributions = map_axes(zscores, settings)
    arousal = max(0.0, axes["arousal"])
    comfort = axes["comfort"]

    agreement = agreement_of(zscores, comfort, settings)
    stress = weighted_stress(zscores, settings)

    ceiling = max(1e-6, settings.emotion_tense_arousal_min * settings.emotion_intensity_ceiling_ratio)
    intensity = clamp(arousal / ceiling, 0.0, 1.0)

    usable = len([1 for name in zscores if name in METRIC_DIRECTION])
    evidence = min(1.0, usable / 3.0)
    confidence = clamp(
        0.45 * evidence + 0.35 * agreement + 0.20 * stability,
        0.0,
        0.97,
    )

    return StateVector(
        arousal=round(arousal, 3),
        comfort=round(comfort, 3),
        stress=round(stress, 3),
        intensity=round(intensity, 3),
        confidence=round(confidence, 3),
        agreement=round(agreement, 3),
        stability=round(stability, 3),
        quality=round(quality, 3),
        vad=to_vad(arousal, comfort, stability, agreement, quality, settings),
        zscores={k: round(v, 3) for k, v in zscores.items()},
        contributions=contributions,
    )


# --------------------------------------------------------- 推荐用的几何 ----
def vad_components(vad: Vad) -> tuple[float, float, float]:
    return (vad.valence, vad.arousal, vad.dominance)


def _normalize_weight(name: str, settings: Settings) -> float:
    for key, value in settings.emotion_vad_match_weights:
        if key == name:
            return value
    return 0.0


_DIM_SPAN = {"valence": 2.0, "arousal": 1.0, "dominance": 2.0}


def vad_distance(a: Vad, b: Vad, settings: Settings) -> float:
    """两个 VAD 之间的加权归一化距离（0..1）。"""
    names = ("valence", "arousal", "dominance")
    av = vad_components(a)
    bv = vad_components(b)
    total = 0.0
    for index, name in enumerate(names):
        span = _DIM_SPAN[name]
        weight = _normalize_weight(name, settings)
        delta = (av[index] - bv[index]) / span
        total += weight * delta * delta
    return min(1.0, math.sqrt(total))


def vad_alignment(current: Vad, goal: Vad, audio: Vad, settings: Settings) -> float:
    """音频与"目标补偿"的匹配度（0..1）。

    两件事各占一部分：

    **贴合度（0.62）**——这段音频的特征离目标状态有多近。
    它让"目标要低唤醒"时，A 更低的音色自然胜出，不依赖任何硬编码。

    **对症度（0.38）**——从当前状态走向目标，这段音频带的方向对不对。
    它让同一情绪标签下、用户越偏离时排序能跟着变。

    只用余弦会有个毛病：所有音频相对当前状态的方向都差不多，
    SB-01 和 SB-02 都能拿到 0.98 以上，等于没区分开。加上贴合度后才拉得开。
    """
    closeness = 1.0 - vad_distance(audio, goal, settings)

    names = ("valence", "arousal", "dominance")
    current_v = vad_components(current)
    goal_v = vad_components(goal)
    audio_v = vad_components(audio)
    weights = [_normalize_weight(name, settings) for name in names]

    gap: list[float] = []
    delta: list[float] = []
    for index, name in enumerate(names):
        span = _DIM_SPAN[name]
        gap.append((goal_v[index] - current_v[index]) / span)
        delta.append((audio_v[index] - current_v[index]) / span)

    gap_norm = math.sqrt(sum(w * g * g for w, g in zip(weights, gap)))
    delta_norm = math.sqrt(sum(w * d * d for w, d in zip(weights, delta)))
    if gap_norm < 1e-6 or delta_norm < 1e-6:
        alignment = 0.5  # 已在目标状态，或音频与当前无差别：无从判断
    else:
        dot = sum(w * g * d for w, g, d in zip(weights, gap, delta))
        alignment = 0.5 + 0.5 * (dot / (gap_norm * delta_norm))

    return clamp(0.62 * closeness + 0.38 * alignment, 0.0, 1.0)


def metric_zh(name: str) -> str:
    return _METRIC_ZH.get(name, name)
