"""放松度判定 + 颂钵推荐（模块名为历史遗留）。

一帧的路径：

1. **基线 z 分数**（``app.vector.build_vector``）：不利方向为正，
   只保留心率与 HRV，得到 arousal / comfort / stress / confidence。
2. **四档判定**（``classify``）：``relaxation = comfort``，
   按 −0.8 / −0.3 / 0.6 切成紧张、偏紧、平和、放松。
3. **目标映射**：目标镇静度与目标基频都随 relaxation 连续变化。
4. **推荐**（``recommend``）：
   ``0.72 档位适配 + 0.13 镇静度贴合 + 0.15 基频贴合``，
   再减重复惩罚与同档重复降权。

基频项的理由：本库 223 条素材实测 Spearman(f0, 镇静度) = −0.664，
越深沉的音频基频越低；紧张时需要低频厚重，放松时适合清亮音色。
用倍频程距离而不是赫兹差，避免低频段被过度惩罚。

合规：输出只用「紧张 / 偏紧 / 平和 / 放松」，不做诊断、不承诺疗效。
"""


from __future__ import annotations

import json
import math
import random
from collections import Counter
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

from .config import DEFAULT, Settings
from .vector import (
    StateVector,
    Vad,
    build_vector,
    clamp,
    map_axes,
    metric_zh,
    vad_alignment,
)

DATA_DIR = Path(__file__).resolve().parent / "data"
CATALOG_FILE = DATA_DIR / "audio_catalog.json"
RULES_FILE = DATA_DIR / "emotion_rules.json"
BACKGROUND_FILE = DATA_DIR / "background_catalog.json"
GUIDE_FILE = DATA_DIR / "guide_catalog.json"

# 放松档位的稳定顺序（v3.0.0）。模块名沿用 emotion.py 是历史原因，
# 内容已与情绪无关：现在只把一维放松度切成四档。
RELAXATION_LEVEL_ORDER: tuple[str, ...] = (
    "tense",
    "slightly_tense",
    "balanced",
    "relaxed",
)

# 兼容旧引用：api.py 里用这个名字做排序
EMOTION_LABEL_ORDER = RELAXATION_LEVEL_ORDER

# 是否主动弹窗提示。只有紧张与偏紧需要打断用户；
# 平和与放松仍会给候选（playSound 为真），但不主动打扰。
SUGGEST_LABELS: frozenset[str] = frozenset({"tense", "slightly_tense"})

__all__ = [
    "EMOTION_LABEL_ORDER",
    "RELAXATION_LEVEL_ORDER",
    "SUGGEST_LABELS",
    "AudioItem",
    "Candidate",
    "Catalog",
    "EmotionLabel",
    "EmotionResult",
    "Recommendation",
    "RecommendationResult",
    "RuleSet",
    "analyse",
    "classify",
    "contraindications",
    "disclaimer",
    "find_forbidden_words",
    "load_catalog",
    "load_rules",
    "map_axes",
    "recommend",
    "validate_rules",
]


# --------------------------------------------------------------------- 数据 ----
def _vad_tuple(raw: Any, default: tuple[float, float, float]) -> tuple[float, float, float]:
    if not raw:
        return default
    try:
        return (round(float(raw[0]), 3), round(float(raw[1]), 3), round(float(raw[2]), 3))
    except (TypeError, ValueError, IndexError):
        return default


@dataclass(frozen=True)
class EmotionLabel:
    """一个放松档位的定义。名字沿用 EmotionLabel 以免连锁改动。"""

    key: str
    level: int
    zh: str
    display: str
    rule: str
    summary: str
    # 该档位期望的音频镇静度（0 最轻、1 最深）。类内排序按"离它多近"排。
    target_calmness: float = 0.5
    play_sound: bool = True
    # 是否主动弹窗。平和/放松为 False——给候选但不打断用户。
    suggest: bool = True


