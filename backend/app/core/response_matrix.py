"""五音与智能手表生命指标对应关系（响应矩阵）。

依据《五音与智能手表生命指标对应关系及算法接口规范》（健康医疗科技学院，2026-12）。

三条边界：
1. 手表信号反映自主神经唤醒与躯体静息，属"多对一"，不能反推五脏。
2. 五音共用同一套 L1 生理评分底座；各音的「重点观察方向」属 L3 待检假设，
   只用于报告解读与后续对照实验，不硬编码成疗效或专属加分。
3. 呼吸率（BR）与血氧（SpO2）作为低权重辅助指标：呼吸率并入呼吸/静卧项，
   血氧权重 4% 且同时承担安全门控。

总分权重（可在 total_scores 中核对，合计 1.0）：
    主观自评          40%
    心率 / HRV        35%   （HR 40% / RMSSD 60%）
    呼吸 / 静卧       21%   （BR 35% / Still 65% → BR 占总分 7.35%）
    血氧 SpO2          4%   （低权重，兼安全门控）
"""

from __future__ import annotations

import copy

# 总分一级权重
TOTAL_WEIGHTS = {
    "subjective": 0.40,
    "cardio": 0.35,
    "resp": 0.25,
    "spo2": 0.0,
}
# 二级权重
CARDIO_SUB = {"hr": 0.45, "rmssd": 0.55}
RESP_SUB = {"br": 0.45, "still": 0.55}

# 五音（顺序与 wuyin.TONES 保持一致）
TONE_ORDER = ("jue", "zhi", "gong", "shang", "yu")

# 生命指标口径（权重与算法一致；normal 为健康成人静息常见范围）
VITAL_SIGNS = {
    "hr": {
        "key": "hr", "zh": "心率", "en": "HR", "unit": "次/分",
        "role": "主力指标", "weight": 0.14, "weightPct": 14.0,
        "normal": "60–100", "scoring": True,
        "safety": "HR >120 或 <45 bpm 持续 60 s 立即中止",
    },
    "rmssd": {
        "key": "rmssd", "zh": "HRV（RMSSD）", "en": "RMSSD", "unit": "ms",
        "role": "主力指标", "weight": 0.21, "weightPct": 21.0,
        "normal": "按个人基线计算 Δ%，不设统一绝对阈值", "scoring": True,
        "safety": "有效 PPI 比例 <75% 时自动降级，不虚构涨幅",
    },
    "br": {
        "key": "br", "zh": "呼吸率", "en": "BR", "unit": "次/分",
        "role": "低权重辅助指标", "weight": round(0.21 * 0.35, 4), "weightPct": 7.4,
        "normal": "12–20（舒适带 9–15）", "scoring": True,
        "safety": "BR >28 或 <8 次/分持续 60 s 立即中止",
    },
    "still": {
        "key": "still", "zh": "身体静默度", "en": "Still", "unit": "%",
        "role": "主力指标", "weight": round(0.21 * 0.65, 4), "weightPct": 13.7,
        "normal": "越高越安稳，目标 ≥85%", "scoring": True,
        "safety": "静默度不足时暂缓 HRV 判读",
    },
    "spo2": {
        "key": "spo2", "zh": "血氧饱和度", "en": "SpO2", "unit": "%",
        "role": "低权重辅助指标（兼安全门控）", "weight": 0.04, "weightPct": 4.0,
        "normal": "95–100", "scoring": True,
        "safety": "连续 ≥2 次 <94% 提示复检佩戴；单次 <90% 立即复测，仍低或持续 ≥30 s 停播",
    },
}

