"""紧绷程度（Tension Index，0–100）·独立算法模块。

设计口径：只用「问得到的东西」估一个当前紧绷度，不依赖手环，供小程序在
HRV 拿不到时（工作梳理卡点 1）也能给出状态反馈；拿到真实手环帧后可按
fuse_physiology 与生理证据融合，接口不变。

五层结构：
    L0 输入     Q1–Q8 + 体验前自评 tension（均为 1 次作答）
    L1 归一     五维基础分 1–5；能量态 → 0–1；自评 1–10 → 0–1
    L2 证据     状态证据（Q7）、底色证据（Q2–Q6 偏胜）、主观证据（自评）
    L3 合成     加权求和 → 0–100，四档（放松 / 平和 / 偏紧 / 紧张）
    L4 质检     置信度、紧绷类型、矛盾提示
    L5 应用     报告前后对比；生理融合预留（physiology_tension / fuse_physiology）

术语一律直呼其名（能量态、五志偏胜、自评），不使用代号。
"""

from __future__ import annotations

from datetime import datetime

from .wuyin import ELEMENTS, ELEMENT_ZH, ENERGIES, score_answers

# 五志方向权重：同样"偏胜 1 分"，落在木（怒、气机郁滞）比落在水（恐、气下）
# 更像"绷着"。依据《素问·阴阳应象大论》五志归五脏，排序按气机"郁/收/结/浮/下"的紧张度。
TENSION_DIRECTION = {"wood": 0.30, "metal": 0.26, "earth": 0.22, "fire": 0.14, "water": 0.08}

# 能量态映射：正盛=气机外张（最紧）；平缓=中性；微蓄=虚，紧度低但有疲惫感。
TENSION_ENERGY = {"excess": 0.90, "balanced": 0.50, "low": 0.25}

# 三路证据权重：Q2–Q6 是"近期常态"（底色），Q7 与自评是"此刻"，故状态与主观合计 0.65。
TENSION_WEIGHTS = {"energy": 0.40, "dominance": 0.35, "self": 0.25}

TENSION_LEVELS = (
    (25.0, "relaxed", "放松", "整体松下来了，这次只当作一次顺时的休息。"),
    (50.0, "calm", "平和", "状态比较平稳，没有明显积压的紧张。"),
    (75.0, "tense", "偏紧", "身体还带着点没卸掉的劲，适合让声音替你慢慢松一松。"),
    (101.0, "very_tense", "紧张", "此刻绷得比较明显，建议先只做呼吸、不急着做别的。"),
)

# 紧绷类型：主导五行给"性质"，能量态给"方向"，与五音路由矩阵同构，便于解释与验收。
TENSION_TYPE = {
    "wood": ("stagnant", "木郁", "气机郁滞：想推进又被卡住"),
    "fire": ("agitated", "火亢", "神浮气张：脑子转得快、停不下来"),
    "earth": ("knotted", "土结", "思虑缠结：反复想、放不下"),
    "metal": ("contracted", "金收", "收敛过度：绷得紧、难松口"),
    "water": ("fearful", "水恐", "内收戒备：先观察、不敢松"),
}
ENERGY_MODIFIER = {
    "excess": ("excess", "偏亢"),
    "balanced": ("balanced", "持平"),
    "low": ("low", "偏虚"),
}

# 融合生理证据时的默认权重（问卷为主、生理为辅；真实手环帧 ≥30 条才启用）
PHYSIO_FUSE_LAMBDA = 0.30


def tension_level_of(score: float) -> dict:
    """分数 → 四档。切点 25 / 50 / 75 与旧版放松四档同构，便于口径统一。"""
    for upper, key, zh, note in TENSION_LEVELS:
        if score < upper:
            return {"level": key, "levelZh": zh, "note": note}
    upper, key, zh, note = TENSION_LEVELS[-1]
    return {"level": key, "levelZh": zh, "note": note}