@dataclass(frozen=True)
class AudioItem:
    id: str
    title: str
    version: str
    filename: str
    duration_seconds: float
    base_frequency_hz: float
    timbre_tag: str
    recommended_volume: float
    fade_in_seconds: float
    fade_out_seconds: float
    caution: str
    placeholder: bool = False
    # --- 镇静档位（v3.0.0 起）---
    level: int = 0  # 0 最轻 → 3 最深
    level_zh: str = ""  # 最轻 / 较轻 / 较深 / 最深
    calmness: float = 0.5  # 镇静度 0..1，类内排序按"离目标多近"算
    folder: str = ""  # 所在分类目录
    file: str = ""  # 相对 audioRoot 的原文件名

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "version": self.version,
            "filename": self.filename,
            "durationSeconds": self.duration_seconds,
            "baseFrequencyHz": self.base_frequency_hz,
            "timbreTag": self.timbre_tag,
            "recommendedVolume": self.recommended_volume,
            "fadeInSeconds": self.fade_in_seconds,
            "fadeOutSeconds": self.fade_out_seconds,
            "caution": self.caution,
            "placeholder": self.placeholder,
            "level": self.level,
            "levelZh": self.level_zh,
            "calmness": self.calmness,
            "folder": self.folder,
            "file": self.file or self.filename,
            # 播放器直接可用
            "fileUrl": f"/api/audio/{self.id}/file",
        }


@dataclass(frozen=True)
class Candidate:
    """规则表里的一行：某情绪下某音频的基础分与播放参数微调。"""

    label: str
    priority: int
    audio_id: str
    base_score: float
    rationale: str
    volume_delta: float = 0.0
    fade_in_delta: float = 0.0


@dataclass
class RuleSet:
    rules_version: str
    labels: dict[str, EmotionLabel]
    # v1.0.0 起以「状态 × 音频情绪」适配矩阵取代逐条音频规则。
    # candidates 仅为兼容旧规则表保留，正常应为空。
    affinity: dict[str, dict[str, float]] = field(default_factory=dict)
    candidates: dict[str, list[Candidate]] = field(default_factory=dict)
    playback: dict[str, Any] = field(default_factory=dict)
    compliance: dict[str, Any] = field(default_factory=dict)


@dataclass
class Catalog:
    catalog_version: str
    items: dict[str, AudioItem]
    # 镇静档位的切点，用于把 calmness 映射成档位（展示与校验用）
    cuts: tuple[float, ...] = ()
    audio_root: str = ""


def _read_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


@lru_cache(maxsize=4)
def load_rules(path: str | None = None) -> RuleSet:
    """读规则表。文件改动后需要重启服务（或清缓存），保证运行期版本稳定。"""
    raw = _read_json(Path(path) if path else RULES_FILE)
    labels = {
        item["key"]: EmotionLabel(
            key=item["key"],
            level=int(item.get("level", 0)),
            zh=item["zh"],
            display=item["display"],
            rule=item["rule"],
            summary=item["summary"],
            target_calmness=float(item.get("targetCalmness", 0.5)),
            # 缺省为 True（可播放）；只有明确写 false 的才不播。
            play_sound=bool(item.get("playSound", True)),
            # 缺省为 True；平和与放松在规则表里写 false，只给候选不打断。
            suggest=bool(item.get("suggest", True)),
        )
        for item in raw["labels"]
    }
    grouped: dict[str, list[Candidate]] = {}
    for item in raw.get("candidates", []):
        adjust = item.get("adjust", {})
        grouped.setdefault(item["label"], []).append(
            Candidate(
                label=item["label"],
                priority=int(item.get("priority", 0)),
                audio_id=item["audioId"],
                base_score=float(item["baseScore"]),
                rationale=item["rationale"],
                volume_delta=float(adjust.get("volumeDelta", 0.0)),
                fade_in_delta=float(adjust.get("fadeInDelta", 0.0)),
            )
        )
    for rows in grouped.values():
        rows.sort(key=lambda c: (-c.priority, -c.base_score))
    return RuleSet(
        rules_version=raw.get("rulesVersion", "unknown"),
        labels=labels,
        affinity={k: dict(v) for k, v in raw.get("affinity", {}).items()},
        candidates=grouped,
        playback=raw.get("playback", {}),
        compliance=raw.get("compliance", {}),
    )


@lru_cache(maxsize=4)
def load_catalog(path: str | None = None) -> Catalog:
    raw = _read_json(Path(path) if path else CATALOG_FILE)
    items = {
        item["id"]: AudioItem(
            id=item["id"],
            title=item.get("title", item["id"]),
            version=item.get("version", "unknown"),
            filename=item.get("filename", item.get("file", "")),
            duration_seconds=float(item.get("durationSeconds", 180.0)),
            base_frequency_hz=float(item.get("baseFrequencyHz", 0.0)),
            timbre_tag=item.get("timbreTag", ""),
            recommended_volume=float(item.get("recommendedVolume", 0.4)),
            fade_in_seconds=float(item.get("fadeInSeconds", 3.0)),
            fade_out_seconds=float(item.get("fadeOutSeconds", 0.8)),
            caution=item.get("caution", ""),
            placeholder=bool(item.get("placeholder", False)),
            level=int(item.get("level", 0)),
            level_zh=item.get("levelZh", ""),
            calmness=float(item.get("calmness", 0.5)),
            folder=item.get("folder", ""),
            file=item.get("file", item.get("filename", "")),
        )
        for item in raw["items"]
    }
    return Catalog(
        catalog_version=raw.get("catalogVersion", "unknown"),
        items=items,
        cuts=tuple(float(v) for v in raw.get("cuts", [])),
        audio_root=raw.get("audioRoot", ""),
    )