# 五音 × 生命指标响应矩阵
# primaryFocus：报告里最值得先看的指标；focus：仍纳入观察的指标
# observations：各指标的观察口径（L1 通用底座 + L3 分音观察方向）
TONE_RESPONSE = {
    "jue": {
        "tone": "jue", "toneZh": "角音", "track": "舒展",
        "element": "wood", "elementZh": "木", "organ": "肝",
        "theme": "木·春风生发", "color": "#2A9D8F",
        "bpm": "58–68（中后段淡切至 56–60）", "freqBand": "mid_flowing",
        "acoustic": "中频流畅舒展、颂钵泛音层次丰富；前段主体轨略快，中后段淡切慢速轨",
        "state": "节奏偏赶、略感紧绷，或想顺着明朗生机舒展身心",
        "selection": "情绪疏导与双向平衡：木·平缓、木·正盛疏达、土·正盛（木克土）、火·微蓄；免问卷模式状态2备选或状态3日间温和生发",
        "focus": ["still", "rmssd", "hr", "br", "spo2"],
        "primaryFocus": ["still", "rmssd"],
        "observations": {
            "hr": "观察中后段心率平稳回落",
            "rmssd": "观察中后段 RMSSD 回升",
            "br": "观察呼吸趋向深缓匀称",
            "still": "评估静默窗身体静默度提升，不惩罚前段适度情绪释放",
            "spo2": "低权重平稳背景确认，不参与选音加分",
        },
        "compliance": "禁写：疏肝治疗",
    },
    "zhi": {
        "tone": "zhi", "toneZh": "徵音", "track": "和光",
        "element": "fire", "elementZh": "火", "organ": "心",
        "theme": "火·温煦明亮", "color": "#E76F51",
        "bpm": "A版 52–60 / B版 66–76", "freqBand": "warm_balanced",
        "acoustic": "A 舒缓版温热柔润、中低频收敛；B 日间轻唤版明亮舒畅（助眠与高心率者禁用）",
        "state": "心境温暖平缓，或日间忙碌略倦想温和提气（亢奋转羽音）",
        "selection": "柔和舒畅或日间温和温养：仅火·平缓或土·微蓄（火生土）；火·正盛默认转羽音（水克火）",
        "focus": ["hr", "rmssd", "still", "br", "spo2"],
        "primaryFocus": ["hr", "rmssd"],
        "observations": {
            "hr": "叠加心率平稳护栏，低静息基线不强制压低心率",
            "rmssd": "观察等窗长 RMSSD 变化，与羽音组对比方向分化",
            "br": "观察呼吸柔和匀称",
            "still": "观察静卧舒适平稳",
            "spo2": "低权重平稳背景确认，不参与选音加分",
        },
        "compliance": "禁写：补心 / 治心悸",
    },
    "gong": {
        "tone": "gong", "toneZh": "宫音", "track": "归心",
        "element": "earth", "elementZh": "土", "organ": "脾",
        "theme": "土·厚重安稳", "color": "#D9922B",
        "bpm": "52–62", "freqBand": "mid_low_steady",
        "acoustic": "中低频宽厚均衡、大钵浑厚共鸣；律动最均匀规律；动态起伏小、留白占比 0.18–0.28",
        "state": "反复琢磨、思虑偏重，或需要踏实安稳的承托感",
        "selection": "厚土定锚、收敛思虑与稳态维护：土·平缓、金·微蓄（土生金）、水·正盛（土克水）；免问卷模式状态2首选、状态1次选",
        "focus": ["hr", "rmssd", "still", "br", "spo2"],
        "primaryFocus": ["hr", "rmssd"],
        "observations": {
            "hr": "追踪 6 阶段曲线与静默窗心率；观察思虑偏重人群中后段心率波动方差收窄",
            "rmssd": "观察 RMSSD 稳步爬升",
            "br": "观察呼吸均匀化",
            "still": "观察微动减少、静默度稳步提升",
            "spo2": "低权重平稳背景确认，不参与选音加分",
        },
        "compliance": "禁硬编码专属权重",
    },
    "shang": {
        "tone": "shang", "toneZh": "商音", "track": "澄怀",
        "element": "metal", "elementZh": "金", "organ": "肺",
        "theme": "金·秋空清透", "color": "#4C8BF5",
        "bpm": "56–66", "freqBand": "mid_high_clear",
        "acoustic": "中高频清透空灵配柔和低频托底（柔化 >4 kHz 尖锐谐波）；可配吸4呼6慢呼吸引导；留白占比 0.22–0.32",
        "state": "偏爱留白整洁、情绪微沉，或想借深缓呼吸清理杂念",
        "selection": "轻度宣展后收敛平静、营造留白：金·平缓、金·正盛宣散、水·微蓄（金生水）；免问卷模式状态3首选",
        "focus": ["br", "rmssd", "hr", "still", "spo2"],
        "primaryFocus": ["br", "rmssd"],
        "observations": {
            "hr": "观察心率温和回落",
            "rmssd": "观察心肺耦合（RSA / RMSSD）是否更显著",
            "br": "按呼吸落入 9–15 次/分舒适带与温和降幅计分",
            "still": "观察体态静卧舒展",
            "spo2": "低权重平稳背景确认，不参与选音加分",
        },
        "compliance": "禁写：提升血氧",
    },
    "yu": {
        "tone": "yu", "toneZh": "羽音", "track": "静夜",
        "element": "water", "elementZh": "水", "organ": "肾",
        "theme": "水·静水深藏", "color": "#7C5CE6",
        "bpm": "45–58", "freqBand": "low_warm",
        "acoustic": "低频颂钵泛音为主、频谱柔和沉稳；动态起伏极低（LRA ≤4 LU）；留白占比 0.25–0.35",
        "state": "思绪亢奋难静、精力透支需深度蓄电或准备睡前安眠",
        "selection": "沉静收拢、深度助眠与蓄能：水·平缓、火·正盛（水克火）、木·微蓄（水生木）及睡前助眠；免问卷模式状态1（高唤醒）首选；21:00 后默认转羽",
        "focus": ["hr", "rmssd", "br", "still", "spo2"],
        "primaryFocus": ["hr", "rmssd"],
        "observations": {
            "hr": "追踪静默窗心率降幅；观察羽音组降幅是否最优",
            "rmssd": "追踪等窗长 RMSSD 抬升；观察羽音组增幅是否最优",
            "br": "追踪呼吸落入 9–15 次/分舒适带",
            "still": "追踪静默度攀升；观察静默窗 Still ≥90% 达标率",
            "spo2": "低权重平稳背景确认，不参与选音加分",
        },
        "compliance": "禁写：治疗失眠 / 必降心率",
    },
}