def tension_type_of(dominant: str, energy: str) -> dict:
    """主导五行 × 能量态 → 紧绷类型（性质 + 方向）。"""
    key, zh, desc = TENSION_TYPE[dominant]
    ekey, ezh = ENERGY_MODIFIER[energy]
    return {
        "type": f"{key}_{ekey}",
        "typeZh": f"{zh}·{ezh}",
        "typeDesc": desc,
        "energyModifier": ezh,
    }


def _confidence(gap: float, self_raw: float | None, self_gap: float, ties: int) -> dict:
    """置信度 0–1：数据完整度 0.45 + 作答区分度 0.30 + 自评一致性 0.25。

    两处封顶：五维全等（底色项无信息）不超过 0.45；最高分并列（方向不确定）不超过 0.65。
    """
    fullness = 1.0 if self_raw is not None else 0.6
    if gap <= 0.05:
        tie_penalty = 1.0          # 五维全等 → 底色项无信息
    elif ties > 1:
        tie_penalty = 0.5          # 最高分并列 → 方向只能取均值
    else:
        tie_penalty = 0.0
    conflict = min(1.0, abs(self_gap) / 50.0)

    conf = 0.45 * fullness + 0.30 * (1.0 - tie_penalty) + 0.25 * (1.0 - conflict)
    if gap <= 0.05:
        conf = min(conf, 0.45)
    elif ties > 1:
        conf = min(conf, 0.65)
    conf = round(max(0.0, min(1.0, conf)), 2)
    label = "高" if conf >= 0.75 else ("中" if conf >= 0.50 else "低")
    return {"confidence": conf, "confidenceLabel": label,
            "fullness": round(fullness, 2), "tiePenalty": tie_penalty,
            "conflictPenalty": round(conflict, 2)}