@lru_cache(maxsize=2)
def load_background(path: str | None = None) -> dict:
    """背景音库（故事 / 自然声）。与主音轨叠加，不参与推荐打分。"""
    raw = _read_json(Path(path) if path else BACKGROUND_FILE)
    return {
        "version": raw.get("catalogVersion", "unknown"),
        "root": raw.get("audioRoot", ""),
        "items": raw.get("items", []),
    }


@lru_cache(maxsize=2)
def load_guide(path: str | None = None) -> dict:
    """前置人声引导。播完才开始计颂钵时长，本身不计入干预时长。"""
    raw = _read_json(Path(path) if path else GUIDE_FILE)
    items = raw.get("items", [])
    if not items:
        return {}
    # 带上 audioRoot，路由层拼路径时要与 catalog 同源，避免两处各写一份
    return {**items[0], "_root": raw.get("audioRoot", "")}


def pick_background(seed: str) -> dict:
    """按音频编号确定性地挑一条背景音。

    用编号做随机种子，而不是每次 random.choice：同一首候选刷新页面后
    背景不会跳变，不同候选之间仍然是随机分配的。
    """
    items = load_background()["items"]
    if not items:
        return {}
    return random.Random(seed).choice(items)


# --------------------------------------------------------------- 情绪标签 ----
@dataclass
class EmotionResult:
    """一次放松度判定的结果，直接进日志与前端。

    名字沿用 EmotionResult（api.py 与 session.py 大量引用），
    但内容已与情绪无关：只有一个放松度标量加它落在哪一档。
    """

    label: str
    label_zh: str
    display: str
    summary: str
    level: int
    relaxation: float
    stress: float
    confidence: float
    rule: str
    drivers: list[dict]
    vector: StateVector
    # 该档位期望的音频镇静度与基频，推荐时按"离它多近"排类内顺序
    target_calmness: float = 0.5
    target_frequency_hz: float = 0.0
    play_sound: bool = True
    suggest: bool = True
    contributions: dict[str, dict[str, float]] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "label": self.label,
            "labelZh": self.label_zh,
            "display": self.display,
            "summary": self.summary,
            "level": self.level,
            "relaxation": self.relaxation,
            "stress": self.stress,
            "confidence": self.confidence,
            "rule": self.rule,
            "drivers": self.drivers,
            "targetCalmness": self.target_calmness,
            "targetFrequencyHz": self.target_frequency_hz,
            "playSound": self.play_sound,
            "suggest": self.suggest,
            "contributions": self.contributions,
            "vector": self.vector.to_dict(),
        }




def effective_frequency_weight(relaxation: float, settings: Settings) -> float:
    """边界状态下的基频权重折扣。

    relaxation 接近 0 时，档位本身可能在分界附近抖，目标基频不该被
    当成精确值；|relaxation| ≥ 2 时恢复满权重。返回的是**未归一化**
    的权重，最终仍会与适配度、镇静度一起归一化。
    """
    base = clamp(settings.emotion_recommend_frequency_weight, 0.0, 1.0)
    clarity = min(1.0, abs(relaxation) / 2.0)
    floor = clamp(settings.emotion_frequency_adaptive_floor, 0.0, 1.0)
    return base * (floor + (1.0 - floor) * clarity)


def target_frequency_hz(target_calmness: float, settings: Settings) -> float:
    """目标镇静度 → 期望的颂钵基频。

    越紧张（target 越高）越需要低频厚重的声音，越放松越适合清亮的音色。
    用对数插值而不是线性：人耳对频率的感知近似对数，且本库基频跨度
    从 43 Hz 到 1977 Hz，线性插值会把中低频全部挤到同一端。

    端点取自素材库的分位（5% ≈ 54 Hz、90% ≈ 578 Hz），略作外扩到 90/600，
    保证极端目标也有可匹配的候选，而不是全部落在容差之外。
    """
    low = max(20.0, settings.emotion_frequency_low_hz)
    high = max(low, settings.emotion_frequency_high_hz)
    t = clamp(target_calmness, 0.0, 1.0)
    return low * (high / low) ** (1.0 - t)


