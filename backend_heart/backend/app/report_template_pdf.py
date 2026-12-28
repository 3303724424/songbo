"""Fill the user's five finished A4 PDF reports while removing sample data."""
from __future__ import annotations

from datetime import datetime
from math import cos, isfinite, pi, sin
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parent / "data" / "report_templates"
FONT = "C:/Windows/Fonts/simhei.ttf"
TRACKS = {"02_jue": ("01_", "#2A9D8F", "角音《舒展》"),
          "05_zhi": ("02_", "#E76F51", "徵音《和光》"),
          "01_gong": ("03_", "#D9922B", "宫音《归心》"),
          "04_shang": ("04_", "#4C8BF5", "商音《澄怀》"),
          "03_yu": ("05_", "#7C5CE6", "羽音《静夜》")}
TEXT_THEMES = {"02_jue": "#19796E", "05_zhi": "#AD5038", "01_gong": "#8F621E",
               "04_shang": "#2F5FAF", "03_yu": "#6245AB"}
ELEMENT_COLORS = ("#2A9D8F", "#E76F51", "#D9922B", "#4C8BF5", "#7C5CE6")
ELEMENTS = ("wood", "fire", "earth", "metal", "water")
NAMES = ("木·舒展", "火·和光", "土·归心", "金·澄怀", "水·静夜")
QUESTION_LABELS = ("此刻想获得的陪伴", "舒展与行动倾向", "明亮与灵感倾向", "踏实与安稳倾向",
                   "整洁与留白倾向", "沉静与独处倾向", "此刻内在能量", "偏好的颂钵声音质地")
QUESTION_OPTIONS = (
    ("随意聆听", "冥想放空", "恢复专注", "舒缓身心", "轻盈修复", "安稳助眠"),
    *((("完全不符合", "不太符合", "一般", "比较符合", "非常符合"),) * 5),
    ("正盛·偏外放", "平缓·刚刚好", "微蓄·偏内收"),
    ("低沉浑厚", "清脆空灵", "自然融音"),
)


def _number(value, low=-float("inf"), high=float("inf")):
    try:
        number = float(value)
        return number if isfinite(number) and low <= number <= high else None
    except (TypeError, ValueError):
        return None


def _rgb(value):
    value = value.lstrip("#")
    return tuple(int(value[i:i + 2], 16) / 255 for i in (0, 2, 4))


