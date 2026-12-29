"""五音 × 生命指标对应关系与低权重指标（呼吸率、血氧）测试。"""

from datetime import datetime

from app.core import metrics as M
from app.core import response_matrix as RM
from app.core import wuyin as W


def test_all_tones_have_response_matrix():
    tones = {r["tone"] for r in RM.all_responses()}
    assert tones == {"jue", "zhi", "gong", "shang", "yu"}
    by_tone = {r["tone"]: r for r in RM.all_responses()}
    assert by_tone["jue"]["element"] == "wood" and by_tone["jue"]["organ"] == "肝"
    assert by_tone["zhi"]["element"] == "fire" and by_tone["zhi"]["organ"] == "心"
    assert by_tone["gong"]["element"] == "earth" and by_tone["gong"]["organ"] == "脾"
    assert by_tone["shang"]["element"] == "metal" and by_tone["shang"]["organ"] == "肺"
    assert by_tone["yu"]["element"] == "water" and by_tone["yu"]["organ"] == "肾"
    for r in by_tone.values():
        assert r["primaryFocus"], "每个五音都要有重点观察指标"
        assert set(r["primaryFocus"]) <= set(RM.VITAL_SIGNS)
        assert r["compliance"], "每条都要写合规边界"
        assert "spo2" in r["focus"] and "br" in r["focus"]


def test_vital_weights_are_normalized_and_low_weight_metrics_are_low():
    w = RM.scoring_weights()
    total = w["total"]
    assert abs(sum(total.values()) - 1.0) < 1e-9
    by = w["byMetric"]
    assert abs(sum(by.values()) - 1.0) < 1e-9
    assert w["lowWeight"] == ["br", "spo2"]
    assert by["br"] < 0.10 and by["spo2"] < 0.10, "呼吸率与血氧应为低权重"
    assert by["rmssd"] > by["br"] and by["hr"] > by["spo2"]
    assert by["br"] == 0.0735 and by["spo2"] == 0.04


def test_report_stats_include_spo2_and_low_weight_fields():
    # 正常范围模拟：HR 74→64，RMSSD 30→54，BR 16→13.4，SpO2 98→98.5，体动 0.42→0.08
    baseline = [{"t": float(i), "hr": 74, "rmssd": 30, "br": 16, "spo2": 98, "motion": 0.42} for i in range(30)]
    play = [
        {"t": 1850.0 + i, "hr": 64, "rmssd": 54, "br": 13.4, "spo2": 98.5, "motion": 0.08}
        for i in range(30)
    ]
    stats = M.compute_report_stats(baseline, play, {"overall": 5}, {"overall": 8})
    assert stats["spo2Before"] == 98.0
    assert stats["spo2After"] == 98.5
    assert stats["spo2Status"]["key"] == "normal"
    assert stats["brBand"]["key"] == "comfort"
    assert 0 <= stats["totalScore"] <= 10
    assert stats["vitalWeights"]["lowWeight"] == ["br", "spo2"]


def test_wuyin_dict_carries_primary_response():
    ans = {"q1": "F", "q2": "D", "q3": "D", "q4": "D", "q5": "D", "q6": "D", "q7": "B", "q8": "A"}
    d = W.score_answers(ans, datetime(2026, 12, 17, 22, 30)).to_dict()
    assert d["primaryResponse"]["tone"] == d["primaryTone"]
    assert d["primaryResponse"]["primaryFocus"]


def test_meta_exposes_matrix_and_low_weight_metrics(client):
    r = client.get("/api/meta")
    assert r.status_code == 200
    body = r.json()
    assert len(body["responseMatrix"]) == 5
    assert {m["key"] for m in body["lowWeightMetrics"]} == {"br", "spo2"}
    assert body["vitalWeights"]["lowWeight"] == ["br", "spo2"]