def frequency_fit(base_frequency_hz: float, target_hz: float, settings: Settings) -> float:
    """音频基频与目标基频的贴合度（0..1）。

    按倍频程计算距离：差 1 个八度扣一半，差满容差（默认 2 个八度）归零。
    用倍频程而不是赫兹差，是因为 80→160 Hz 与 800→1600 Hz 听感上是
    同一件事，用赫兹差会把低频段判得过分苛刻。

    基频缺失或非法时返回 0.5（中性），不因为一个坏字段把整条候选踢掉。
    """
    if not base_frequency_hz or base_frequency_hz <= 0 or target_hz <= 0:
        return 0.5
    tolerance = max(0.25, settings.emotion_frequency_tolerance_octaves)
    octaves = abs(math.log2(base_frequency_hz / target_hz))
    return clamp(1.0 - octaves / tolerance, 0.0, 1.0)


def _driver_text(name: str, value: float) -> str:
    direction = "高于" if value > 0 else "低于"
    return f"{metric_zh(name)}{direction}自身基线 {abs(value):.2f} 个稳健标准差"


def _build_drivers(
    vector: StateVector, settings: Settings
) -> list[dict]:
    """主导指标 → 便于解释「为什么判成这个」。取偏离最大的前三项。"""
    drivers: list[dict] = []
    for name, value in sorted(vector.zscores.items(), key=lambda kv: -abs(kv[1]))[:3]:
        if abs(value) < settings.emotion_driver_min_z:
            continue
        entry = vector.contributions.get(name, {})
        term = entry.get("toArousal", 0.0) or entry.get("toComfort", 0.0)
        drivers.append(
            {
                "metric": name,
                "z": round(value, 2),
                "contribution": round(term, 3),
                "text": _driver_text(name, value),
            }
        )
    return drivers


def classify(
    vector: StateVector,
    settings: Settings,
    rules: RuleSet | None = None,
    previous_label: str | None = None,
) -> EmotionResult:
    """状态向量 → 四档放松程度。只有一条主轴，不再做情绪判定树。

    放松度直接用 ``vector.comfort``：只保留心率与 HRV 后，两个指标方向一致
    （心率升高、HRV 降低都表示更紧张），comfort 的公式
    ``-(0.65·z_HRV + 0.35·z_HR)`` 本身就是"副交感相对交感的主导程度"，
    语义与放松度完全重合，不需要另起一套。

    四档由绝对阈值切分（见 ``settings.relaxation_*``）：
    ≤ −0.8 紧张、( −0.8, −0.3] 偏紧、( −0.3, 0.6] 平和、> 0.6 放松。

    ``previous_label`` 用于迟滞：落在分界线附近时保持上一档，避免界面每秒翻。
    """
    rules = rules or load_rules()
    relaxation = vector.comfort

    if relaxation <= settings.relaxation_tense_max:
        key = "tense"
    elif relaxation <= settings.relaxation_slight_max:
        key = "slightly_tense"
    elif relaxation <= settings.relaxation_calm_min:
        key = "balanced"
    else:
        key = "relaxed"

    if previous_label and previous_label in rules.labels and previous_label != key:
        margin = settings.emotion_hysteresis_margin
        near_cut = any(
            abs(relaxation - cut) <= margin
            for cut in (
                settings.relaxation_tense_max,
                settings.relaxation_slight_max,
                settings.relaxation_calm_min,
            )
        )
        if near_cut:
            key = previous_label

    spec = rules.labels.get(key)
    if spec is None:  # pragma: no cover - 规则表自检会先报错
        raise KeyError(f"规则表缺少放松档位：{key}")

    rule = f"{spec.rule}（本次 relaxation = {relaxation:+.2f}）"

    # 目标镇静度随紧张程度**连续**变化，而不是按档位取固定值。
    # 取固定值的话，同一档内从"很紧张"到"刚过线"推荐的三段音频完全相同，
    # 用户会觉得"怎么老是这几段"。连续映射之后，越紧张越往深档的深处挑。
    target = clamp(
        settings.relaxation_target_base - settings.relaxation_target_slope * relaxation,
        settings.relaxation_target_min,
        settings.relaxation_target_max,
    )

    target_hz = target_frequency_hz(target, settings)

    return EmotionResult(
        label=spec.key,
        label_zh=spec.zh,
        display=spec.display,
        summary=spec.summary,
        level=spec.level,
        relaxation=relaxation,
        stress=vector.stress,
        confidence=vector.confidence,
        rule=rule,
        drivers=_build_drivers(vector, settings),
        vector=vector,
        target_calmness=round(target, 3),
        target_frequency_hz=round(target_hz, 1),
        play_sound=spec.play_sound,
        suggest=spec.suggest,
        contributions=vector.contributions,
    )