def render_report(record: dict) -> bytes:
    plan = record.get("fiveTonePlan") if isinstance(record.get("fiveTonePlan"), dict) else {}
    track = plan.get("trackId")
    prefix, color, tone = TRACKS.get(track, TRACKS["01_gong"])
    # MOCK/local archive exports may carry a display alias from the prototype
    # (for example 羽音《月色微光》 while the backend catalog calls it 静夜).
    # Prefer that explicit display label; telemetry/report layout still comes
    # only from the supplied record and never from the alias.
    display_tone = record.get("displayTone")
    display_tone = display_tone.strip()[:24] if isinstance(display_tone, str) and display_tone.strip() else tone
    matches = sorted(ROOT.glob(prefix + "*.pdf"))
    if not matches:
        raise FileNotFoundError("A4 报告模板缺失：" + prefix)
    doc = pymupdf.open(matches[0])
    page = doc[0]
    theme = _rgb(color)
    theme_text = _rgb(TEXT_THEMES.get(track, "#1F2937"))
    dark = _rgb("#1F2937")
    muted = _rgb("#64748B")
    # Keep the supplied artwork, borders and background. Remove all sample
    # text except the fixed report title and legal footer.
    for block in page.get_text("blocks"):
        x0, y0, x1, y1, value = block[:5]
        if y0 < 60 and x0 < 300:
            continue
        if y0 >= 795:
            continue
        page.add_redact_annot(pymupdf.Rect(x0 - .4, y0 - .4, x1 + .4, y1 + .4), fill=None, cross_out=False)
    page.apply_redactions(images=0, graphics=0, text=0)
    font_name = "songbo-cjk" if Path(FONT).is_file() else "china-s"
    if font_name == "songbo-cjk":
        page.insert_font(fontname=font_name, fontfile=FONT)

    def put(x, y, value, size=9, ink=dark, limit=55):
        page.insert_text((x, y), str(value if value is not None else "未记录")[:limit],
                         fontsize=size, fontname=font_name, color=ink, overlay=True)

    def box(rect, fill):
        page.draw_rect(pymupdf.Rect(*rect), color=None, fill=_rgb(fill), overlay=True)

    def section(x, y, value):
        put(x, y, value, 11, dark)

    at = _number(record.get("at"), 1)
    date = datetime.fromtimestamp(at / 1000).strftime("%Y-%m-%d %H:%M") if at else "未记录"
    duration = _number(record.get("durationSeconds"), 0)
    duration_text = f"{duration / 60:.1f} 分钟" if duration is not None else "未记录"
    source = {"real_device": "真实手环", "simulated_device": "模拟手环演示",
              "questionnaire": "仅问卷", "preview": "声音试听"}.get(record.get("dataMode"), "未标注")
    hearts = []
    for point in (record.get("heartRateTimeline") or [])[:3600]:
        if isinstance(point, dict):
            t, v = _number(point.get("at")), _number(point.get("bpm"), 25, 240)
            if t is not None and v is not None:
                hearts.append((t, v))
    tensions = [_number(p.get("tension"), 0, 10) for p in (record.get("timeline") or [])[:3600] if isinstance(p, dict)]
    tensions = [v for v in tensions if v is not None]
    scores = plan.get("scores") if isinstance(plan.get("scores"), dict) else {}
    played = record.get("playedAudioHistory") or []
    actual = "、".join(str(p.get("title") or p.get("audioId") or "")[:12]
                      for p in played[:2] if isinstance(p, dict)) or "未记录"
    goal = { "A": "随意聆听", "B": "冥想放空", "C": "恢复专注", "D": "舒缓身心",
             "E": "轻盈修复", "F": "安稳助眠" }.get((record.get("questionnaire") or {}).get("Q1"), "未记录")
    energy = {"excess": "正盛·偏外放", "balanced": "平缓·刚刚好", "low": "微蓄·偏内收"}.get(plan.get("energyState"), "未记录")
    dominant = {"wood": "木", "fire": "火", "earth": "土", "metal": "金", "water": "水"}.get(plan.get("dominantElement"), "未记录")

    # Header and summary exactly occupy the reference PDF's data positions.
    put(368, 40, "体验人：本次体验", 8)
    put(463, 40, "体验日期：" + date, 7)
    put(368, 52, "体验时长：" + duration_text, 8)
    put(463, 52, "报告编号：" + str(record.get("id") or "未记录")[:17], 7)
    put(43, 107, "本次身心舒缓总分", 8, muted)
    put(43, 135, "— / 10 分", 20, theme_text)
    put(43, 152, "缺少完整前后自评，暂不计算", 7, muted)
    put(171, 103, "目标：" + goal, 8, theme_text)
    put(308, 103, "六气：" + str(plan.get("sixQi") or "未记录")[:10], 7, _rgb("#2F5FAF"))
    put(425, 103, "时段：" + str(plan.get("timeElement") or "未记录")[:7], 7, _rgb("#6245AB"))
    put(166, 125, "本次五音匹配 · " + display_tone, 13, dark)
    put(166, 141, f"本次完成 {duration_text} 的声音体验。报告仅呈现实际保存的数据。", 8, muted)
    put(166, 154, "数据来源：" + source + "；推荐曲目与实际播放分开记录。", 8, muted)
    put(496, 161, display_tone, 7, theme_text)

    section(50, 209, "01 · 身体变化实测一览（体验前 → 体验后）")
    put(435, 209, "采集来源：" + source, 7, muted)
    first_hr = f"{hearts[0][1]:.0f}" if len(hearts) >= 2 else "—"
    last_hr = f"{hearts[-1][1]:.0f}" if len(hearts) >= 2 else "—"
    metrics = [
        (82, "心跳与 HRV", f"{first_hr} → {last_hr} 次/分", "HRV 未保存到本次记录", "#E04F5F"),
        (211, "呼吸节律", "未采集", "本次记录暂无呼吸数据", "#2A9D8F"),
        (340, "身体安稳静卧度", "未采集", "本次记录暂无静卧数据", "#4C8BF5"),
        (470, "主观松弛自评", str(record.get("feedback") or "未填写")[:7], "体验后用户反馈", "#7C5CE6"),
    ]
    for x, heading, value, note, accent in metrics:
        put(x, 237, heading, 8, dark)
        put(x, 251, value, 10 if len(value) > 9 else 12,
            muted if value in ("未采集", "未填写") else _rgb(accent))
        put(x - 22, 284, note, 7, muted, 22)
    for left, right in ((49, 157), (178, 286), (308, 416), (438, 546)):
        box((left, 263, right, 268), "#E8E2D8")
    box((308, 255, 417, 272), "#EDF3FF")

    # The sample curves are graphics, so cover their interior before drawing real series.
    box((84, 302, 376, 366), "#FAF8F4")
    put(89, 316, "本次心率变化", 8, muted)
    if len(hearts) >= 2 and record.get("dataMode") in ("real_device", "simulated_device"):
        t0, t1 = hearts[0][0], hearts[-1][0]
        lo, hi = min(v for _, v in hearts) - 4, max(v for _, v in hearts) + 4
        points = [(90 + (t - t0) / max(1, t1 - t0) * 277,
                   350 - (v - lo) / max(1, hi - lo) * 25) for t, v in hearts]
        for a, b in zip(points, points[1:]):
            page.draw_line(a, b, color=theme, width=1.8, overlay=True)
    else:
        put(155, 342, "暂无有效心率曲线", 9, muted)
    put(90, 367, "开始采集", 7, muted)
    put(324, 367, "结束采集", 7, muted)
    put(390, 324, "本次体验趋势", 9, theme_text)
    if len(tensions) >= 2:
        put(390, 340, f"紧绷程度 {tensions[0]:.1f} → {tensions[-1]:.1f} / 10", 8)
    else:
        put(390, 340, "暂无有效紧绷曲线", 8, muted)
    put(390, 356, "曲线仅展示实际采集值", 7, muted)

    section(50, 418, "02 · 顺时五行气机画像与选音解读")
    put(407, 418, "问卷基础分 + 顺时参考", 7, muted)
    box((58, 430, 202, 550), "#FFFFFF")
    center = (132, 488)
    angles = [(-pi / 2 + i * 2 * pi / 5) for i in range(5)]
    for scale in (1 / 3, 2 / 3, 1):
        pts = [(center[0] + 43 * scale * cos(a), center[1] + 43 * scale * sin(a)) for a in angles]
        page.draw_polyline(pts + [pts[0]], color=_rgb("#E8E2D8"), width=.7, overlay=True)
    values = [_number(scores.get(key), 0, 6.1) for key in ELEMENTS]
    if all(v is not None for v in values):
        pts = [(center[0] + 43 * v / 6.1 * cos(a), center[1] + 43 * v / 6.1 * sin(a))
               for a, v in zip(angles, values)]
        page.draw_polyline(pts + [pts[0]], color=theme, width=1.7, overlay=True)
    for i, (a, name) in enumerate(zip(angles, NAMES)):
        x, y = center[0] + 59 * cos(a) - 12, center[1] + 56 * sin(a)
        value = values[i]
        put(x, y, f"{name[:1]} {value:.1f}" if value is not None else name[:1] + " —", 7,
            _rgb(ELEMENT_COLORS[i]))
    box((58, 542, 202, 562), "#FFFFFF")
    page.draw_line((71, 553), (87, 553), color=theme, width=1.7, overlay=True)
    put(92, 556, "本次问卷维度", 7, muted)
    put(214, 458, "此刻主导倾向", 8, muted)
    put(214, 471, dominant + " · 问卷最高维度", 9, dark)
    put(331, 458, "能量虚实比喻", 8, muted)
    put(331, 471, energy, 9)
    put(448, 458, "顺时节气加权", 8, muted)
    put(448, 471, str(plan.get("sixQi") or "未记录")[:14], 8)
    put(214, 500, "为什么为你定制了" + display_tone + "？", 9, theme_text)
    put(214, 517, "依据本次问卷、能量状态与顺时参考匹配五音。", 8)
    put(214, 532, "实际感受以用户反馈为准；本结果不作诊断。", 8, muted)

    section(50, 604, "03 · 专属五音处方")
    put(82, 633, display_tone + " · 问卷建议主曲", 10, theme_text)
    put(82, 645, "实际播放：" + actual, 7)
    put(64, 671, "对应五音", 7, muted)
    put(58, 683, display_tone, 8, theme_text)
    put(139, 671, "调和方向", 7, muted)
    put(137, 683, energy, 8)
    put(214, 671, "建议复听", 7, muted)
    put(207, 683, "按个人感受", 8)
    put(50, 718, "居家复听指引：选择舒适音量与时长；背景声：" + str(record.get("backgroundKind") or "未记录"), 7)
    section(299, 604, "04 · 带回日常的温柔养护")
    tips = [
        ("今晚一小口", "饮用温水，按个人习惯规律饮食。"),
        ("睡前两分钟", "做轻缓呼吸或伸展，以舒适为准。"),
        ("顺时小提醒", "给今天留一点安静的休息时间。"),
    ]
    for yy, (heading, body) in zip((627, 665, 703), tips):
        put(326, yy, heading, 8, theme_text)
        put(326, yy + 12, body, 7, muted)
    put(79, 766, "致今晚的你 · 身心日签", 8, theme_text)
    put(79, 779, "每一次停下来，都值得被看见。", 9)
    put(510, 766, "体验反馈", 7, muted)
    put(510, 779, str(record.get("feedback") or "未填写")[:6], 8, theme_text)
    # The fixed legal disclaimer and title are the original PDF's own content.
    answers = record.get("questionnaire") or {}
    if isinstance(answers, dict) and any(f"Q{i}" in answers for i in range(1, 9)):
        extra = doc.new_page(width=page.rect.width, height=page.rect.height)
        if font_name == "songbo-cjk":
            extra.insert_font(fontname=font_name, fontfile=FONT)
        extra.draw_rect(extra.rect, color=None, fill=_rgb("#FAF8F5"))
        extra.insert_text((34, 48), "附页 · 本次问卷作答", fontname=font_name, fontsize=18, color=theme)
        extra.insert_text((34, 68), "报告编号：" + str(record.get("id") or "未记录")[:35],
                          fontname=font_name, fontsize=9, color=muted)
        for i, heading in enumerate(QUESTION_LABELS, 1):
            code = answers.get(f"Q{i}")
            index = ord(code) - ord("A") if isinstance(code, str) and len(code) == 1 else -1
            answer = QUESTION_OPTIONS[i - 1][index] if 0 <= index < len(QUESTION_OPTIONS[i - 1]) else "未记录"
            top = 90 + (i - 1) * 86
            extra.draw_rect(pymupdf.Rect(34, top, 561, top + 70), color=_rgb("#E8E2D8"), fill=(1, 1, 1), width=.8)
            extra.insert_text((48, top + 28), f"Q{i} · {heading}", fontname=font_name, fontsize=11, color=theme)
            extra.insert_text((48, top + 52), "作答：" + answer, fontname=font_name, fontsize=10, color=dark)
        extra.insert_text((34, 812), "问卷仅用于声音匹配，不作为医学或心理诊断量表。",
                          fontname=font_name, fontsize=8, color=muted)
    result = doc.tobytes(garbage=4, deflate=True)
    doc.close()
    return result
