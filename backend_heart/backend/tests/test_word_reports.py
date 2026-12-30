"""Integration verification of the real Word -> PDF renderer for every edition."""
import os
from pathlib import Path
from datetime import datetime

import pymupdf as fitz
import pytest

from app.report_word import render_report, report_content
from app.report_trend import representative_points
from app.report_word_layout import CHARTS, LABELS, METRIC_BARS, METRIC_CARDS, THEMES, fields
from app.five_tone import score


def _colour_at(page, x, y):
    pixmap = page.get_pixmap(matrix=fitz.Matrix(4, 4), clip=fitz.Rect(x, y, x + .25, y + .25))
    return pixmap.pixel(0, 0)


def test_trend_uses_the_same_series_for_curve_and_explanation():
    record = {
        "dataMode": "simulated_device",
        "heartRateTimeline": [{"at": 0, "bpm": 67}, {"at": 60, "bpm": 120}],
        "timeline": [{"at": 60, "tension": 10}, {"at": 0, "tension": 0}],
    }
    _, values, _, _, _, trend = report_content(record)
    assert trend.points == [(0, 0), (60, 10)]
    assert "紧绷程度" in trend.label and "上升 10.0 分" in values["trend_label"]
    assert "模拟数据" in values["trend"] and "深度安宁" not in values["trend"]
    record["timeline"] = []
    _, values, _, _, _, trend = report_content(record)
    assert trend.points == [(0, 67), (60, 120)]
    assert "心率趋势" in trend.label and "120" in values["trend"]
    assert "暂无紧绷曲线" in values["trend"]
    record["dataMode"] = "questionnaire"
    _, values, _, _, _, trend = report_content(record)
    assert not trend.points and "暂无有效心率曲线" in values["heart_empty"]


def test_trend_windows_keep_actual_endpoints_and_do_not_exceed_observed_values():
    series = [(i * 2, 2 if i < 4 else 8) for i in range(15)]
    summary = representative_points(series)
    assert len(summary) <= 6 and summary[0] == series[0] and summary[-1] == series[-1]
    assert all(2 <= value <= 8 for _, value in summary)
    assert [time for time, _ in summary] == sorted({time for time, _ in summary})


def test_profile_uses_only_saved_questionnaire_scores_and_preserves_old_reports():
    answers = dict(zip([f"Q{i}" for i in range(1, 9)], "FBCCDEBB"))
    plan = score(answers, datetime(2026, 12, 17, 22))
    record = {"fiveTonePlan": plan, "questionnaire": answers}
    track, values, _, scores, _, _ = report_content(record)
    assert track == "03_yu"
    assert scores.base == (2, 3, 3, 4, 5)
    assert scores.weighted == (2, 3, 3, 4, 6.1)
    assert values["dominant"] == "水 · 静夜（6.1）"
    assert "夜间" in values["season"]
    assert "安稳助眠" in values["reason"] and "羽音《静夜》" in values["reason_label"]
    assert "（+0.8）" in values["profile_note"] and "（+0.3）" in values["profile_note"]

    del plan["baseScores"]
    _, values, _, scores, _, _ = report_content(record)
    assert not scores.base and scores.weighted == (2, 3, 3, 4, 6.1)
    plan["scores"]["wood"] = None
    _, values, _, scores, _, _ = report_content(record)
    assert not scores.weighted and "未保存完整" in values["profile_note"]