def analyse(
    zscores: dict[str, float],
    settings: Settings,
    *,
    stability: float = 1.0,
    quality: float = 1.0,
    rules: RuleSet | None = None,
    previous_label: str | None = None,
) -> EmotionResult:
    """便捷入口：从 z 分数一步得到放松度结果（测试与回放用）。

    没有任何可用指标时返回一个"数据不足"的结果：置信度为 0、不播放。
    """
    if not zscores:
        rules = rules or load_rules()
        # 兜底到「平和」：没有指标时不能判成任何具体状态，
        # 平和不主动打扰（suggest=false），可保证"无数据不弹窗"。
        spec = rules.labels.get("balanced") or next(iter(rules.labels.values()))
        empty = build_vector({}, settings)
        return EmotionResult(
            label=spec.key,
            label_zh=spec.zh,
            display=spec.display,
            summary=spec.summary,
            level=spec.level,
            relaxation=0.0,
            stress=0.0,
            confidence=0.0,
            rule="没有可用的生理指标，无法判断",
            drivers=[],
            vector=empty,
            target_calmness=spec.target_calmness,
            target_frequency_hz=round(
                target_frequency_hz(spec.target_calmness, settings), 1
            ),
            play_sound=False,
            suggest=False,
        )
    vector = build_vector(zscores, settings, stability=stability, quality=quality)
    return classify(vector, settings, rules=rules, previous_label=previous_label)


# ------------------------------------------------------------------- 推荐 ----
@dataclass
class Recommendation:
    audio_id: str
    title: str
    version: str
    filename: str
    score: float
    rationale: list[str]
    playback: dict
    caution: str
    placeholder: bool
    rank: int = 0
    # --- 镇静档位（v3.0.0 起）---
    level: int = 0
    level_zh: str = ""
    calmness: float = 0.0
    folder: str = ""
    file: str = ""
    affinity: float = 0.0
    duration_seconds: float = 0.0
    # 基频贴合：音频基频与目标基频的倍频程距离（v3.2.0）
    frequency_fit: float = 0.0
    target_frequency_hz: float = 0.0

    def to_dict(self) -> dict:
        return {
            "rank": self.rank,
            "audioId": self.audio_id,
            "title": self.title,
            "version": self.version,
            "filename": self.filename,
            "file": self.file or self.filename,
            # 播放器直接可用的地址。没有这个字段，前端只能显示编号，
            # 根本拿不到要播的文件（v0.6.0 之前就是这样，点了播放没声音）。
            "fileUrl": f"/api/audio/{self.audio_id}/file",
            "folder": self.folder,
            "level": self.level,
            "levelZh": self.level_zh,
            "calmness": self.calmness,
            "affinity": self.affinity,
            "frequencyFit": self.frequency_fit,
            "targetFrequencyHz": self.target_frequency_hz,
            "durationSeconds": self.duration_seconds,
            "score": self.score,
            "rationale": self.rationale,
            "playback": self.playback,
            "caution": self.caution,
            "placeholder": self.placeholder,
        }


@dataclass
class RecommendationResult:
    emotion_label: str
    rules_version: str
    catalog_version: str
    items: list[Recommendation]
    fallback: bool
    note: str
    target_calmness: float | None = None
    target_frequency_hz: float | None = None
    # 被适配度门槛挡掉的音频档位及数量，便于解释"为什么某些档不会出现"
    excluded: dict = field(default_factory=dict)

    @property
    def top(self) -> Recommendation | None:
        return self.items[0] if self.items else None

    def to_dict(self) -> dict:
        return {
            "relaxationLabel": self.emotion_label,
            "rulesVersion": self.rules_version,
            "catalogVersion": self.catalog_version,
            "fallback": self.fallback,
            "note": self.note,
            "targetCalmness": self.target_calmness,
            "targetFrequencyHz": self.target_frequency_hz,
            "excluded": self.excluded,
            "items": [item.to_dict() for item in self.items],
        }


