"""仅心率三分类 + 颂钵推荐。

把心率分为躁动、平静、低缓，再由状态落到「放哪一段颂钵」。
本模块只做纯函数式计算，不碰网络、不碰文件写入，方便单测和回放。

三层结构（v0.3.0 起三处共用同一个 ``StateVector``）：

1. **生理 → 状态向量**（``app.vector.build_vector``）
   z 分数（不利方向为正）→ arousal / comfort / stress / intensity / confidence / VAD。
   方向只有一个真源 ``METRIC_DIRECTION``，本模块不再维护第二份方向表。
   v0.2.0 曾维护第二份方向表，把指标方向翻了两次：
   本该更紧张的偏离被算成"更舒适"。已删除。

2. **心率 → 三类状态**（``classify``）
   只读取原始 BPM 与心率相对个人基线的偏离，其他指标不参与分类。

3. **心率状态 + 偏离强度 + VAD → 颂钵候选**（``recommend``）
   打分 = 类别适配 + 偏离强度匹配 + VAD 匹配 + 代表性 − 重复惩罚。
   VAD 参与排序后，原来那段硬编码"越是紧张越给 SB-01"的特例被几何关系取代。

合规：输出文案只用「躁动 / 平静 / 低缓」，
不出现任何诊断或疗效表述，禁止词表在 emotion_rules.json 里。
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

from .config import Settings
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
# backend_heart/ 根目录：音频素材、人声引导都在这一层
BACKEND_ROOT = Path(__file__).resolve().parents[2]
CATALOG_FILE = DATA_DIR / "audio_catalog.json"
RULES_FILE = DATA_DIR / "emotion_rules.json"

# 状态标签的稳定顺序，用于日志与前端对齐。
EMOTION_LABEL_ORDER: tuple[str, ...] = (
    "agitated",
    "calm",
    "low",
)

# 需要播放音声的标签（平静除外）。判定与推荐都读这一份。
PLAYABLE_LABELS: frozenset[str] = frozenset({"agitated", "low"})

__all__ = [
    "EMOTION_LABEL_ORDER",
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
    key: str
    zh: str
    display: str
    rule: str
    summary: str
    # 该情绪的"目标状态"：推荐时用来判断"哪段音频能把人往这个方向带"。
    goal_vad: tuple[float, float, float] = (0.45, 0.32, 0.50)
    # 是否播放音声。平静为 False——需求明确要求「平静不需要听音声」。
    # 用声明式字段而不是在代码里写 `if label == "calm"`，这样加新标签时
    # 不用改判定逻辑，改规则表即可。
    play_sound: bool = True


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
    # 该音色自身的情绪特征（V, A, D），参与推荐匹配。
    vad_profile: tuple[float, float, float] = (0.45, 0.40, 0.45)
    # --- 心率调节方向 ---
    emotion: str = ""  # high / down
    emotion_zh: str = ""  # 躁动调节 / 低缓调节
    folder: str = ""  # 所在分类目录
    file: str = ""  # 相对 audioRoot 的原文件名
    representativeness: float = 0.0  # 分类把握，同情绪内越靠前越典型
    label_source: str = ""  # name=人工标注 / acoustic=声学判定
    classification_score: float = 0.0  # high/down 匹配分，越高越典型
    classification_margin: float = 0.0  # 距离分类边界的余量
    spectral_centroid_hz: float = 0.0
    lowness: float = 0.0
    beat_band: str = ""

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "fileUrl": f"/api/audio/{self.id}/file",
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
            "emotion": self.emotion,
            "emotionZh": self.emotion_zh,
            "folder": self.folder,
            "file": self.file or self.filename,
            "representativeness": self.representativeness,
            "labelSource": self.label_source,
            "classificationScore": self.classification_score,
            "classificationMargin": self.classification_margin,
            "spectralCentroidHz": self.spectral_centroid_hz,
            "lowness": self.lowness,
            "beatBand": self.beat_band,
            "vadProfile": {
                "valence": self.vad_profile[0],
                "arousal": self.vad_profile[1],
                "dominance": self.vad_profile[2],
            },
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
    # high/down → VAD，音频库的整体坐标表
    emotion_vad: dict[str, tuple[float, float, float]] = field(default_factory=dict)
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
            zh=item["zh"],
            display=item["display"],
            rule=item["rule"],
            summary=item["summary"],
            goal_vad=_vad_tuple(item.get("goalVad"), (0.45, 0.32, 0.50)),
            # 缺省为 True（可播放）；只有明确写 false 的才不播。
            play_sound=bool(item.get("playSound", True)),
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


def _resolve_audio_root(raw_root: str | None) -> str:
    """把清单里的素材根目录解析成当前机器上真实存在的路径。

    audio_catalog.json 里可能残留生成它的那台机器的绝对路径
    （例如 ``D:\\ccy\\AI-Project\\...``）。直接使用会让所有音频 404，
    表现为"推荐正常、点播放没声音"。这里按以下顺序解析：

    1. 绝对路径且存在 → 直接用；
    2. 相对路径 → 相对 backend_heart/；
    3. 原路径不存在 → 退回 backend_heart/ 下的同名目录。
    """
    if not raw_root:
        return ""
    candidate = Path(raw_root)
    if not candidate.is_absolute():
        candidate = BACKEND_ROOT / candidate
    if candidate.is_dir():
        return str(candidate)
    fallback = BACKEND_ROOT / candidate.name
    if fallback.is_dir():
        return str(fallback)
    return str(candidate)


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
            vad_profile=_vad_tuple(item.get("vadProfile"), (0.45, 0.40, 0.45)),
            emotion=item.get("emotion", ""),
            emotion_zh=item.get("emotionZh", ""),
            folder=item.get("folder", ""),
            file=item.get("file", item.get("filename", "")),
            representativeness=float(item.get("representativeness", 0.0)),
            label_source=item.get("labelSource", ""),
            classification_score=float(item.get("classificationScore", 0.0)),
            classification_margin=float(item.get("classificationMargin", 0.0)),
            spectral_centroid_hz=float(item.get("spectralCentroidHz", 0.0)),
            lowness=float(item.get("lowness", 0.0)),
            beat_band=item.get("beatBand", ""),
        )
        for item in raw["items"]
    }
    return Catalog(
        catalog_version=raw.get("catalogVersion", "unknown"),
        items=items,
        emotion_vad={
            k: _vad_tuple(v, (0.0, 0.3, 0.0)) for k, v in raw.get("emotionVad", {}).items()
        },
        audio_root=_resolve_audio_root(raw.get("audioRoot")),
    )


# --------------------------------------------------------------- 情绪标签 ----
@dataclass
class EmotionResult:
    """一次情绪判定的完整结果，直接进日志与前端。"""

    label: str
    label_zh: str
    display: str
    summary: str
    arousal: float
    comfort: float
    stress: float
    intensity: float
    confidence: float
    rule: str
    drivers: list[dict]
    vad: Vad
    goal_vad: Vad
    vector: StateVector
    contributions: dict[str, dict[str, float]] = field(default_factory=dict)
    axes: dict[str, float] = field(default_factory=dict)
    # 该标签是否需要播放音声（平静为 False）。
    play_sound: bool = True
    # 原始心率及其越过业务阈值后的归一化程度（0..1），用于推荐强度匹配。
    heart_rate_bpm: float | None = None
    severity: float = 0.0

    def to_dict(self) -> dict:
        return {
            "label": self.label,
            "labelZh": self.label_zh,
            "display": self.display,
            "summary": self.summary,
            "playSound": self.play_sound,
            "heartRateBpm": self.heart_rate_bpm,
            "severity": self.severity,
            "arousal": self.arousal,
            "comfort": self.comfort,
            "stress": self.stress,
            "intensity": self.intensity,
            "confidence": self.confidence,
            "rule": self.rule,
            "drivers": self.drivers,
            "vad": self.vad.to_list(),
            "goalVad": self.goal_vad.to_list(),
            "axes": self.axes,
            "contributions": self.contributions,
            "vector": self.vector.to_dict(),
        }


def _driver_text(name: str, value: float) -> str:
    direction = "高于" if value > 0 else "低于"
    return f"{metric_zh(name)}{direction}自身基线 {abs(value):.2f} 个稳健标准差"


def _build_drivers(
    vector: StateVector, settings: Settings
) -> list[dict]:
    """三分类只解释心率，其他采集字段绝不进入判定依据。"""
    drivers: list[dict] = []
    for name, value in vector.zscores.items():
        if name != "heartRateBpm":
            continue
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
    heart_rate_bpm: float | None = None,
) -> EmotionResult:
    """仅依据心率划分躁动、平静、低缓三类。

    实时链路使用原始 ``heart_rate_bpm``：低于 60 为低缓、高于 100 为躁动，
    中间为平静。60/100 是两份真实数据合并后第 5/95 百分位
    （59.25/98.53 BPM）的取整业务阈值。项目不接收其他生理指标。
    ``previous_label`` 提供 BPM 回差，避免阈值边缘抖动。
    """
    rules = rules or load_rules()
    hr_z = vector.zscores.get("heartRateBpm", 0.0)
    low = settings.heart_rate_low_bpm
    high = settings.heart_rate_high_bpm
    margin = settings.heart_rate_hysteresis_bpm

    if "hrvRmssd" in settings.required_metrics:
        # 交接算法：心率升高、HRV 降低均为不利方向；相对个人基线联合判定。
        deviation = sum(dict(settings.metric_weights).get(k, 0) * z for k, z in vector.zscores.items())
        threshold = 0.3 if previous_label == "agitated" else 0.8
        key = "agitated" if deviation > threshold else "calm"
        rule = f"心率与 HRV 相对个人基线联合评估：加权偏离 {deviation:+.2f}σ"
        severity = clamp(max(0, deviation) / 2.5, 0, 1)
    elif heart_rate_bpm is not None:
        bpm = float(heart_rate_bpm)
        if bpm < low:
            key = "low"
        elif bpm > high:
            key = "agitated"
        else:
            key = "calm"

        if previous_label == "agitated" and bpm > high - margin:
            key = "agitated"
        elif previous_label == "low" and bpm < low + margin:
            key = "low"
        elif previous_label == "calm" and low - margin <= bpm <= high + margin:
            key = "calm"
        rule = (
            f"仅依据心率：当前 {bpm:.1f} 次/分；低于 {low:.0f} 为低缓，"
            f"高于 {high:.0f} 为躁动，其余为平静"
        )
        if key == "agitated":
            severity = clamp(
                (bpm - high) / max(settings.heart_rate_high_severity_span_bpm, 1.0),
                0.0,
                1.0,
            )
        elif key == "low":
            severity = clamp(
                (low - bpm) / max(settings.heart_rate_low_severity_span_bpm, 1.0),
                0.0,
                1.0,
            )
        else:
            severity = 0.0
    else:
        threshold = settings.heart_rate_z_threshold
        if hr_z > threshold:
            key = "agitated"
        elif hr_z < -threshold:
            key = "low"
        else:
            key = "calm"
        rule = f"仅依据心率相对个人基线的偏离判定（当前 {hr_z:+.2f}σ，阈值 ±{threshold:.2f}σ）"
        severity = clamp(
            (abs(hr_z) - threshold) / max(settings.z_clip - threshold, 1.0),
            0.0,
            1.0,
        ) if key != "calm" else 0.0

    spec = rules.labels.get(key)
    if spec is None:  # pragma: no cover - 规则表自检会先报错
        raise KeyError(f"规则表缺少情绪标签：{key}")

    goal = Vad(*spec.goal_vad)
    return EmotionResult(
        label=spec.key,
        label_zh=spec.zh,
        display=spec.display,
        summary=spec.summary,
        arousal=vector.arousal,
        comfort=vector.comfort,
        stress=vector.stress,
        intensity=vector.intensity,
        confidence=vector.confidence,
        rule=rule,
        drivers=_build_drivers(vector, settings),
        vad=vector.vad,
        goal_vad=goal,
        vector=vector,
        contributions=vector.contributions,
        axes={"arousal": vector.arousal, "comfort": vector.comfort},
        play_sound=spec.play_sound,
        heart_rate_bpm=round(float(heart_rate_bpm), 2) if heart_rate_bpm is not None else None,
        severity=round(severity, 3),
    )


def analyse(
    zscores: dict[str, float],
    settings: Settings,
    *,
    stability: float = 1.0,
    quality: float = 1.0,
    rules: RuleSet | None = None,
    previous_label: str | None = None,
    heart_rate_bpm: float | None = None,
) -> EmotionResult:
    """便捷入口：从 z 分数一步得到情绪结果（测试与回放用）。

    没有任何可用指标时不再返回元组（v0.2.0 那里有个复制粘贴遗留的签名错误），
    而是返回一个"数据不足"的结果：置信度为 0，标签退到保守类。
    """
    if not zscores:
        rules = rules or load_rules()
        # 兜底到「平静」而不是某个负面标签：没有指标时**不能**判成任何
        # 具体情绪。平静的 play_sound 为 False，可保证"无数据不播音声"。
        spec = rules.labels.get("calm") or next(iter(rules.labels.values()))
        empty = build_vector({}, settings)
        return EmotionResult(
            label=spec.key,
            label_zh=spec.zh,
            display=spec.display,
            summary=spec.summary,
            arousal=0.0,
            comfort=0.0,
            stress=0.0,
            intensity=0.0,
            confidence=0.0,
            rule="没有可用的生理指标，无法判断",
            drivers=[],
            vad=empty.vad,
            goal_vad=Vad(*spec.goal_vad),
            vector=empty,
            play_sound=False,
        )
    vector = build_vector(zscores, settings, stability=stability, quality=quality)
    return classify(
        vector,
        settings,
        rules=rules,
        previous_label=previous_label,
        heart_rate_bpm=heart_rate_bpm,
    )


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
    vad_match: float = 0.0
    # --- 六情分类（v1.0.0 起）---
    emotion: str = ""
    emotion_zh: str = ""
    folder: str = ""
    file: str = ""
    affinity: float = 0.0
    duration_seconds: float = 0.0
    classification_score: float = 0.0
    classification_margin: float = 0.0
    spectral_centroid_hz: float = 0.0
    severity_match: float = 0.0
    state_severity: float = 0.0
    heart_rate_bpm: float | None = None
    beat_band: str = ""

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
            "emotion": self.emotion,
            "emotionZh": self.emotion_zh,
            "affinity": self.affinity,
            "durationSeconds": self.duration_seconds,
            "classificationScore": self.classification_score,
            "classificationMargin": self.classification_margin,
            "spectralCentroidHz": self.spectral_centroid_hz,
            "severityMatch": self.severity_match,
            "stateSeverity": self.state_severity,
            "heartRateBpm": self.heart_rate_bpm,
            "beatBand": self.beat_band,
            "score": self.score,
            "vadMatch": self.vad_match,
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
    goal_vad: Vad | None = None
    # 被适配度门槛挡掉的音频情绪及数量，便于解释"为什么某些音色不会出现"
    excluded: dict = field(default_factory=dict)
    target_beat_band: str | None = None

    @property
    def top(self) -> Recommendation | None:
        return self.items[0] if self.items else None

    def to_dict(self) -> dict:
        return {
            "emotionLabel": self.emotion_label,
            "rulesVersion": self.rules_version,
            "catalogVersion": self.catalog_version,
            "fallback": self.fallback,
            "note": self.note,
            "goalVad": self.goal_vad.to_dict() if self.goal_vad else None,
            "excluded": self.excluded,
            "targetBeatBand": self.target_beat_band,
            "items": [item.to_dict() for item in self.items],
        }


def recommend(
    emotion: EmotionResult,
    settings: Settings,
    rules: RuleSet | None = None,
    catalog: Catalog | None = None,
    limit: int = 3,
    recently_played: frozenset[str] = frozenset(),
    preferred_audio_id: str | None = None,
    target_beat_band: str | None = None,
    requested_playback: bool = False,
) -> RecommendationResult:
    """用户状态 + 音频六情 → 排序后的候选。

        score = w_vad · VAD 目标匹配度      # 这段音频的走向是否朝目标
              + w_aff · 状态×音频情绪适配   # 这一类音色适不适合当前状态
              + w_rep · 代表性              # 这段音频有多典型（分类把握）
              + w_sev · 心率偏离强度匹配     # 异常越明显，调节音色越有针对性
              − 重复惩罚                    # 本次会话刚放过
              − 多样性惩罚                  # 同一情绪已被选走几条

    当前音频库来自 songbo-music-heart 的 247 个真实文件，按调节方向分为
    high（心率过快时镇静）与 down（心率过慢时温和唤醒）。

    为什么还要多样性惩罚：同一情绪下的音频 VAD 相同，如果只按分数排序，
    Top-3 会是三条几乎一样的长音。惩罚让 Top-3 尽量覆盖不同音色，
    把选择权交回用户。
    """
    rules = rules or load_rules()
    catalog = catalog or load_catalog()

    # 平静不播放音声：直接返回空候选，而不是给一份"没什么用"的列表。
    # 用 emotion.play_sound 判断（来自规则表的 playSound 字段），
    # 不在代码里写死 label == "calm"，这样加新标签时不用改这里。
    if not emotion.play_sound and not requested_playback:
        return RecommendationResult(
            emotion_label=emotion.label,
            rules_version=rules.rules_version,
            catalog_version=catalog.catalog_version,
            items=[],
            fallback=False,
            note="当前情绪为「平静」，按设定不播放音声",
            goal_vad=emotion.goal_vad,
        )

    affinity = rules.affinity.get(emotion.label)
    fallback = False
    note = "按「类别适配 + 心率偏离强度 + VAD 目标 + 音频代表性」加权排序"
    if not affinity:
        fallback = True
        # 未知可播放状态保守落到 down；平静矩阵全 0，不能用于兜底。
        affinity = rules.affinity.get("low") or {}
        if max(affinity.values(), default=0.0) <= 0.0:
            affinity = {e: 0.5 for e in (catalog.emotion_vad or {"down": (0, 0, 0)})}
        note = "规则表未覆盖该情绪，兜底为最适合安定的音频分类，保守推荐"

    w_vad = clamp(settings.emotion_recommend_vad_weight, 0.0, 1.0)
    w_aff = clamp(settings.emotion_recommend_affinity_weight, 0.0, 1.0)
    w_rep = clamp(settings.emotion_recommend_representativeness_weight, 0.0, 1.0)
    w_sev = clamp(settings.emotion_recommend_severity_weight, 0.0, 1.0)
    total_w = (w_vad + w_aff + w_rep + w_sev) or 1.0
    w_vad, w_aff, w_rep, w_sev = (
        w_vad / total_w,
        w_aff / total_w,
        w_rep / total_w,
        w_sev / total_w,
    )

    floor = settings.emotion_recommend_affinity_floor
    max_aff = max(affinity.values()) if affinity else 1.0

    catalog_emotion = {k: v for k, v in (catalog.emotion_vad or {}).items()}

    # ---------------------------------------------------------- 构候选池 ----
    pool: list[dict] = []
    excluded = Counter()
    for audio in catalog.items.values():
        if target_beat_band and audio.beat_band != target_beat_band:
            excluded[audio.beat_band or "未标注拍频"] += 1
            continue
        aff = 1.0 if target_beat_band else affinity.get(audio.emotion)
        if aff is None or aff < floor:
            excluded[audio.emotion_zh or audio.emotion or "未分类"] += 1
            continue
        audio_vad = Vad(*audio.vad_profile) if audio.vad_profile else Vad(
            *catalog_emotion.get(audio.emotion, (0.0, 0.3, 0.0))
        )
        match = vad_alignment(emotion.vad, emotion.goal_vad, audio_vad, settings)
        # 音频调节强度来自真实文件的声学特征：躁动偏向更低沉、更低唤醒；
        # 低缓偏向更明亮、更高唤醒。目标强度随 BPM 越界程度连续变化。
        if emotion.label == "agitated":
            audio_strength = 0.60 * audio.lowness + 0.40 * (1.0 - audio_vad.arousal)
        else:
            audio_strength = 0.60 * (1.0 - audio.lowness) + 0.40 * audio_vad.arousal
        target_strength = 0.30 + 0.70 * emotion.severity
        severity_match = clamp(1.0 - abs(audio_strength - target_strength), 0.0, 1.0)
        pool.append(
            {
                "item": audio,
                "affinity": aff,
                "match": match,
                "severity_match": severity_match,
                "audio_strength": audio_strength,
                "base": (
                    w_vad * match
                    + w_aff * aff
                    + w_rep * audio.representativeness
                    + w_sev * severity_match
                ),
            }
        )

    # ---------------------------------------------------------- 贪心选 Top-N ----
    picked: list[Recommendation] = []
    used_emotion: Counter = Counter()
    taken: set[str] = set()
    max_same = max(0, settings.emotion_max_same_per_list)
    relaxed = False

    while pool and len(picked) < max(1, limit):
        # 先按"同情绪不超过 max_same 条"挑；剩余候选填不满时放开限制。
        if not relaxed and max_same:
            still_room = any(
                used_emotion[r["item"].emotion] < max_same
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
            if not relaxed and max_same and used_emotion[audio.emotion] >= max_same:
                continue
            score = row["base"]
            if preferred_audio_id and audio.id == preferred_audio_id:
                score += settings.emotion_recommend_stickiness_bonus
            if audio.id in recently_played:
                score -= 0.15
            score -= settings.emotion_diversity_penalty * used_emotion[audio.emotion]
            if best_score is None or score > best_score:
                best_score, best = score, row

        if best is None:
            break

        audio = best["item"]
        taken.add(audio.id)
        used_emotion[audio.emotion] += 1

        reasons = [
            f"{audio.emotion_zh or audio.emotion}类音色，"
            f"对「{emotion.display}」的适配度 {best['affinity']:.2f}"
        ]
        reasons.append(
            f"VAD 目标匹配度 {best['match']:.2f}"
            f"（当前 V{emotion.vad.valence:+.2f}/A{emotion.vad.arousal:.2f}"
            f"/D{emotion.vad.dominance:+.2f}，"
            f"目标 V{emotion.goal_vad.valence:+.2f}/A{emotion.goal_vad.arousal:.2f}"
            f"/D{emotion.goal_vad.dominance:+.2f}）"
        )
        if emotion.heart_rate_bpm is not None:
            reasons.append(
                f"当前心率 {emotion.heart_rate_bpm:.1f} 次/分，偏离强度 "
                f"{emotion.severity:.0%}；音色调节强度匹配度 "
                f"{best['severity_match']:.2f}"
            )
        if audio.representativeness > 0:
            reasons.append(
                f"真实音频库分类匹配分 {audio.classification_score:.2f}"
                f"（距边界 {audio.classification_margin:.2f}）"
            )
        if audio.id in recently_played:
            reasons.append("本次会话刚播放过，降权避免重复")
        if used_emotion[audio.emotion] > 1:
            reasons.append("同类音色已推荐过，降权保证风格多样")
        if preferred_audio_id and audio.id == preferred_audio_id:
            reasons.append("与上一帧推荐一致，轻微加权以避免频繁切换")

        # 一致性调制：判定不确定时，把"偏离最优适配"的选项再压一点
        if emotion.confidence < settings.emotion_low_confidence and best["affinity"] < max_aff:
            best_score -= 0.08
            reasons.append(f"判定置信度 {emotion.confidence:.2f} 偏低，优先稳妥选项")

        default_duration = float(
            rules.playback.get("defaultDurationSeconds", settings.intervention_seconds)
        )
        duration = min(default_duration, float(rules.playback.get("maxDurationSeconds", 300)))
        fade_out_cap = float(rules.playback.get("fadeOutMustCompleteWithinSeconds", 1.0))
        volume_map = rules.playback.get("volumeByEmotion", {}) or {}
        fade_map = rules.playback.get("fadeInByEmotion", {}) or {}

        volume = clamp(
            float(volume_map.get(audio.emotion, audio.recommended_volume)), 0.1, 0.8
        )
        fade_in = max(0.0, float(fade_map.get(audio.emotion, audio.fade_in_seconds)))
        fade_out = min(audio.fade_out_seconds, fade_out_cap)

        # 单曲较短时不再循环同一首，而由前端在结束后随机续播同类型音频。
        loop = bool(rules.playback.get("loopShortAudio", True)) and (
            0 < audio.duration_seconds < duration
        )
        auto_continue = bool(rules.playback.get("autoContinueSameType", False))
        if auto_continue and 0 < audio.duration_seconds < duration:
            reasons.append(
                f"音频时长 {audio.duration_seconds:.0f}s，结束后随机续播同类型音频"
            )

        picked.append(
            Recommendation(
                audio_id=audio.id,
                title=audio.title,
                version=audio.version,
                filename=audio.filename,
                score=round(best_score, 3),
                vad_match=round(best["match"], 3),
                rationale=reasons,
                playback={
                    "durationSeconds": duration,
                    "volume": round(volume, 2),
                    "fadeInSeconds": round(fade_in, 1),
                    "fadeOutSeconds": round(fade_out, 1),
                    "loop": loop,
                    "autoContinueSameType": auto_continue,
                    "sourceDurationSeconds": round(audio.duration_seconds, 1),
                    "baseFrequencyHz": audio.base_frequency_hz,
                    "timbreTag": audio.timbre_tag,
                },
                caution=audio.caution,
                placeholder=audio.placeholder,
                emotion=audio.emotion,
                emotion_zh=audio.emotion_zh,
                folder=audio.folder,
                file=audio.file,
                affinity=round(best["affinity"], 3),
                duration_seconds=round(audio.duration_seconds, 1),
                classification_score=audio.classification_score,
                classification_margin=audio.classification_margin,
                spectral_centroid_hz=audio.spectral_centroid_hz,
                severity_match=round(best["severity_match"], 3),
                state_severity=emotion.severity,
                heart_rate_bpm=emotion.heart_rate_bpm,
                beat_band=audio.beat_band,
            )
        )

    picked.sort(key=lambda r: -r.score)
    for index, item in enumerate(picked, start=1):
        item.rank = index

    return RecommendationResult(
        emotion_label=emotion.label,
        rules_version=rules.rules_version,
        catalog_version=catalog.catalog_version,
        items=picked,
        fallback=fallback,
        note=note,
        goal_vad=emotion.goal_vad,
        excluded=dict(excluded),
        target_beat_band=target_beat_band,
    )


# ------------------------------------------------------------------- 合规 ----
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


def validate_rules(rules: RuleSet | None = None, catalog: Catalog | None = None) -> list[str]:
    """规则表 + 音频库的自检，返回问题列表（空表示没问题）。

    在服务启动时调用，避免"运行到一半才发现适配矩阵漏了一类"。
    v1.0.0 起校验重点从"每条音频是否被规则引用"改为
    "每个状态的适配矩阵是否完整、每段音频是否有情绪归属"。
    """
    rules = rules or load_rules()
    catalog = catalog or load_catalog()
    problems: list[str] = []

    for key in EMOTION_LABEL_ORDER:
        if key not in rules.labels:
            problems.append(f"规则表缺少情绪标签：{key}")
    for key in rules.labels:
        if key not in EMOTION_LABEL_ORDER:
            problems.append(f"未知情绪标签：{key}")

    # --- 适配矩阵完整性 ---
    if not rules.affinity:
        problems.append("规则表缺少 affinity 适配矩阵，推荐无法工作")
    known_emotions = set(catalog.emotion_vad) or {i.emotion for i in catalog.items.values()}
    for label in rules.labels:
        row = rules.affinity.get(label)
        if row is None:
            problems.append(f"适配矩阵缺少状态：{label}")
            continue
        missing = known_emotions - set(row)
        if missing:
            problems.append(f"状态 {label} 的适配矩阵缺少音频情绪：{'、'.join(sorted(missing))}")
        # 「平静」按设定不播放，适配矩阵全 0 是**预期行为**，不能当成错误。
        spec = rules.labels.get(label)
        if spec is not None and spec.play_sound and row and max(row.values()) < 1e-9:
            problems.append(f"状态 {label} 没有任何可用音频情绪，但被标记为需要播放")
    for label, row in rules.affinity.items():
        if label not in rules.labels:
            problems.append(f"适配矩阵引用了未定义的状态：{label}")
        unknown = set(row) - known_emotions
        if unknown:
            problems.append(f"状态 {label} 引用了未定义的音频情绪：{'、'.join(sorted(unknown))}")

    # --- 音频库完整性 ---
    if not catalog.items:
        problems.append("音频库为空")
    emotion_count: Counter = Counter()
    for item in catalog.items.values():
        if not item.emotion:
            problems.append(f"音频 {item.id} 缺少六情归属")
            continue
        emotion_count[item.emotion] += 1
        if known_emotions and item.emotion not in known_emotions:
            problems.append(f"音频 {item.id} 的情绪 {item.emotion} 不在音频库情绪表里")
        if not item.vad_profile:
            problems.append(f"音频 {item.id} 缺少 vadProfile，VAD 匹配会失效")
        if item.fade_out_seconds > float(
            rules.playback.get("fadeOutMustCompleteWithinSeconds", 1.0)
        ):
            problems.append(
                f"音频 {item.id} 的淡出 {item.fade_out_seconds}s 超过停止时限，"
                "无法保证按停止 1 秒内无声"
            )

    for emotion in known_emotions:
        if emotion_count.get(emotion, 0) == 0:
            problems.append(f"音频库里没有「{emotion}」类的素材")

    # --- VAD 完整性 ---
    for label in rules.labels.values():
        if not label.goal_vad:
            problems.append(f"情绪 {label.key} 缺少 goalVad，VAD 匹配会失效")

    # --- 播放策略完整性（v2.0.0）---
    # 「平静不播放」是产品设定，规则表写错就会变成"平静时也弹窗"，
    # 所以把两条约束显式校验出来。
    calm = rules.labels.get("calm")
    if calm is None:
        problems.append("规则表缺少「平静」标签：无法表达\"无需音声\"")
    elif calm.play_sound:
        problems.append("「平静」被标记为播放音声，与产品设定冲突（playSound 应为 false）")

    playable = [lb for lb in rules.labels.values() if lb.play_sound]
    if not playable:
        problems.append("规则表里没有任何可播放的情绪标签")

    # 每个可播放情绪对应的音频情绪必须够撑起 Top-N，否则推荐会空。
    for label in playable:
        row = rules.affinity.get(label.key) or {}
        target = max(row.items(), key=lambda kv: kv[1], default=(None, 0.0))
        if target[0] and emotion_count.get(target[0], 0) < 3:
            problems.append(
                f"情绪 {label.key} 对应的音频分类 {target[0]} 只有 "
                f"{emotion_count.get(target[0], 0)} 条，不足 3 条候选"
            )

    # --- 合规：标签文案与音频标题不得出现禁用词 ---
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
