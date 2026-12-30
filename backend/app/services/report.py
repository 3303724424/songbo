"""体验报告生成：输出对齐 7 区图文模板的字段。

所有文案遵守合规口径：只描述放松体验，不做医疗诊断或疗效承诺。
"""

from __future__ import annotations

from datetime import datetime

from ..core import response_matrix as RM

# 五音主题色（区 1 按主导五行切换）
THEME = {
    "wood": {"color": "#2A9D8F", "grad": "#52B788", "name": "木·角音"},
    "fire": {"color": "#E76F51", "grad": "#F4A261", "name": "火·徵音"},
    "earth": {"color": "#D9922B", "grad": "#E9B949", "name": "土·宫音"},
    "metal": {"color": "#4C8BF5", "grad": "#63B3ED", "name": "金·商音"},
    "water": {"color": "#7C5CE6", "grad": "#4C8BF5", "name": "水·羽音"},
}

TONE_ELEMENT = {"jue": "wood", "zhi": "fire", "gong": "earth", "shang": "metal", "yu": "water"}

ELEMENT_STATE = {"wood": "松", "fire": "宁", "earth": "安", "metal": "清", "water": "静"}
ORGAN = {"wood": "肝", "fire": "心", "earth": "脾", "metal": "肺", "water": "肾"}

HERO_TITLE = {
    "wood": "舒展生发，顺时倾听",
    "fire": "明亮温润，缓缓收拢",
    "earth": "厚土安顿，稳稳承托",
    "metal": "清透留白，心绪归位",
    "water": "深静如夜，温柔包裹",
}

TIPS = {
    "wood": [
        {"title": "一杯陈皮青茶", "body": "午后温饮一小杯，帮气机舒展条达", "icon": "茶"},
        {"title": "睡前三分钟拉伸", "body": "双手上举、侧腰轻拉，松开久坐的紧绷", "icon": "动"},
        {"title": "清晨开窗五分钟", "body": "早起迎风吐纳，让自己先舒展再出发", "icon": "时"},
    ],
    "fire": [
        {"title": "莲子心茶", "body": "傍晚少量温饮，清一清多余的心火", "icon": "茶"},
        {"title": "揉揉掌心", "body": "睡前两分钟搓热劳宫穴，再轻闭眼静坐", "icon": "动"},
        {"title": "午间小憩十分钟", "body": "日中阳盛时闭目养神，别把弦绷太紧", "icon": "时"},
    ],
    "earth": [
        {"title": "山药小米粥", "body": "晚饭少量温食，给脾胃一点踏实底气", "icon": "茶"},
        {"title": "顺时针摩腹", "body": "睡前两分钟轻揉腹部，帮自己放松下来", "icon": "动"},
        {"title": "午后静坐片刻", "body": "运化时段少食思虑，给脑子留点余地", "icon": "时"},
    ],
    "metal": [
        {"title": "一杯雪梨白水", "body": "午后小口慢饮，润一润干燥的空气", "icon": "茶"},
        {"title": "深呼吸六次", "body": "睡前吸气四拍、呼气六拍，把心绪理顺", "icon": "动"},
        {"title": "傍晚整理一处", "body": "收拢桌面的一角，给思绪留出清透", "icon": "时"},
    ],
    "water": [
        {"title": "黑豆桂圆汤", "body": "晚间少量温饮，给身体一点深层的暖意", "icon": "茶"},
        {"title": "泡脚十分钟", "body": "睡前温水没过脚踝，把紧绑的节奏松开", "icon": "动"},
        {"title": "入夜少点屏幕", "body": "夜间藏精时早点熄灯，让睡意自然接管", "icon": "时"},
    ],
}

QUOTE = {
    "wood": "愿你如春日新枝，舒展、轻快、向上生长。",
    "fire": "把今天的光热轻轻收好，愿夜里安宁如常。",
    "earth": "愿你有厚土般的底气，也有稳稳的松弛。",
    "metal": "秋声清透，愿你的心绪也被慢慢理顺。",
    "water": "静夜如水，愿你被温柔包裹，安心入眠。",
}