def recommend(
    emotion: EmotionResult,
    settings: Settings,
    rules: RuleSet | None = None,
    catalog: Catalog | None = None,
    limit: int = 3,
    recently_played: frozenset[str] = frozenset(),
) -> RecommendationResult:
    """放松档位 → 互补匹配的镇静音频。

        score = 0.72 × 档位适配度      # 越紧张给越深的音频（互补）
              + 0.28 × 镇静度贴合      # 同档内，越接近目标镇静度越前
              − 0.15（本场刚放过）
              − 0.06 × 同档已选条数

    互补关系写在规则表的 affinity 矩阵里，矩阵键是音频档位 "0".."3"，
    改策略只改矩阵，代码不动。
    """
    rules = rules or load_rules()
    catalog = catalog or load_catalog()

    target = emotion.target_calmness
    affinity = rules.affinity.get(emotion.label)
    fallback = False
    note = "按「档位互补 + 镇静度贴合」排序"
    if not affinity:
        fallback = True
        affinity = rules.affinity.get("balanced") or {}
        note = "规则表未覆盖该档位，兜底为平和档的映射"

    w_aff = clamp(settings.emotion_recommend_affinity_weight, 0.0, 1.0)
    w_calm = clamp(settings.emotion_recommend_calmness_weight, 0.0, 1.0)
    # 边界状态降低基频权重：档位可能抖动，目标基频不该被当成精确值。
    w_freq = effective_frequency_weight(emotion.relaxation, settings)
    total = (w_aff + w_calm + w_freq) or 1.0
    w_aff, w_calm, w_freq = w_aff / total, w_calm / total, w_freq / total
    target_hz = emotion.target_frequency_hz or target_frequency_hz(target, settings)

    floor = settings.emotion_recommend_affinity_floor
    default_duration = float(
        rules.playback.get("defaultDurationSeconds", settings.intervention_seconds)
    )
    max_duration = float(rules.playback.get("maxDurationSeconds", 300))
    duration = min(default_duration, max_duration)
    volume_by_level = rules.playback.get("volumeByLevel", {})
    fade_by_level = rules.playback.get("fadeInByLevel", {})

    pool: list[dict] = []
    excluded: Counter = Counter()
    for audio in catalog.items.values():
        key = str(audio.level)
        aff = affinity.get(key)
        if aff is None or aff < floor:
            excluded[audio.level_zh or key] += 1
            continue
        # 镇静度贴合：离目标越近分越高。用 0.5 作跨度归一化——
        # 两个档位的镇静度差通常在这个量级，超过 0.5 就算"完全不贴"。
        closeness = max(0.0, 1.0 - abs(audio.calmness - target) / 0.5)
        freq_fit = frequency_fit(audio.base_frequency_hz, target_hz, settings)
        pool.append(
            {
                "item": audio,
                "affinity": aff,
                "closeness": closeness,
                "freq": freq_fit,
                "base": w_aff * aff + w_calm * closeness + w_freq * freq_fit,
            }
        )

    picked: list[Recommendation] = []
    used_level: Counter = Counter()
    taken: set[str] = set()
    max_same = max(0, settings.emotion_max_same_per_list)
    relaxed = False

    while pool and len(picked) < max(1, limit):
        if not relaxed and max_same:
            still_room = any(
                used_level[r["item"].level] < max_same
                for r in pool
                if r["item"].id not in taken
            )
            if not still_room:
                relaxed = True

        best_score = None
        best = None
        for row in pool:
            audio = row["item"]
            if audio.id in taken:
                continue
            if not relaxed and max_same and used_level[audio.level] >= max_same:
                continue
            score = row["base"]
            if audio.id in recently_played:
                score -= 0.15
            score -= settings.emotion_diversity_penalty * used_level[audio.level]
            # 同档内若与已选音频基频太接近，降权，避免 Top-3 听起来几乎一样。
            close_to_picked = 0
            if audio.base_frequency_hz and audio.base_frequency_hz > 0:
                for chosen in picked:
                    other = chosen.playback.get("baseFrequencyHz") or 0
                    if other > 0 and abs(math.log2(audio.base_frequency_hz / other)) < (
                        settings.emotion_f0_diversity_octaves
                    ):
                        close_to_picked += 1
            score -= settings.emotion_f0_diversity_penalty * close_to_picked
            row["close"] = close_to_picked
            row["close"] = close_to_picked
            if best_score is None or score > best_score:
                best_score, best = score, row

        if best is None:
            break

        audio = best["item"]
        score = best_score
        close_to_picked = best.get("close", 0)
        close_to_picked = best.get("close", 0)
        reasons = [
            f"「{emotion.display}」下，{audio.level_zh}档音频适配度 {best['affinity']:.2f}"
        ]
        reasons.append(
            f"镇静度 {audio.calmness:.2f}（目标 {target:.2f}），贴合 {best['closeness']:.2f}"
        )
        reasons.append(
            f"基频 {audio.base_frequency_hz:.0f} Hz（目标 {target_hz:.0f} Hz），"
            f"贴合 {best['freq']:.2f}"
        )
        if audio.id in recently_played:
            reasons.append("本次会话刚播放过，降权避免重复")
        if close_to_picked:
            reasons.append("与已选音频基频接近，降权避免三段同质")
        if audio.duration_seconds and audio.duration_seconds < duration:
            reasons.append(
                f"素材 {audio.duration_seconds:.0f}s 短于播放时长 {duration:.0f}s，循环播放"
            )

        volume = clamp(
            float(volume_by_level.get(str(audio.level), audio.recommended_volume)),
            0.1,
            0.8,
        )
        # 背景音与引导不参与打分，只是随推荐项一起下发给播放器
        bg = pick_background(audio.id)
        guide = load_guide()
        fade_in = float(fade_by_level.get(str(audio.level), audio.fade_in_seconds))
        fade_out = min(
            audio.fade_out_seconds,
            float(rules.playback.get("fadeOutMustCompleteWithinSeconds", 1.0)),
        )

        picked.append(
            Recommendation(
                audio_id=audio.id,
                title=audio.title,
                version=audio.version,
                filename=audio.filename,
                score=round(score, 3),
                rationale=reasons,
                playback={
                    "durationSeconds": duration,
                    "volume": round(volume, 2),
                    "fadeInSeconds": round(fade_in, 1),
                    "fadeOutSeconds": round(fade_out, 1),
                    "loop": bool(audio.duration_seconds and audio.duration_seconds < duration),
                    "sourceDurationSeconds": audio.duration_seconds,
                    "baseFrequencyHz": audio.base_frequency_hz,
                    "timbreTag": audio.timbre_tag,
                    # 前置人声引导：播完才计时，本身不计入颂钵时长
                    "guideUrl": "/api/audio/guide/file",
                    "guideTitle": guide.get("title", "人声引导"),
                    "guideDurationSeconds": float(guide.get("durationSeconds") or 0.0),
                    # 背景音：与主音轨叠加，音量低于主音轨
                    "backgroundUrl": (
                        f"/api/audio/background/{bg['id']}/file" if bg else None
                    ),
                    "backgroundTitle": bg.get("title", ""),
                    "backgroundDurationSeconds": float(bg.get("durationSeconds") or 0.0),
                    "backgroundVolume": settings.background_volume,
                },
                caution=audio.caution,
                placeholder=audio.placeholder,
                level=audio.level,
                level_zh=audio.level_zh,
                calmness=audio.calmness,
                folder=audio.folder,
                file=audio.file,
                affinity=round(best["affinity"], 3),
                frequency_fit=round(best["freq"], 3),
                target_frequency_hz=round(target_hz, 1),
                duration_seconds=audio.duration_seconds,
            )
        )
        taken.add(audio.id)
        used_level[audio.level] += 1

    for index, item in enumerate(picked, start=1):
        item.rank = index

    return RecommendationResult(
        emotion_label=emotion.label,
        rules_version=rules.rules_version,
        catalog_version=catalog.catalog_version,
        items=picked,
        fallback=fallback,
        note=note,
        target_calmness=target,
        target_frequency_hz=round(target_hz, 1),
        excluded=dict(excluded),
    )


