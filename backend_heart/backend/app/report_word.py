"""Fill the chosen A4 Word report and export a PDF using a local office renderer."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from math import cos, isfinite, pi, sin
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from threading import Lock

import pymupdf as fitz

from .report_docx import fill_template, paragraph
from .report_trend import Trend, describe_trend, trend_png
from .report_word_layout import (
    CHARTS, ELEMENTS, ELEMENT_NAMES, HEART_BPM_RANGE, METER_ACCENT, METRIC_FILLS, THEMES, TEMPLATES,
    meter_track,
)

WORD_TEMPLATES = TEMPLATES / "word"
WPS_SCRIPT = Path(__file__).parent / "export_word_pdf.ps1"
RENDER_LOCK = Lock()
GOALS = ("随意聆听", "冥想放空", "恢复专注", "舒缓身心", "轻盈修复", "安稳助眠")
QUESTION_LABELS = ("此刻想获得的陪伴", "舒展与行动倾向", "明亮与灵感倾向", "踏实与安稳倾向",
                   "整洁与留白倾向", "沉静与独处倾向", "此刻内在能量", "偏好的颂钵声音质地")
QUESTION_OPTIONS = (
    GOALS, *(("完全不符合", "不太符合", "一般", "比较符合", "非常符合"),) * 5,
    ("正盛·偏外放", "平缓·刚刚好", "微蓄·偏内收"), ("低沉浑厚", "清脆空灵", "自然融音"),
)
SOURCE = {"real_device": "真实手环", "simulated_device": "模拟手环演示", "questionnaire": "仅问卷", "preview": "声音试听"}
ELEMENT = dict(zip(ELEMENTS, ELEMENT_NAMES))
ELEMENT_CAPTIONS = ("木 · 舒展", "火 · 和光", "土 · 归心", "金 · 澄怀", "水 · 静夜")
ELEMENT_COLORS = ("19796E", "BA4C35", "956519", "2F5FAF", "6245AB")
PERIOD = dict(zip(ELEMENTS, ("早晨", "上午", "午后", "傍晚", "夜间")))
ENERGY = {"excess": "正盛·偏外放", "balanced": "平缓·刚刚好", "low": "微蓄·偏内收"}
ENERGY_METAPHOR = {"excess": "拉满的弓 · 偏实", "balanced": "整体平稳 · 平和", "low": "没电的电池 · 偏虚"}
BACKGROUND = {"mixed": "自然声和故事声", "nature": "自然声", "story": "故事声", "off": "关闭", "none": "关闭"}


class ReportExportError(RuntimeError):
    """A retryable report export failure."""


def _number(value, low, high):
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (ValueError, TypeError, OverflowError):
        return None
    return number if isfinite(number) and low <= number <= high else None


def _text(value, fallback="未记录", limit=240):
    if not isinstance(value, str):
        return fallback
    # XML 1.0 cannot contain control characters or isolated UTF-16 surrogates.
    cleaned = re.sub(r"[\x00-\x1f\x7f\ud800-\udfff\ufffe\uffff]", " ", value[:limit]).strip()
    return cleaned or fallback


def _mapping(value):
    return value if isinstance(value, dict) else {}


def _rows(value):
    return value[:3600] if isinstance(value, list) else []


def _answer(code, options):
    if isinstance(code, str) and len(code) == 1:
        index = ord(code) - ord("A")
        if 0 <= index < len(options):
            return options[index]
    return "未记录"


def _font():
    file = Path(os.environ.get("SONGBO_REPORT_FONT_FILE", "C:/Windows/Fonts/simhei.ttf"))
    return fitz.Font(fontfile=str(file)) if file.is_file() else fitz.Font("china-s")


def _colour(hexcode):
    return tuple(int(hexcode[i:i + 2], 16) / 255 for i in (0, 2, 4))


@dataclass(frozen=True)
class ProfileScores:
    base: tuple[float, ...]
    weighted: tuple[float, ...]
    scale: float = 6.1


def _profile_scores(plan):
    def read_scores(key, maximum):
        saved = _mapping(plan.get(key))
        values = tuple(_number(saved.get(element), 0, maximum) for element in ELEMENTS)
        return values if None not in values else ()

    if plan.get("source") == "ccy":
        return ProfileScores(read_scores("baseScores", 100), read_scores("scores", 100), 100)
    return ProfileScores(read_scores("baseScores", 5), read_scores("scores", 6.1))


def _radar(scores: ProfileScores, font):
    x0, y0, x1, y1 = CHARTS["radar"]
    w, h = x1 - x0, y1 - y0
    with fitz.open() as doc:
        page = doc.new_page(width=w, height=h)
        grid = _colour("E6DED1")
        angles = [-pi / 2 + i * 2 * pi / 5 for i in range(5)]
        center = (w / 2, 57)

        def polygon(values):
            return [(center[0] + 38 * r * cos(a), center[1] + 38 * r * sin(a))
                    for r, a in zip(values, angles)]

        for scale in (1 / 3, 2 / 3, 1):
            vertices = polygon([scale] * 5)
            page.draw_polyline(vertices + vertices[:1], color=grid, width=.65)
        for vertex, hexcode in zip(polygon([1] * 5), ELEMENT_COLORS):
            page.draw_line(center, vertex, color=_colour(hexcode), width=.5, stroke_opacity=.3)

        fontname = "songbo" if font.name != "Droid Sans Fallback" and font.buffer else "china-s"
        if fontname == "songbo":
            page.insert_font(fontname=fontname, fontbuffer=font.buffer)

        def caption(position, text, size, colour):
            page.insert_text(position, text, fontname=fontname, fontsize=size, color=colour)

        series = (
            (scores.base, _colour("E76F51"), None, "问卷基础分"),
            (scores.weighted, _colour("2A9D8F"), "[3 2] 0" if scores.base else None,
             "综合适配分" if scores.scale == 100 else "顺时加权分"),
        )
        legend_x = 13
        for values, ink, dashes, legend in series:
            if not values:
                continue
            vertices = polygon([score / scores.scale for score in values])
            page.draw_polyline(vertices + vertices[:1], color=ink, width=1.15,
                               fill=ink, fill_opacity=.14, dashes=dashes, closePath=True)
            for vertex in vertices:
                page.draw_circle(vertex, 1.7, color=(1, 1, 1), fill=ink, width=.65)
            page.draw_line((legend_x, h - 8), (legend_x + 8, h - 8), color=ink, width=1.7)
            caption((legend_x + 11, h - 6), legend, 6.5, _colour("64748B"))
            legend_x += 62

        for (x, y), label, hexcode in zip(polygon([1.31] * 5), ELEMENT_CAPTIONS, ELEMENT_COLORS):
            width = font.text_length(label, fontsize=7)
            caption((min(w - width - 2, max(2, x - width / 2)), y + 2), label, 7, _colour(hexcode))
        if not (scores.base or scores.weighted):
            caption((w / 2 - 22, h - 6), "暂无五行评分", 7, _colour("64748B"))
        return page.get_pixmap(matrix=fitz.Matrix(3, 3), alpha=False).tobytes("png")


def _heart_meter(points):
    x0, y0, x1, y1 = CHARTS["heart_meter"]
    with fitz.open() as doc:
        page = doc.new_page(width=x1 - x0, height=y1 - y0)
        page.draw_rect(page.rect, color=None, fill=_colour(METRIC_FILLS[0]))
        meter_track(page, page.rect)
        if points:
            low, high = HEART_BPM_RANGE
            width = page.rect.width * (points[-1][1] - low) / (high - low)
            if width > 0:
                meter_track(page, (0, 0, width, page.rect.height), METER_ACCENT)
        return page.get_pixmap(matrix=fitz.Matrix(4, 4), alpha=False).tobytes("png")


def _series(rows, field, low, high):
    by_time = {}
    for item in _rows(rows):
        item = _mapping(item)
        time = _number(item.get("at"), 0, 4102444800000)
        value = _number(item.get(field), low, high)
        if time is not None and value is not None:
            by_time[time] = value
    return sorted(by_time.items())


def report_content(record: dict) -> tuple[str, dict[str, str], list, ProfileScores, list[str], Trend]:
    plan = _mapping(record.get("fiveTonePlan"))
    answers = _mapping(record.get("questionnaire"))
    track = _text(plan.get("trackId"), "")
    if track not in THEMES:
        track = _text(plan.get("audioId"), "")
    matched = track in THEMES
    if not matched:
        track = "01_gong"
    _, _, ink, tone = THEMES[track]
    display = _text(record.get("displayTone"), tone if matched else "未记录", 48)
    mode = _text(record.get("dataMode"), "")
    source = SOURCE.get(mode, "未标注")
    duration = _number(record.get("durationSeconds"), 0, 86400 * 30)
    duration_label = f"{duration / 60:.1f} 分钟" if duration is not None else "未记录"
    at = _number(record.get("at"), 1, 4102444800000)
    date = datetime.fromtimestamp(at / 1000).strftime("%Y-%m-%d %H:%M") if at is not None else "未记录"
    name = _text(record.get("name"), "本次体验", 64)
    identifier = _text(record.get("id"), "未记录", 128)
    goal = _answer(answers.get("Q1"), GOALS)
    qi = _text(plan.get("sixQi"))
    period = PERIOD.get(_text(plan.get("timeElement"), ""), "未记录")
    energy_key = _text(plan.get("energyState"), "")
    energy = ENERGY.get(energy_key, "未记录")
    dominant_key = _text(plan.get("dominantElement"), "")
    dominant = ELEMENT.get(dominant_key, "未记录")
    scores = _profile_scores(plan)
    profile_note = "五行评分来源于本次问卷"
    if scores.base and scores.weighted:
        profile_note = "问卷基础分 ＋ 六气和时段加权"
        if plan.get("schemaVersion") == "3.1.0":
            profile_note = "问卷基础分 ＋ 六气（+0.8）＋ 时段（+0.3）"
    elif not (scores.base or scores.weighted):
        profile_note = "本次记录未保存完整五行评分"
    if scores.scale == 100:
        profile_note = "问卷基础分和综合适配分（百分制）"
    dominant_label = dominant
    if dominant_key in ELEMENT:
        index = ELEMENTS.index(dominant_key)
        dominant_label = ELEMENT_CAPTIONS[index]
        if scores.weighted:
            dominant_label += f"（{scores.weighted[index]:.1f}）"

    reason_label = f"✦ 为什么为你推荐{display}？" if matched else "本次选音解读"
    reason = "本次记录未保存五音问卷推荐。"
    if matched:
        context = []
        if goal != "未记录":
            context.append(f"你选择了「{goal}」")
        if dominant != "未记录":
            context.append(f"问卷画像以{dominant}为主")
        if energy != "未记录":
            context.append(f"你自评能量{energy.split('·')[0]}")
        if context:
            reference = "，同时参考六气和时段" if qi != "未记录" and period != "未记录" else ""
            basis = "问卷和生理数据" if plan.get("source") == "ccy" and plan.get("physioApplied") else "问卷"
            reason = "，".join(context) + f"。系统以{basis}为依据{reference}，为你匹配了{display}。"
        else:
            reason = f"本次记录的匹配曲目为{display}。问卷细项未保存，无法回看具体匹配依据。"
    points = []
    tension = []
    if mode in ("real_device", "simulated_device"):
        points = _series(record.get("heartRateTimeline"), "bpm", *HEART_BPM_RANGE)
        tension = _series(record.get("timeline"), "tension", 0, 10)
    trend = describe_trend(points, tension, mode == "simulated_device")
    heart_summary = "未采集"
    if len(points) >= 2:
        heart_summary = f"{points[0][1]:.0f} → {points[-1][1]:.0f} 次/分"
    elif points:
        heart_summary = f"{points[0][1]:.0f} 次/分"
    heart_note = "HRV 未保存到本次记录"
    if points:
        low, high = HEART_BPM_RANGE
        heart_note = f"条形刻度 {low} 至 {high} 次/分\n{heart_note}"
    feedback = _text(record.get("feedback"), "未填写")
    played = [_text(_mapping(p).get("title"), _text(_mapping(p).get("audioId"), ""))
              for p in _rows(record.get("playedAudioHistory"))[:2]]
    playback = "、".join(filter(None, played)) or "未记录"
    values = {
        "name": "体验人：" + name, "date": "体验日期：" + date,
        "duration": "体验时长：" + duration_label, "id": "报告编号：" + identifier,
        "score_label": "本次身心舒缓总分", "score": "— / 10 分", "score_note": "缺少前后自评，暂不计算",
        "goal": "目标：" + goal, "six_qi": qi, "period": period,
        "match": "本次五音匹配 · " + display if matched or display != "未记录" else "本次声音体验",
        "summary": f"体验时长 {duration_label}。数据来源：{source}。\n报告仅呈现本次已记录的数据。",
        "sound_badge": display,
        "section_vitals": "01 · 身体变化实测一览（体验前 → 体验后）", "source": "采集来源：" + source,
        "metric_1_label": "心跳与 HRV", "metric_1": heart_summary, "metric_1_note": heart_note,
        "metric_2_label": "呼吸节律", "metric_2": "未采集", "metric_2_note": "本次记录暂无呼吸数据",
        "metric_3_label": "主观松弛反馈", "metric_3": feedback, "metric_3_note": "体验后用户反馈",
        "trend_chart_label": trend.label,
        "heart_empty": "" if trend.points else "暂无有效心率曲线",
        "trend_label": trend.heading,
        "trend": trend.detail,
        "section_profile": "02 · 顺时五行气机画像与选音解读", "profile_note": profile_note,
        "dominant_label": "此刻主导倾向", "dominant": dominant_label,
        "energy_label": "能量虚实比喻", "energy": ENERGY_METAPHOR.get(energy_key, "未记录"),
        "season_label": "顺时节气加权", "season": " · ".join(value for value in (qi, period) if value != "未记录") or "未记录",
        "reason_label": reason_label, "reason": reason,
        "section_tone": "03 · 专属五音处方", "tone": display, "played": "实际播放：" + playback,
        "sound_element": "对应五音\n" + display, "sound_energy": "调和方向\n" + energy,
        "sound_next": "建议复听\n按个人感受",
        "background": "居家复听：选择舒适的音量与时长。\n背景声：" + BACKGROUND.get(_text(record.get("backgroundKind"), ""), "未记录"),
        "section_tips": "04 · 带回日常的温柔养护",
        "tip_1": "今晚一小口\n按个人习惯饮水。",
        "tip_2": "睡前两分钟\n给自己一点安静的时间。",
        "tip_3": "顺时小提醒\n选择自己舒适的聆听节奏。",
        "closing_label": "致今晚的你 · 身心日签", "closing": "每一次停下来，都值得被看见。",
        "closing_feedback": "体验反馈\n" + feedback,
    }
    appendix = []
    if any(f"Q{i}" in answers for i in range(1, 9)):
        appendix.append(paragraph("附页 · 本次问卷作答", 18, ink, after=160, page_break=True))
        # Keep the full report ID available when the compact header has truncated it.
        appendix.append(paragraph("报告编号：" + identifier, 8, "64748B", after=260))
        for i, (label, options) in enumerate(zip(QUESTION_LABELS, QUESTION_OPTIONS), 1):
            appendix.append(paragraph(f"Q{i} · {label}", 11, ink, after=100))
            appendix.append(paragraph("作答：" + _answer(answers.get(f"Q{i}"), options), 10, "273241", after=410))
        appendix.append(paragraph("问卷仅用于声音匹配，不作为医学或心理诊断量表。", 8, "64748B"))
    return track, values, points, scores, appendix, trend


def fill_report_docx(record: dict) -> bytes:
    track, values, points, scores, appendix, trend = report_content(record)
    edition, colour, _, _ = THEMES[track]
    path = next(WORD_TEMPLATES.glob(edition + "_*.docx"), None)
    if path is None:
        raise ReportExportError("报告 Word 模板缺失")
    font = _font()
    x0, y0, x1, y1 = CHARTS["trend"]
    images = {
        "trend": trend_png(trend, x1 - x0, y1 - y0, _colour(colour)),
        "radar": _radar(scores, font),
        "heart_meter": _heart_meter(points),
    }
    family = os.environ.get("SONGBO_REPORT_FONT_FAMILY", "SimHei")
    return fill_template(path.read_bytes(), track, values, images, appendix, font, family)


def export_word(source: Path, output: Path) -> None:
    engine = os.environ.get("SONGBO_REPORT_OFFICE", "wps" if os.name == "nt" else "libreoffice")
    if engine in ("wps", "word"):
        shell = shutil.which("powershell.exe") or shutil.which("pwsh.exe")
        if not shell:
            raise ReportExportError("未能启动 Word 转换服务")
        command = [shell, "-NoProfile", "-NonInteractive", "-File", str(WPS_SCRIPT), str(source), str(output), engine]
    elif engine == "libreoffice":
        shell = os.environ.get("SONGBO_REPORT_SOFFICE") or shutil.which("soffice")
        if not shell:
            raise ReportExportError("服务器未安装 Word 转换服务")
        profile = (output.parent / "office-profile").as_uri()
        command = [shell, "--headless", f"-env:UserInstallation={profile}", "--convert-to", "pdf",
                   "--outdir", str(output.parent), str(source)]
    else:
        raise ReportExportError("报告转换服务配置不正确")
    try:
        subprocess.run(command, check=True, capture_output=True, timeout=22,
                       creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    except (OSError, subprocess.SubprocessError) as error:
        raise ReportExportError("Word 转 PDF 失败，请稍后重试") from error
    if not output.is_file():
        raise ReportExportError("Word 转换服务未生成 PDF")


def render_report(record: dict) -> bytes:
    if not RENDER_LOCK.acquire(timeout=3):
        raise ReportExportError("正在生成其他报告，请稍后重试")
    try:
        with tempfile.TemporaryDirectory(prefix="songbo-report-") as directory:
            folder = Path(directory)
            source, output = folder / "report.docx", folder / "report.pdf"
            source.write_bytes(fill_report_docx(record))
            export_word(source, output)
            result = output.read_bytes()
            try:
                with fitz.open(stream=result, filetype="pdf") as pdf:
                    expected = 2 if any(f"Q{i}" in _mapping(record.get("questionnaire")) for i in range(1, 9)) else 1
                    if len(pdf) != expected or not pdf[0].get_text().strip():
                        raise ReportExportError("报告页数或内容异常")
            except (ValueError, RuntimeError) as error:
                if isinstance(error, ReportExportError):
                    raise
                raise ReportExportError("转换结果不是有效 PDF") from error
            return result
    finally:
        RENDER_LOCK.release()