def build_report(
    *,
    user_name: str,
    start_time: datetime,
    duration_min: int,
    session_count: int,
    report_id: str,
    wuyin: dict,
    stats: dict,
    mood_before: dict | None,
    mood_after: dict | None,
    tension_before: dict | None = None,
    tension_after: dict | None = None,
    bowl_audio: dict | None = None,
) -> dict:
    """把引擎结果 + 生理统计拼成 7 区报告字段。"""
    dominant = wuyin["dominant"]
    primary = wuyin["primary"]
    tone = wuyin["primaryTone"]
    theme = THEME[dominant]
    element = primary["element"]

    final_state = ELEMENT_STATE.get(dominant, "安")
    hero_title = HERO_TITLE.get(dominant, "顺时听音，身心归位")
    prefix = wuyin["sixQi"].get("prefix", "")
    hero_summary = (
        f"本次 {duration_min} 分钟五音颂钵体验，从{prefix}的时令出发，"
        f"以{primary['toneZh']}《{primary['track']}》同频相伴，体验后整体状态：{final_state}。"
    )

    mood_b = (mood_before or {}).get("overall", 5.0)
    mood_a = (mood_after or {}).get("overall", 5.0)

    tips = TIPS[dominant]

    t_before = tension_before or {}
    t_after = tension_after or {}
    t_score_b = t_before.get("score")
    t_score_a = t_after.get("score")
    t_delta = round(t_score_a - t_score_b, 1) if (t_score_b is not None and t_score_a is not None) else None

    return {
        # 区 0 页眉
        "reportId": report_id,
        "userName": user_name,
        "sessionDateTime": start_time.strftime("%Y-%m-%d %H:%M"),
        "durationMin": duration_min,
        # 区 1 今日身心签
        "score": stats["totalScore"],
        "scoreDelta": stats["scoreDelta"],
        "q1_scene": wuyin["sceneZh"],
        "sixQiName": wuyin["sixQi"]["name"],
        "timeSlotName": wuyin["timeSlot"]["name"],
        "heroTitle": hero_title,
        "heroSummary": hero_summary,
        "finalState": final_state,
        "toneStamp": f"{primary['toneZh']}·{primary['track']}",
        "theme": theme,
        # 紧绷程度（问卷 + 自评；体验后自评提交后可重算）
        "tensionScore": t_score_b,
        "tensionLevel": t_before.get("levelZh"),
        "tensionNote": t_before.get("note"),
        "tensionDrivers": {
            "dominant": t_before.get("dominantZh"),
            "topElements": t_before.get("topElements"),
            "energy": t_before.get("energyZh"),
            "components": t_before.get("components"),
        },
        "tensionType": t_before.get("typeZh"),
        "tensionTypeDesc": t_before.get("typeDesc"),
        "tensionConfidence": t_before.get("confidence"),
        "tensionConfidenceLabel": t_before.get("confidenceLabel"),
        "tensionNotes": t_before.get("notes"),
        "tensionSource": t_before.get("source"),
        "tensionPhysiologyScore": t_before.get("physiologyScore"),
        "tensionFusion": t_before.get("fusion"),
        "tensionAfterSource": t_after.get("source"),
        "tensionAfterPhysiologyScore": t_after.get("physiologyScore"),
        "tensionAfterScore": t_score_a,
        "tensionAfterLevel": t_after.get("levelZh"),
        "tensionDelta": t_delta,
        # 区 2 身体变化四卡
        "hrBefore": stats["hrBefore"],
        "hrAfter": stats["hrAfter"],
        "hrDelta": stats["hrDelta"],
        "rmssdDelta": stats["rmssdDelta"],
        "rmssdDeltaPct": stats["rmssdDeltaPct"],
        "sdnn": stats["sdnn"],
        "lfHf": stats["lfHf"],
        "brBefore": stats["brBefore"],
        "brAfter": stats["brAfter"],
        "brDelta": stats["brDelta"],
        "brBand": stats.get("brBand"),
        "spo2Before": stats["spo2Before"],
        "spo2After": stats["spo2After"],
        "spo2Delta": stats["spo2Delta"],
        "spo2Status": stats.get("spo2Status"),
        "stillBefore": stats["stillBefore"],
        "stillPct": stats["stillPct"],
        "moodBefore": mood_b,
        "moodAfter": mood_a,
        "vitalWeights": stats.get("vitalWeights") or RM.scoring_weights(),
        # 区 3 40 分钟曲线
        "curvePoints": stats["curvePoints"],
        "peakMin": stats["peakMin"],
        "curveCaption": stats["curveCaption"],
        # 区 4 五行画像
        "scores": wuyin["scores"],
        "baseScores": wuyin.get("baseScores"),
        "physioApplied": wuyin.get("physioApplied"),
        "physioWeights": wuyin.get("physioWeights"),
        "physioSummary": wuyin.get("physioSummary"),
        "dominantWithoutPhysio": wuyin.get("dominantWithoutPhysioZh"),
        "dominantChangedByPhysio": wuyin.get("dominantChangedByPhysio"),
        "afterScores": wuyin["afterScores"] if "afterScores" in wuyin else wuyin["scores"],
        "dominantElement": f"{wuyin['dominantZh']}·{ORGAN.get(dominant, '')}",
        "dominantZh": wuyin["dominantZh"],
        "q7_energy": wuyin["energyZh"],
        "sixQiElement": wuyin["sixQi"]["elementZh"],
        "timeElement": wuyin["timeSlot"]["elementZh"],
        "whyBody": wuyin["reason"],
        # 区 5 五音处方
        "trackName": primary["track"],
        "primaryTone": primary["toneZh"],
        # 兼容字段：曲库文件名（旧前端与旧报告模板仍读它）
        "audioFile": primary["file"],
        # 播放侧真实来源（bowl_audio 契约，见 docs/颂钵音频接口.md）
        "audioTrack": bowl_audio,
        "audioProvider": (bowl_audio or {}).get("provider"),
        "audioTrackId": (bowl_audio or {}).get("trackId"),
        "audioUrl": (bowl_audio or {}).get("url"),
        "audioTitle": (bowl_audio or {}).get("title") or primary["track"],
        "audioDurationSeconds": (bowl_audio or {}).get("durationSeconds"),
        "audioPlaceholder": (bowl_audio or {}).get("placeholder", True),
        "audioGainDb": (bowl_audio or {}).get("gainDb", 0.0),
        "audioLeadInSeconds": (bowl_audio or {}).get("leadInSeconds", 0),
        "q8_timbre": wuyin["timbreZh"],
        "toneElement": f"{primary['elementZh']}·{primary['toneZh']}",
        "toneResponse": RM.tone_response(tone),
        "responseMatrix": [
            {
                "tone": r["tone"],
                "toneZh": r["toneZh"],
                "track": r["track"],
                "elementZh": r["elementZh"],
                "organ": r["organ"],
                "state": r["state"],
                "bpm": r["bpm"],
                "focus": r["focus"],
                "primaryFocus": r["primaryFocus"],
                "compliance": r["compliance"],
            }
            for r in RM.all_responses()
        ],
        "routingRule": wuyin["routeRule"],
        "routePrinciple": wuyin.get("routePrinciple"),
        "tieNote": wuyin.get("tieNote"),
        "bestTime": wuyin["bestTime"],
        "homeGuide": wuyin["homeGuide"],
        "backup": wuyin["backup"],
        # 区 6 日常养护
        "tips": tips,
        # 区 7 日签
        "closingQuote": QUOTE.get(dominant, "愿你今夜安睡，明日从容。"),
        "sessionCount": session_count,
    }