def find_forbidden_words(texts: list[str], rules: RuleSet | None = None) -> list[str]:
    """检查文案里有没有 D 组禁用词，用于自检与日志。"""
    rules = rules or load_rules()
    words = rules.compliance.get("forbiddenWords", [])
    hits: list[str] = []
    for text in texts:
        if not text:
            continue
        for word in words:
            if word in text:
                hits.append(word)
    return sorted(set(hits))


def disclaimer(rules: RuleSet | None = None) -> str:
    rules = rules or load_rules()
    return rules.compliance.get("disclaimer", "本推荐仅用于放松辅助，不做医疗诊断，不承诺疗效。")


def contraindications(rules: RuleSet | None = None) -> list[str]:
    rules = rules or load_rules()
    return list(rules.compliance.get("contraindications", []))


def validate_rules(
    rules: RuleSet | None = None,
    catalog: Catalog | None = None,
    settings: Settings | None = None,
) -> list[str]:
    """规则表 + 音频库的自检，返回问题列表（空表示没问题）。

    启动时调用。v3.0.0 起校验重点是三件事：
    档位是否齐全、互补矩阵是否覆盖四档、每档音频是否够撑起 Top-N。
    """
    rules = rules or load_rules()
    catalog = catalog or load_catalog()
    settings = settings or DEFAULT
    problems: list[str] = []

    for key in RELAXATION_LEVEL_ORDER:
        if key not in rules.labels:
            problems.append(f"规则表缺少放松档位：{key}")
    for key in rules.labels:
        if key not in RELAXATION_LEVEL_ORDER:
            problems.append(f"未知的放松档位：{key}")

    # 四档的 level 必须正好是 0..3 且不重复
    levels = sorted(lb.level for lb in rules.labels.values())
    if levels != [0, 1, 2, 3]:
        problems.append(f"档位编号应为 0..3 各一个，实际 {levels}")

    # --- 基频参数自检 ---
    if settings.emotion_frequency_low_hz <= 0:
        problems.append("基频下限必须大于 0")
    if settings.emotion_frequency_high_hz <= settings.emotion_frequency_low_hz:
        problems.append("基频上限必须大于下限")
    if settings.emotion_frequency_tolerance_octaves <= 0:
        problems.append("基频容差必须大于 0")
    if settings.emotion_recommend_frequency_weight < 0:
        problems.append("基频权重不能为负")

    # --- 互补矩阵完整性 ---
    if not rules.affinity:
        problems.append("规则表缺少 affinity 适配矩阵，推荐无法工作")
    audio_levels = {str(i) for i in range(4)}
    for label in rules.labels:
        row = rules.affinity.get(label)
        if row is None:
            problems.append(f"适配矩阵缺少档位：{label}")
            continue
        missing = audio_levels - set(row)
        if missing:
            problems.append(f"档位 {label} 的适配矩阵缺少音频档：{'、'.join(sorted(missing))}")
        spec = rules.labels[label]
        if spec.play_sound and max(row.values(), default=0.0) <= 0.0:
            problems.append(f"档位 {label} 标记为播放，但适配矩阵全为 0")

    # 互补性：紧张必须偏向深档、放松必须偏向浅档，写反了整套推荐就反了
    tense_row = rules.affinity.get("tense") or {}
    relaxed_row = rules.affinity.get("relaxed") or {}
    if tense_row and len(set(tense_row.values())) > 1:
        if max(tense_row, key=tense_row.get) != "3":
            problems.append("「紧张」的最优音频档不是 D3（最深），互补映射写反了")
    if relaxed_row and len(set(relaxed_row.values())) > 1:
        if max(relaxed_row, key=relaxed_row.get) != "0":
            problems.append("「放松」的最优音频档不是 D0（最轻），互补映射写反了")

    # --- 音频库完整性 ---
    if not catalog.items:
        problems.append("音频库为空")
    level_count: Counter = Counter()
    for item in catalog.items.values():
        if item.level not in (0, 1, 2, 3):
            problems.append(f"音频 {item.id} 的档位非法：{item.level}")
            continue
        level_count[item.level] += 1
        if not 0.0 <= item.calmness <= 1.0:
            problems.append(f"音频 {item.id} 的镇静度越界：{item.calmness}")
        if item.fade_out_seconds > float(
            rules.playback.get("fadeOutMustCompleteWithinSeconds", 1.0)
        ):
            problems.append(
                f"音频 {item.id} 的淡出 {item.fade_out_seconds}s 超过停止时限"
            )

    for lv in range(4):
        if level_count.get(lv, 0) < 3:
            problems.append(
                f"音频库 D{lv} 档只有 {level_count.get(lv, 0)} 条，不足 3 条候选"
            )

    # --- 合规：档位文案与音频标题不得出现禁用词 ---
    hits = find_forbidden_words(
        [label.display for label in rules.labels.values()]
        + [label.summary for label in rules.labels.values()],
        rules,
    )
    if hits:
        problems.append(f"规则文案出现禁用词：{'、'.join(hits)}")

    # 音频标题会直接显示给用户，必须一并检查。
    # 素材原名里确实有「颂钵治疗音乐」这类标题，构建阶段已净化，这里做兜底。
    title_hits = find_forbidden_words([item.title for item in catalog.items.values()], rules)
    if title_hits:
        problems.append(f"音频标题出现禁用词：{'、'.join(title_hits)}")

    return problems
