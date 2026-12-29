"""五音颂钵 · 计分与路由引擎（纯函数，可单测）。

依据《五音颂钵体验报告分模块专业指标及内容清单》与《问卷说明》：

    Score(E) = BaseScore(E) 1.0~5.0 × 生理权重 w(E) + 当令六气 0.8 + 时段流注 0.3
    平局按 Q1 场景优先级兜底（助眠→火/水，专注→土/金）
    主导五行 × Q7 能量状态 → 主推五音 + 备选五音
    Q8 音色用于检索过滤

生理权重 w(E) ∈ [0.75, 1.35] 由 core/phy.py `physio_weighting()` 给出：
心率、HRV（RMSSD）、呼吸率、静息度相对个人基线的偏离 → 五行载荷 → 权重乘数。
没有可用生理数据（或只有模拟帧）时 w(E) ≡ 1，退化为纯问卷计分。

所有输入为问卷 8 题的选项字母（A/B/C/...），不依赖前端传分。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

from . import response_matrix as RM

ELEMENTS = ("wood", "fire", "earth", "metal", "water")
ELEMENT_ZH = {"wood": "木", "fire": "火", "earth": "土", "metal": "金", "water": "水"}

# 五音（宫商角徵羽）→ 曲目 / 文件 / 归属五行
TONES = {
    "jue": {"ij": "角", "track": "舒展", "file": "02_jue.mp3", "element": "wood"},
    "zhi": {"ij": "徵", "track": "和光", "file": "05_zhi.mp3", "element": "fire"},
    "gong": {"ij": "宫", "track": "归心", "file": "01_gong.mp3", "element": "earth"},
    "shang": {"ij": "商", "track": "澄怀", "file": "04_shang.mp3", "element": "metal"},
    "yu": {"ij": "羽", "track": "静夜", "file": "03_yu.mp3", "element": "water"},
}
TONE_BY_ELEMENT = {"wood": "jue", "fire": "zhi", "earth": "gong", "metal": "shang", "water": "yu"}
TONE_ZH = {"jue": "角音", "zhi": "徵音", "gong": "宫音", "shang": "商音", "yu": "羽音"}

# Q1 使用场景
SCENES = {
    "A": ("explore", "探索"),
    "B": ("meditate", "冥想"),
    "C": ("focus", "专注"),
    "D": ("relax", "减压"),
    "E": ("recharge", "修复"),
    "F": ("sleep", "助眠"),
}

# Q2~Q6 五行得分：A~E → 1~5 分
Q_ELEMENTS = {"Q2": "wood", "Q3": "fire", "Q4": "earth", "Q5": "metal", "Q6": "water"}
OPTION_SCORE = {"A": 1.0, "B": 2.0, "C": 3.0, "D": 4.0, "E": 5.0}

# Q7 能量状态
ENERGIES = {
    "A": ("excess", "正盛·偏外放"),
    "B": ("balanced", "平缓·刚刚好"),
    "C": ("low", "微蓄·偏内收"),
}

# Q8 音色
TIMBRES = {
    "A": ("deep_low", "低沉浑厚"),
    "B": ("bright_harm", "清脆空灵"),
    "C": ("nature_mix", "自然融音"),
}

# 主导五行 × 能量状态 → (主推五音, 备选五音)
ROUTE = {
    "wood": {"balanced": ("jue", "jue"), "excess": ("jue", "shang"), "low": ("yu", "jue")},
    "fire": {"balanced": ("zhi", "zhi"), "excess": ("yu", "gong"), "low": ("jue", "zhi")},
    "earth": {"balanced": ("gong", "gong"), "excess": ("jue", "gong"), "low": ("zhi", "gong")},
    "metal": {"balanced": ("shang", "shang"), "excess": ("shang", "zhi"), "low": ("gong", "shang")},
    "water": {"balanced": ("yu", "yu"), "excess": ("gong", "yu"), "low": ("shang", "yu")},
}

# 路由规则名（供报告区 5「调和方向」）
ROUTE_RULE = {
    ("wood", "balanced"): "本音共振", ("wood", "excess"): "疏导制亢", ("wood", "low"): "水生木·补母",
    ("fire", "balanced"): "本音共振", ("fire", "excess"): "水克火·收拢", ("fire", "low"): "木生火·补母",
    ("earth", "balanced"): "本音共振", ("earth", "excess"): "木克土·疏导", ("earth", "low"): "火生土·补母",
    ("metal", "balanced"): "本音共振", ("metal", "excess"): "宣散疏导", ("metal", "low"): "土生金·补母",
    ("water", "balanced"): "本音共振", ("water", "excess"): "土克水·定锚", ("water", "low"): "金生水·补母",
}

# 紧绷度对播放参数的修正（分档见 core/tension.py）
TENSION_PROFILE = {
    "relaxed": {"gainDb": 0.0, "leadInSeconds": 0},
    "tense": {"gainDb": -3.0, "leadInSeconds": 30},
    "very_tense": {"gainDb": -6.0, "leadInSeconds": 45},
}

# 生理权重区间（与 core/phy.py 的 PHYSIO_WEIGHT_LAMBDA / 载荷矩阵配套；phy 从这里取值）
PHYSIO_WEIGHT_MIN = 0.75
PHYSIO_WEIGHT_MAX = 1.35

# 生理信号的中文名与偏离描述（to_dict 生成 physioSummary 用）
_SIGNAL_TEXT = {
    "hr": ("心率高于基线", "心率低于基线"),
    "hrv": ("HRV 低于基线", "HRV 高于基线"),
    "br": ("呼吸率高于基线", "呼吸率低于基线"),
    "still": ("静息度低于目标", "静息度高于目标"),
}


def tension_band(score: float | None) -> str:
    if score is None:
        return "unknown"
    if score < 50:
        return "relaxed"
    if score < 75:
        return "tense"
    return "very_tense"


def tension_route(dominant: str, energy: str, score: float | None) -> dict:
    """问卷路由 + 紧绷度修正 → 实际用于选曲的音与播放参数。

    规则只有三条，都是可逆的：
        1. 紧 < 50：不动，按问卷路由（本音共振/相克/相生）；
        2. 50–75：音不换，起手音量 −3 dB、进场多留 30 秒；
        3. ≥ 75：若原路由是「本音共振」，改走同五行的「相克制亢」分支——
           本音共振是"顺着加强主导情志"，高紧绷时再加强只会更绷；
           若原本已是相克/相生分支，只降音量（−6 dB）、拉长进场。
    """
    base_primary, base_backup = ROUTE[dominant][energy]
    base_rule = ROUTE_RULE[(dominant, energy)]
    band = tension_band(score)
    profile = dict(TENSION_PROFILE.get(band, TENSION_PROFILE["relaxed"]))
    out = {
        "band": band,
        "score": score,
        "primaryTone": base_primary,
        "backupTone": base_backup,
        "rule": base_rule,
        "changed": False,
        "profile": profile,
        "base": {"primaryTone": base_primary, "backupTone": base_backup, "rule": base_rule},
        "reason": "",
    }
    if band == "unknown":
        out["reason"] = "无紧绷度，按问卷路由"
        return out
    if band == "relaxed":
        out["reason"] = "紧绷度 <50，按问卷路由"
        return out
    if band == "tense":
        out["reason"] = "偏紧：音不换，起手音量 −3 dB、进场多留 30 秒"
        return out

    out["reason"] = "紧张：起手音量 −6 dB、进场多留 45 秒"
    if base_rule == "本音共振":
        alt_primary, alt_backup = ROUTE[dominant]["excess"]
        out.update({
            "primaryTone": alt_primary,
            "backupTone": alt_backup,
            "rule": ROUTE_RULE[(dominant, "excess")],
            "changed": alt_primary != base_primary,
        })
        if alt_primary != base_primary:
            out["reason"] = (
                f"紧张：本音共振会顺着加强{ELEMENT_ZH[dominant]}的偏胜，"
                f"改走「{ROUTE_RULE[(dominant, 'excess')]}」；起手音量 −6 dB、进场多留 45 秒"
            )
    return out

# 六气（按公历月日区间，含首尾）
SIX_QI = [
    {"cycle": "初之气", "name": "厥阴风木", "element": "wood", "start": (1, 20), "end": (3, 20),
     "range": "1/20–3/20", "prefix": "春生初启，风木当令"},
    {"cycle": "二之气", "name": "少阴君火", "element": "fire", "start": (3, 21), "end": (5, 20),
     "range": "3/21–5/20", "prefix": "仲春渐暖，君火当令"},
    {"cycle": "三之气", "name": "少阳相火", "element": "fire", "start": (5, 21), "end": (7, 22),
     "range": "5/21–7/22", "prefix": "盛夏阳升，相火当令"},
    {"cycle": "四之气", "name": "太阴湿土", "element": "earth", "start": (7, 23), "end": (9, 22),
     "range": "7/23–9/22", "prefix": "长夏润养，湿土当令"},
    {"cycle": "五之气", "name": "阳明燥金", "element": "metal", "start": (9, 23), "end": (11, 21),
     "range": "9/23–11/21", "prefix": "秋收澄明，燥金当令"},
    {"cycle": "终之气", "name": "太阳寒水", "element": "water", "start": (11, 22), "end": (1, 19),
     "range": "11/22–1/19", "prefix": "冬藏时节，寒水当令"},
]

# 时段流注（本地小时，左闭右开；21:00–04:59 为夜间）
TIME_SLOTS = [
    {"name": "晨间生发", "element": "wood", "start": 5, "end": 9, "hours": "05:00–08:59"},
    {"name": "日中阳盛", "element": "fire", "start": 9, "end": 13, "hours": "09:00–12:59"},
    {"name": "午后运化", "element": "earth", "start": 13, "end": 17, "hours": "13:00–16:59"},
    {"name": "傍晚肃降", "element": "metal", "start": 17, "end": 21, "hours": "17:00–20:59"},
    {"name": "夜间藏精", "element": "water", "start": 21, "end": 5, "hours": "21:00–04:59"},
]

# Q1 场景的平局兜底（对齐《规则工作台》建库 JSON 的 tie_breaker_fallback）：
# 助眠→火/水，专注→土/金，其余场景顺取五行首项（木火土金水）
TIE_FIRST = {
    "sleep": ["fire", "water"],
    "focus": ["earth", "metal"],
}
SCENE_PRIORITY = {
    scene: TIE_FIRST.get(scene, []) + [e for e in ELEMENTS if e not in TIE_FIRST.get(scene, [])]
    for scene in ("explore", "meditate", "focus", "relax", "recharge", "sleep")
}

# 路由原则（工作台结果卡原话，供报告区 5 与前端展示）
ROUTE_PRINCIPLE = {
    ("wood", "balanced"): "本色共振（平和用本音）",
    ("wood", "excess"): "疏导泄亢（备选商音）",
    ("wood", "low"): "虚则补其母（水生木）",
    ("fire", "balanced"): "本色共振（平和用本音）",
    ("fire", "excess"): "实则制其亢（水克火）",
    ("fire", "low"): "虚则补其母（木生火）",
    ("earth", "balanced"): "本色共振（平和用本音）",
    ("earth", "excess"): "实则制其亢（木克土）",
    ("earth", "low"): "虚则补其母（火生土）",
    ("metal", "balanced"): "本色共振（平和用本音）",
    ("metal", "excess"): "宣散净心（备选徵音）",
    ("metal", "low"): "虚则补其母（土生金）",
    ("water", "balanced"): "本色共振（平和用本音）",
    ("water", "excess"): "实则制其亢（土克水）",
    ("water", "low"): "虚则补其母（金生水）",
}

# 表 7 解读话术（主导五行 × 能量状态）
READING = {
    "wood": {
        "balanced": "您此刻状态舒展、充满生机。以生发开阔的《舒展》同频共振，伴您顺着明朗的步调轻快前行。",
        "excess": "您此刻行动力饱满、节奏偏快，让如春风拂林般的《舒展》轻轻理顺气机，化开盈余的紧绷。",
        "low": "舒展奔波一阵后，最适合一场深沉的休息。让如静水涵养般的《静夜》托住疲惫，在安静中慢慢充好电。",
    },
    "fire": {
        "balanced": "您此刻明亮温暖、富有灵感。以柔和舒畅的《和光》相伴左右，陪这份愉悦与热忱安稳绵长地流动。",
        "excess": "您此刻灵感活跃、能量正盛，未采用继续提振的明快音色，而是配以沉润的《静夜》，如秋水般帮您把盈余能量安稳收拢。",
        "low": "若觉得灵感与热情暂时慢了下来，听一段轻盈的《舒展》，如微风吹暖新芽，温和唤醒内在光亮。",
    },
    "earth": {
        "balanced": "您此刻踏实沉稳、节奏匀称。以温厚的《归心》与您同频相伴，如大地般稳稳承接这份从容与安然。",
        "excess": "您此刻思绪敏锐、能量活跃，搭配厚重踏实的《归心》，像温和的锚点帮您安定心神、舒缓落地。",
        "low": "忙了一阵更需要一份安稳底气。以温润的《归心》如厚土蓄养般托住您，让清透与轻盈慢慢回来。",
    },
    "metal": {
        "balanced": "您此刻清明有分寸，偏爱留白与整洁感。清越纯净的《澄怀》正契合这份澄澈心境，陪您静享通透时刻。",
        "excess": "您此刻感官细腻、思绪紧致，让清澈绵长的《澄怀》带走多余杂音，像一阵秋风帮心绪缓缓松绑。",
        "low": "此刻适合留一点安静的余地。以清润透亮的《澄怀》缓缓注入呼吸间，帮您在放松里自然蓄回精力。",
    },
    "water": {
        "balanced": "您此刻宁静内敛、享受独处余地。以深邃柔和的《静夜》轻声包裹，守护这段不受打扰的沉浸时光。",
        "excess": "您此刻灵感活跃、能量正盛，未采用继续提振的明快音色，而是配以沉润的《静夜》，如秋水般帮您把盈余能量安稳收拢。",
        "low": "舒展奔波一阵后，最适合一场深沉的休息。让如静水涵养般的《静夜》托住疲惫，在安静中慢慢充好电。",
    },
}

# 建议复听时段（按主推五音的五行对应时段）
BEST_TIME = {
    "wood": "晨间 05:00–09:00",
    "fire": "日中 09:00–13:00",
    "earth": "午后 13:00–17:00",
    "metal": "傍晚 17:00–21:00",
    "water": "夜间 21:00–05:00",
}

HOME_GUIDE = {
    "balanced": "居家每晚一次，单次 20–40 分钟；若近日状态平稳，可隔日一次。",
    "excess": "近期节奏偏快时，睡前 30 分钟一次；若连续 3 日仍觉紧绷，可加一次午后短程。",
    "low": "近期易倦时，午后或睡前一次，单次 20 分钟；连续一周后可按状态减半。",
}

# --------------------------------------------------------------- 紧绷程度 ----
# 算法主体已独立到 app/core/tension.py（五层结构：输入 / 归一 / 证据 / 合成 / 质检）。
# 这里不再定义常量与函数，旧名字通过下面的 __getattr__ 懒加载转发，避免循环导入。
_TENSION_EXPORTS = {
    "tension_of", "tension_level_of", "tension_type_of",
    "TENSION_DIRECTION", "TENSION_ENERGY", "TENSION_WEIGHTS", "TENSION_LEVELS",
    "TENSION_TYPE", "physiology_tension", "fuse_physiology",
}


def __getattr__(name: str):
    if name in _TENSION_EXPORTS:
        from . import tension as _tension
        return getattr(_tension, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def _date_in_range(month: int, day: int, start: tuple[int, int], end: tuple[int, int]) -> bool:
    """判断月日是否落在 [start, end] 内（支持跨年区间，如 11/22–1/19）。"""
    cur = (month, day)
    if start <= end:
        return start <= cur <= end
    return cur >= start or cur <= end


def six_qi_of(when: date | datetime) -> dict:
    m, d = when.month, when.day
    for item in SIX_QI:
        if _date_in_range(m, d, item["start"], item["end"]):
            return {**item, "elementZh": ELEMENT_ZH[item["element"]]}
    # 理论上不会走到（六段已覆盖全年），兜底按终之气
    item = SIX_QI[-1]
    return {**item, "elementZh": ELEMENT_ZH[item["element"]]}


def time_slot_of(hour: int) -> dict:
    h = hour % 24
    for item in TIME_SLOTS:
        if item["start"] < item["end"]:
            if item["start"] <= h < item["end"]:
                return {**item, "elementZh": ELEMENT_ZH[item["element"]]}
        elif h >= item["start"] or h < item["end"]:
            return {**item, "elementZh": ELEMENT_ZH[item["element"]]}
    item = TIME_SLOTS[0]
    return {**item, "elementZh": ELEMENT_ZH[item["element"]]}


def _tie_note(scores: dict[str, float], dominant: str, scene: str) -> str:
    """平局说明（与工作台结果卡同句式）。"""
    top = max(scores.values())
    tied = [e for e in ELEMENTS if abs(scores[e] - top) < 1e-9]
    names = "/".join(ELEMENT_ZH[e] for e in tied)
    return f"（{names}并列{round(top, 1)}分，按 Q1={scene} 兜底优先判为{ELEMENT_ZH[dominant]}行）"


@dataclass
class WuyinResult:
    scores: dict[str, float]
    base_scores: dict[str, float]
    dominant: str
    energy: str
    scene: str
    timbre: str
    primary_tone: str
    backup_tone: str
    six_qi: dict
    time_slot: dict
    ties: bool
    weighted_scores: dict[str, float] | None = None   # 基础分 × 生理权重（六气/时段加分前）
    physio_weights: dict[str, float] | None = None    # 五行权重（未生效时全 1.0）
    physio: dict | None = None                        # phy.physio_weighting() 的完整输出
    dominant_without_physio: str | None = None        # 不吃生理权重时的主导五行（对照留痕）

    def to_dict(self) -> dict:
        primary = TONES[self.primary_tone]
        backup = TONES[self.backup_tone]
        weights = self.physio_weights or {e: 1.0 for e in ELEMENTS}
        weighted = self.weighted_scores or self.base_scores
        applied = bool(self.physio and self.physio.get("applied"))
        plain_dom = self.dominant_without_physio or self.dominant
        return {
            "scores": {k: round(v, 3) for k, v in self.scores.items()},
            "baseScores": {k: round(v, 3) for k, v in self.base_scores.items()},
            "weightedScores": {k: round(v, 3) for k, v in weighted.items()},
            "physioApplied": applied,
            "physioWeights": {k: round(v, 3) for k, v in weights.items()},
            "physioSource": (self.physio or {}).get("source"),
            "physioInfo": self.physio or None,
            "physioSummary": _physio_summary(self.physio),
            "dominantWithoutPhysio": plain_dom,
            "dominantWithoutPhysioZh": ELEMENT_ZH[plain_dom],
            "dominantChangedByPhysio": bool(applied and plain_dom != self.dominant),
            "dominant": self.dominant,
            "dominantZh": ELEMENT_ZH[self.dominant],
            "energy": self.energy,
            "energyZh": dict(ENERGIES.values())[self.energy],
            "scene": self.scene,
            "sceneZh": {v[0]: v[1] for v in SCENES.values()}.get(self.scene, self.scene),
            "timbre": self.timbre,
            "timbreZh": {v[0]: v[1] for v in TIMBRES.values()}.get(self.timbre, self.timbre),
            "primaryTone": self.primary_tone,
            "primary": {
                "tone": self.primary_tone,
                "toneZh": TONE_ZH[self.primary_tone],
                "track": primary["track"],
                "file": primary["file"],
                "element": primary["element"],
                "elementZh": ELEMENT_ZH[primary["element"]],
            },
            "backup": {
                "tone": self.backup_tone,
                "toneZh": TONE_ZH[self.backup_tone],
                "track": backup["track"],
                "file": backup["file"],
                "element": backup["element"],
            },
            "sixQi": {**self.six_qi},
            "timeSlot": {**self.time_slot},
            "routeRule": ROUTE_RULE.get((self.dominant, self.energy), "本音共振"),
            "routePrinciple": ROUTE_PRINCIPLE.get((self.dominant, self.energy), "本色共振（平和用本音）"),
            "tieNote": _tie_note(self.scores, self.dominant, self.scene) if self.ties else "",
            "reason": READING[self.dominant][self.energy],
            "bestTime": BEST_TIME[TONES[self.primary_tone]["element"]],
            "homeGuide": HOME_GUIDE[self.energy],
            "primaryResponse": RM.tone_response(self.primary_tone),
            "ties": self.ties,
        }


def _physio_summary(physio: dict | None) -> str:
    """一句话说明生理权重怎么调（给报告、前端和验收看）。"""
    if not physio:
        return "未采集生理数据，按问卷原始分计分"
    if not physio.get("applied"):
        return physio.get("note") or "生理权重未生效，按问卷原始分计分"
    signals = physio.get("signals") or {}
    parts = []
    for key in ("hr", "hrv", "br", "still"):
        v = signals.get(key) or 0.0
        if abs(v) < 1e-9:
            continue
        pos, neg = _SIGNAL_TEXT[key]
        if key == "still":
            still = (physio.get("deviations") or {}).get("stillPct")
            parts.append(f"{pos if v > 0 else neg}{'' if still is None else f'（{still:.0f}%）'}")
        else:
            parts.append(pos if v > 0 else neg)
    w = physio.get("weights") or {}
    wstr = "、".join(f"{ELEMENT_ZH[e]}×{w.get(e, 1.0):.2f}" for e in ELEMENTS)
    return f"生理权重（{'、'.join(parts) or '轻微偏离'}）：{wstr}"


def _pick_dominant(scores: dict[str, float], scene: str) -> tuple[str, bool]:
    """最高分 → 主导五行（并列按 Q1 场景优先级兜底），返回 (主导五行, 是否并列)。"""
    top_val = max(scores.values())
    tied = [e for e in ELEMENTS if abs(scores[e] - top_val) < 1e-9]
    if len(tied) > 1:
        priority = SCENE_PRIORITY.get(scene, list(ELEMENTS))
        return next(e for e in priority if e in tied), True
    return max(ELEMENTS, key=lambda e: scores[e]), False


def score_answers(answers: dict[str, str], when: datetime | None = None,
                  physio: dict | None = None) -> WuyinResult:
    """问卷 8 题（q1..q8，选项字母）+ 生理权重（可选）→ 五音计分与路由结果。

    physio：core/phy.py `physio_weighting()` 的输出。生效时：
        Final(E) = Base(E) × w_生理(E) + 当令六气 0.8 + 时段流注 0.3
    缺省或未生效时 w_生理(E) ≡ 1，结果与纯问卷计分完全一致。
    """
    when = when or datetime.now()
    ans = {k.lower(): (v or "").strip().upper() for k, v in answers.items()}

    # Q1 场景
    scene_key = ans.get("q1", "D")
    scene, scene_zh = SCENES.get(scene_key, ("relax", "减压"))

    # Q2~Q6 五行基础分
    base: dict[str, float] = {}
    for q, element in Q_ELEMENTS.items():
        base[element] = OPTION_SCORE.get(ans.get(q.lower(), "C"), 3.0)

    # 六气 / 时段
    six_qi = six_qi_of(when)
    time_slot = time_slot_of(when.hour)

    # 生理权重：只接受已生效的 physio，按区间截断防止越界（未生效时权重全 1.0，但仍留痕 note）
    weights = {e: 1.0 for e in ELEMENTS}
    physio_used = physio if isinstance(physio, dict) else None
    if physio_used and physio_used.get("applied"):
        raw = physio_used.get("weights") or {}
        for e in ELEMENTS:
            v = raw.get(e)
            if isinstance(v, (int, float)):
                weights[e] = max(PHYSIO_WEIGHT_MIN, min(PHYSIO_WEIGHT_MAX, float(v)))

    weighted = {e: round(base[e] * weights[e], 4) for e in ELEMENTS}
    scores = dict(weighted)
    scores[six_qi["element"]] += 0.8
    scores[time_slot["element"]] += 0.3

    # 主导五行：取最高；并列按场景优先级兜底
    dominant, ties = _pick_dominant(scores, scene)

    # 对照：不吃生理权重时的主导五行（留痕用）
    plain = dict(base)
    plain[six_qi["element"]] += 0.8
    plain[time_slot["element"]] += 0.3
    plain_dominant, _ = _pick_dominant(plain, scene)

    energy = ENERGIES.get(ans.get("q7", "B"), ("balanced", ""))[0]
    timbre = TIMBRES.get(ans.get("q8", "A"), ("deep_low", ""))[0]

    primary_tone, backup_tone = ROUTE[dominant][energy]

    return WuyinResult(
        scores=scores,
        base_scores=base,
        dominant=dominant,
        energy=energy,
        scene=scene,
        timbre=timbre,
        primary_tone=primary_tone,
        backup_tone=backup_tone,
        six_qi=six_qi,
        time_slot=time_slot,
        ties=ties,
        weighted_scores=weighted,
        physio_weights=weights,
        physio=physio_used,
        dominant_without_physio=plain_dominant,
    )


def quote_of(answers: dict[str, str], when: datetime | None = None,
             physio: dict | None = None) -> dict:
    """给前端的简要推荐预览（结果卡）。"""
    r = score_answers(answers, when, physio=physio)
    d = r.to_dict()
    d["prefix"] = r.six_qi.get("prefix", "")
    d["heroTitle"] = f"{r.six_qi.get('prefix', '顺时聆听')}，为你配以{['角','徵','宫','商','羽'][['jue','zhi','gong','shang','yu'].index(r.primary_tone)]}音"
    return d