def tone_response(tone: str) -> dict:
    """取单个五音的响应矩阵（深拷贝，调用方可安全修改）。"""
    return copy.deepcopy(TONE_RESPONSE.get(tone, TONE_RESPONSE["gong"]))


def all_responses() -> list[dict]:
    """全部五音的响应矩阵，顺序：角、徵、宫、商、羽。"""
    return [tone_response(t) for t in TONE_ORDER]


def vital_signs() -> list[dict]:
    """五项生命指标口径（含权重、正常范围、安全红线）。"""
    return [copy.deepcopy(VITAL_SIGNS[k]) for k in ("hr", "rmssd", "br", "still", "spo2")]


def low_weight_metrics() -> list[dict]:
    """被显式标记为低权重的两个指标：呼吸率、血氧。"""
    return [copy.deepcopy(VITAL_SIGNS[k]) for k in ("br", "spo2")]


def scoring_weights() -> dict:
    """评分权重总表（供接口与报告展示）。"""
    return {
        "total": dict(TOTAL_WEIGHTS),
        "cardioSub": dict(CARDIO_SUB),
        "respSub": dict(RESP_SUB),
        "byMetric": {
            "subjective": TOTAL_WEIGHTS["subjective"],
            "hr": round(TOTAL_WEIGHTS["cardio"] * CARDIO_SUB["hr"], 4),
            "rmssd": round(TOTAL_WEIGHTS["cardio"] * CARDIO_SUB["rmssd"], 4),
            "br": round(TOTAL_WEIGHTS["resp"] * RESP_SUB["br"], 4),
            "still": round(TOTAL_WEIGHTS["resp"] * RESP_SUB["still"], 4),
            "spo2": TOTAL_WEIGHTS["spo2"],
        },
        "lowWeight": ["br", "spo2"],
        "note": "心率/HRV 为主力，呼吸率与血氧为低权重辅助；血氧同时承担安全门控。",
    }
