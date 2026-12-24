"""紧绷程度算法（app/core/tension.py）单测。

覆盖：三路证据合成、并列方向取均值、缺自评、作答趋同、四档单调、
类型判定、置信度、生理融合预留接口、wuyin 旧名字转发、/api/meta 口径。
"""

from __future__ import annotations

from datetime import datetime

import pytest

from app.core import tension as TX
from app.core import wuyin as W

# 木偏胜 + 正盛 + 高自评：典型"偏紧"
T_ANS = {"q1": "A", "q2": "E", "q3": "C", "q4": "C", "q5": "A", "q6": "B", "q7": "A", "q8": "B"}
# 五维全等 + 平缓 + 低自评：典型"放松"
FLAT = {"q1": "B", "q2": "C", "q3": "C", "q4": "C", "q5": "C", "q6": "C", "q7": "B", "q8": "A"}


def test_high_case_scores_tense_and_reports_breakdown():
    r = TX.tension_of(T_ANS, {"tension": 8})
    assert 70 <= r["score"] <= 100
    assert r["levelZh"] in ("偏紧", "紧张")
    assert r["dominantZh"] == "木"
    assert r["energy"] == "excess"
    comps = r["components"]
    assert comps["energy"] == pytest.approx(0.40 * 0.90 * 100, abs=0.05)
    assert comps["self"] == pytest.approx(0.25 * ((8 - 1) / 9) * 100, abs=0.05)
    assert r["score"] == pytest.approx(sum(comps.values()), abs=0.6)
    assert r["formula"] and r["source"] == "questionnaire"


def test_flat_answers_zero_dominance_and_low_confidence():
    r = TX.tension_of(FLAT, {"tension": 2})
    assert r["detail"]["gap"] == 0
    assert r["components"]["dominance"] == 0
    assert any("趋同" in n for n in r["notes"])
    assert r["confidence"] < 0.5 and r["confidenceLabel"] == "低"
    assert r["levelZh"] == "放松"


def test_tied_top_elements_use_mean_direction_weight():
    # 木水并列 4 分（Q2=D, Q6=D）
    ans = {"q1": "D", "q2": "D", "q3": "C", "q4": "C", "q5": "B", "q6": "D", "q7": "B", "q8": "C"}
    r = TX.tension_of(ans, {"tension": 5})
    assert set(r["topElements"]) == {"木", "水"}
    expect = (TX.TENSION_DIRECTION["wood"] + TX.TENSION_DIRECTION["water"]) / 2
    assert r["detail"]["directionWeight"] == pytest.approx(round(expect, 3), abs=1e-3)
    # 并列时方向权重必然低于单一木驱动
    assert r["detail"]["directionWeight"] < TX.TENSION_DIRECTION["wood"]
    assert any("并列" in n for n in r["notes"])
    assert r["confidenceLabel"] == "中"


def test_missing_self_rating_defaults_to_neutral():
    r = TX.tension_of(T_ANS, None)
    assert r["detail"]["selfTension"] is None
    assert r["selfScore"] == 50
    assert any("未提交" in n for n in r["notes"])
    assert r["fullness"] == 0.6


def test_levels_are_monotonic():
    lows = TX.tension_of(FLAT, {"tension": 1})["score"]
    mids = TX.tension_of(T_ANS, {"tension": 5})["score"]
    highs = TX.tension_of(T_ANS, {"tension": 10})["score"]
    assert lows < mids < highs
    for s, zh in ((10, "放松"), (40, "平和"), (60, "偏紧"), (90, "紧张")):
        assert TX.tension_level_of(s)["levelZh"] == zh


def test_energy_low_reduces_tension_vs_excess():
    ans_excess = dict(T_ANS, q7="A")
    ans_low = dict(T_ANS, q7="C")
    a = TX.tension_of(ans_excess, {"tension": 6})["score"]
    b = TX.tension_of(ans_low, {"tension": 6})["score"]
    assert a - b == pytest.approx((0.40 * (0.90 - 0.25)) * 100, abs=0.2)