@pytest.mark.parametrize("track", list(THEMES))
@pytest.mark.parametrize("with_device", [True, False])
def test_word_report_fields_and_charts_stay_inside_template(track, with_device, tmp_path):
    if os.environ.get("SONGBO_TEST_WORD_EXPORT") != "1":
        pytest.skip("Set SONGBO_TEST_WORD_EXPORT=1 on a machine with a configured Word converter")

    mode = "simulated_device" if with_device else "questionnaire"
    record = {
        "id": "BOUND-" + track,
        "name": "测试用户姓名称字较长检查自动缩短保持完整框线",
        "at": 1797426360000,
        "durationSeconds": 3540,
        "dataMode": mode,
        "backgroundKind": "mixed",
        "fiveTonePlan": {
            "trackId": track,
            "timeElement": "fire",
            "sixQi": "终之气 · 太阳寒水",
            "dominantElement": "wood",
            "energyState": "balanced",
            "baseScores": dict(wood=5, fire=0, earth=4.2, metal=5, water=0.9),
            "scores": dict(wood=6.1, fire=0, earth=4.2, metal=5.3, water=0.9),
        },
        "questionnaire": dict(zip([f"Q{i}" for i in range(1, 9)], "DABCDBCB")),
        "feedback": "更放松一些" if with_device else "",
        "playedAudioHistory": [{"title": "较长的实际播放标题用于验证两行换行与省略显示" * 4}],
        # Out-of-order values at the allowed range boundaries.
        "heartRateTimeline": [{"at": 100, "bpm": 240}, {"at": 0, "bpm": 25}, {"at": 50, "bpm": 70}],
        "timeline": [{"at": 0, "tension": 8}, {"at": 100, "tension": 4}],
    }
    result = render_report(record)
    edition = THEMES[track][0]
    with fitz.open(stream=result, filetype="pdf") as pdf:
        assert len(pdf) == 2
        page = pdf[0]
        assert abs(page.rect.height - 842) < 1 and abs(page.rect.width - 595) < 1
        assert "本次问卷作答" in pdf[1].get_text()
        assert record["id"] in pdf[1].get_text()
        body = page.get_text()
        assert "{{" not in body and "2026-12-17 22:15" not in body and "第 25 分钟" not in body
        assert ("25→240" in "".join(body.split())) == with_device
        assert ("暂无有效心率曲线" in body) != with_device
        assert ("模拟手环演示" in body) == with_device
        assert ("未填写" in body) != with_device
        compact = "".join(body.split())
        assert "静卧" not in compact
        for rect, title in zip(METRIC_CARDS, ("心跳与HRV", "呼吸节律", "主观松弛反馈"), strict=True):
            assert title in "".join(page.get_text(clip=fitz.Rect(rect)).split())
        assert "为什么为你推荐" + THEMES[track][3] in compact
        assert "你选择了「舒缓身心」，问卷画像以木为主" in compact
        assert "太阳寒水·上午" in compact
        if with_device:
            assert "紧绷程度趋势" in compact
            assert "紧绷程度较首次下降4.0分" in compact
            assert "首次8.0，末次4.0分" in compact
        else:
            assert "采集到有效序列后可查看趋势" in compact

        boxes = {k: fitz.Rect(v.rect) for k, v in fields(track).items()}
        top, bottom, *_ = LABELS[edition]
        for key, word in (("goal", "舒缓身心"), ("six_qi", "太阳寒水"), ("period", "上午")):
            matches = page.search_for(word, clip=fitz.Rect(160, top - 1, 416, bottom + 1))
            assert len(matches) == 1 and boxes[key].contains(matches[0]), (track, key, matches)
            # The text is horizontally centered on the corresponding coloured pill.
            if key != "goal" and key != "six_qi":
                assert abs((matches[0].x0 + matches[0].x1 - boxes[key].x0 - boxes[key].x1) / 2) < 2

        # Every runtime text span must fit in a declared text field.
        for block in page.get_text("dict")["blocks"]:
            for line in block.get("lines", ()):
                for span in line["spans"]:
                    rect = fitz.Rect(span["bbox"])
                    assert any((box + (-.6, -.6, .6, .6)).contains(rect) for box in boxes.values()), (
                        edition, span["text"], tuple(rect))
        image_rects = [fitz.Rect(img["bbox"]) for img in page.get_image_info()]
        for rect in CHARTS.values():
            box = fitz.Rect(rect)
            assert any(max(abs(a - b) for a, b in zip(box, im)) < .9 for im in image_rects), (
                edition, tuple(box), image_rects)
        assert len(image_rects) == 1 + len(CHARTS)
        for i, (left, top, right, bottom) in enumerate(METRIC_BARS):
            x, y = (left + right) / 2, (top + bottom) / 2
            bar = _colour_at(page, x, y)
            card = _colour_at(page, x, top - 2)
            assert sum(card) - sum(bar) > 30, (edition, i, "progress track is missing")
            red_fill = bar[0] > bar[1] + 50
            assert red_fill == (i == 0 and with_device), (edition, i, "wrong progress fill", bar)
        for left_card, right_card in zip(METRIC_CARDS, METRIC_CARDS[1:]):
            gap_center = (left_card[2] + right_card[0]) / 2
            # Office may compress the background image during PDF export.
            assert min(_colour_at(page, gap_center, 255)) >= 250, (edition, "cards overlap")

        output = Path(os.environ["SONGBO_TEST_REPORT_OUT"]) if os.environ.get("SONGBO_TEST_REPORT_OUT") else tmp_path
        output.mkdir(parents=True, exist_ok=True)
        stem = f"{edition}-{mode}"
        (output / f"{stem}.pdf").write_bytes(result)
        page.get_pixmap().save(output / f"{stem}.png")