def tension_of(
    answers: dict[str, str],
    mood: dict | None = None,
    when: datetime | None = None,
) -> dict:
    """问卷（+ 体验前自评）→ 紧绷程度。

    计入：Q2–Q6（五志偏胜）、Q7（能量态）、自评 tension。
    不计入：Q1 场景、Q8 音色（都是"想要什么"）；六气与时段（外部时令，只用于五音路由）。
    """
    r = score_answers(answers, when)
    base = r.base_scores
    mean_b = sum(base.values()) / len(base)
    top = max(base.values())
    top_els = [e for e in ELEMENTS if abs(base[e] - top) < 1e-9]

    # 底色证据：偏胜幅度 × 五志方向。并列时取并列维方向权重的均值，避免"碰巧取到木"。
    gap = top - mean_b
    p = max(0.0, min(1.0, gap / 2.0))
    dir_max = max(TENSION_DIRECTION.values())
    dir_weight = sum(TENSION_DIRECTION[e] for e in top_els) / len(top_els)
    dominance = p * (dir_weight / dir_max)
    dominant = max(top_els, key=lambda e: (TENSION_DIRECTION[e], -ELEMENTS.index(e)))

    # 状态证据
    energy = TENSION_ENERGY[r.energy]

    # 主观证据
    self_raw = None
    if mood:
        v = mood.get("tension")
        if isinstance(v, (int, float)):
            self_raw = float(v)
    self_comp = 0.5 if self_raw is None else max(0.0, min(1.0, (self_raw - 1.0) / 9.0))

    raw = (
        TENSION_WEIGHTS["energy"] * energy
        + TENSION_WEIGHTS["dominance"] * dominance
        + TENSION_WEIGHTS["self"] * self_comp
    )
    score = round(max(0.0, min(1.0, raw)) * 100, 0)
    lv = tension_level_of(score)

    # 问卷侧（去掉自评后按比例放大）与自评侧的落差，用于提示作答矛盾
    q_raw = TENSION_WEIGHTS["energy"] * energy + TENSION_WEIGHTS["dominance"] * dominance
    q_score = round(q_raw / (TENSION_WEIGHTS["energy"] + TENSION_WEIGHTS["dominance"]) * 100, 0)
    self_score = round(self_comp * 100, 0)
    self_gap = round(self_score - q_score, 0)

    notes: list[str] = []
    if gap <= 0.05:
        notes.append("五维无明显偏胜（可能作答趋同），底色项记 0，判定主要看能量态与自评")
    if self_raw is None:
        notes.append("未提交体验前自评，主观项按中性 5 分计")
    if len(top_els) > 1 and gap > 0.05:
        notes.append("五维最高分并列，方向取并列维均值：" + "、".join(ELEMENT_ZH[e] for e in top_els))
    if self_raw is not None and abs(self_gap) >= 25:
        notes.append(
            f"自评 {self_raw:.0f} 分与问卷判断相差 {abs(self_gap):.0f} 分"
            f"（问卷 {q_score:.0f} / 自评 {self_score:.0f}），建议复核作答是否偏直觉"
        )

    conf = _confidence(gap, self_raw, self_gap, len(top_els))
    if gap <= 0.05:
        # 五维拉不开时，主导五行只是并列名单里的第一个，不该拿它下类型结论
        ttype = {"type": "undifferentiated", "typeZh": "未显偏胜",
                 "typeDesc": "五维接近，没有明显的主导情志，紧度主要看此刻能量与自评",
                 "energyModifier": ENERGY_MODIFIER[r.energy][1]}
    else:
        ttype = tension_type_of(dominant, r.energy)

    return {
        "score": score,
        "level": lv["level"],
        "levelZh": lv["levelZh"],
        "note": lv["note"],
        "notes": notes,
        "dominant": dominant,
        "dominantZh": ELEMENT_ZH[dominant],
        "topElements": [ELEMENT_ZH[e] for e in top_els],
        "energy": r.energy,
        "energyZh": dict(ENERGIES.values())[r.energy],
        **ttype,
        **conf,
        "questionnaireScore": q_score,
        "selfScore": self_score,
        "selfGap": self_gap,
        "components": {
            "energy": round(energy * TENSION_WEIGHTS["energy"] * 100, 1),
            "dominance": round(dominance * TENSION_WEIGHTS["dominance"] * 100, 1),
            "self": round(self_comp * TENSION_WEIGHTS["self"] * 100, 1),
        },
        "detail": {
            "baseScores": base,
            "mean": round(mean_b, 2),
            "top": top,
            "gap": round(gap, 2),
            "dominanceRaw": round(p, 2),
            "directionWeight": round(dir_weight, 3),
            "directionWeightMax": dir_max,
            "selfTension": self_raw,
        },
        "formula": "0.40·能量态 + 0.35·偏胜度×方向 + 0.25·自评tension（各项先归一 0–1，×100）",
        "source": "questionnaire",
    }


# ------------------------------------------------------------ 生理融合（预留） ----
def physiology_tension(hr_z: float, hrv_z: float) -> float:
    """生理侧紧绷度 0–100。

    取生理紧张 z 分数 z_t = 0.65·(−z_HRV) + 0.35·z_HR（HRV 低于基线与心率高于基线，
    都记为更紧），再映射 T = 50 + 20·z_t 并截断到 0–100（z_t = ±2.5 触顶到底）。
    z 由个人基线给出，取中位数与 1.4826×MAD 估计，避免受少数异常帧影响。
    """
    z_t = 0.65 * (-hrv_z) + 0.35 * hr_z
    return round(max(0.0, min(100.0, 50.0 + 20.0 * z_t)), 1)


def fuse_physiology(t_questionnaire: float, t_physiology: float, lam: float = PHYSIO_FUSE_LAMBDA) -> float:
    """问卷分与生理分融合：默认 0.7 / 0.3。真实帧不足 30 条时不要调用。"""
    lam = max(0.0, min(1.0, lam))
    return round((1.0 - lam) * t_questionnaire + lam * t_physiology, 1)