def test_type_combines_element_and_energy():
    r = TX.tension_of(T_ANS, {"tension": 8})
    assert r["typeZh"] == "木郁·偏亢"
    assert "郁滞" in r["typeDesc"]
    low = TX.tension_of(dict(T_ANS, q7="C"), {"tension": 3})
    assert low["typeZh"].endswith("偏虚")


def test_self_gap_warning():
    r = TX.tension_of(FLAT, {"tension": 9})
    assert abs(r["selfGap"]) >= 25
    assert any("复核" in n for n in r["notes"])
    assert r["confidence"] < 0.75


def test_physiology_tension_and_fusion():
    # HRV 低于基线、心率高于基线 → 生理侧偏紧
    assert TX.physiology_tension(hr_z=1.0, hrv_z=-1.0) > 50
    assert TX.physiology_tension(hr_z=-1.0, hrv_z=1.0) < 50
    assert TX.physiology_tension(0, 0) == 50
    fused = TX.fuse_physiology(80, 40, lam=0.3)
    assert fused == pytest.approx(0.7 * 80 + 0.3 * 40, abs=0.05)
    # 越界输入被截断
    assert 0 <= TX.physiology_tension(9, -9) <= 100


def test_wuyin_reexports_tension_for_backward_compat():
    assert W.tension_of is TX.tension_of
    assert W.TENSION_WEIGHTS is TX.TENSION_WEIGHTS
    with pytest.raises(AttributeError):
        _ = W.totally_unrelated_name


def test_meta_exposes_tension_spec(client):
    d = client.get("/api/meta").json()["tension"]
    assert d["weights"] == TX.TENSION_WEIGHTS
    assert len(d["levels"]) == 4
    assert {t["label"] for t in d["types"]} == {"木郁", "火亢", "土结", "金收", "水恐"}
    assert d["confidence"]["high"] == 0.75
    assert "Q1 场景" in d["excluded"] and "六气主气" in d["excluded"]
    assert d["doc"] == "docs/紧绷程度算法说明.md"


def test_session_and_report_carry_type_and_confidence(client):
    from app.services.manager import manager

    v = client.post("/api/sessions", json={"userName": "测试", "demoMode": True}).json()
    sid = v["id"]
    client.post(f"/api/sessions/{sid}/device", json={"deviceId": "T-1"})
    client.post(f"/api/sessions/{sid}/questionnaire/start")
    v = client.post(f"/api/sessions/{sid}/questionnaire",
                    json={"answers": T_ANS, "moodBefore": {"tension": 8}}).json()
    assert v["tension"]["typeZh"].startswith("木郁")
    assert v["tension"]["confidenceLabel"] in ("高", "中", "低")

    s = manager.get(sid)
    s.settle(now=s.baseline_started_at + 31)
    client.post(f"/api/sessions/{sid}/playback/start")
    client.post(f"/api/sessions/{sid}/mood/after", json={"mood": {"tension": 3}})
    s.settle(now=s.playback_started_at + 121)

    rep = client.get(f"/api/sessions/{sid}/report").json()["report"]
    assert rep["tensionType"].startswith("木郁")
    assert rep["tensionTypeDesc"]
    assert rep["tensionConfidenceLabel"] in ("高", "中", "低")
    assert isinstance(rep["tensionNotes"], list)
    assert rep["tensionDelta"] < 0


def test_when_argument_does_not_change_score():
    """六气与时段只影响五音路由，不进入紧绷度。"""
    t1 = datetime(2026, 1, 5, 22, 30)
    t2 = datetime(2026, 7, 5, 9, 30)
    a = TX.tension_of(T_ANS, {"tension": 7}, when=t1)
    b = TX.tension_of(T_ANS, {"tension": 7}, when=t2)
    assert a["score"] == b["score"]
    assert W.score_answers(T_ANS, t1).scores != W.score_answers(T_ANS, t2).scores