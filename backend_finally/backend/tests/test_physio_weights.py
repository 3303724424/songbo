"""生理指标 → 五行权重 → 五音推荐（问卷 + 生理调节权重 + 六气/时段）测试。"""

from __future__ import annotations

from datetime import datetime

import pytest

from app.core import phy as PHY
from app.core import ppg as P
from app.core import wuyin as W
from app.services import session as SS
from app.services.manager import manager

ANS = {"q1": "B", "q2": "D", "q3": "D", "q4": "B", "q5": "B", "q6": "B", "q7": "B", "q8": "A"}
WHEN = datetime(2026, 12, 17, 3, 0)          # 终之气（水）+ 夜间藏精（水）


def _frames(n=40, *, hr=70.0, rmssd=32.0, br=14.0, motion=0.12,
            src="ppg", start=0.0):
    """带轻微抖动的帧序列（真实设备不会每帧一模一样，MAD 才不为 0）。"""
    out = []
    for i in range(n):
        j = (i % 5) - 2
        out.append({
            "t": float(start + i),
            "hr": round(hr + j * 0.6, 1),
            "rmssd": round(rmssd - j * 0.8, 1),
            "br": round(br + j * 0.3, 1),
            "motion": round(max(0.0, min(1.0, motion + j * 0.002)), 3),
            "src": src,
        })
    return out


# ------------------------------------------------------------------ 权重算法 ----
def test_weighting_tense_and_calm_directions():
    base = PHY.baseline_from_frames(_frames(40))
    assert base["ok"] is True and base["brMedian"] == pytest.approx(14.0, abs=0.3)

    tense = PHY.physio_weighting(_frames(20, hr=79, rmssd=23, br=19, motion=0.5), base)
    assert tense["applied"] is True and tense["source"] == "ppg"
    s = tense["signals"]
    assert s["hr"] > 0 and s["hrv"] > 0 and s["br"] > 0 and s["still"] > 0
    w = tense["weights"]
    assert w["fire"] > 1.2 and w["fire"] == max(w.values())      # 心率偏快 → 火最受抬高
    assert w["wood"] > 1.0 and w["metal"] > 1.0 and w["water"] > 1.0
    assert w["earth"] < w["fire"]
    assert all(0.75 <= v <= 1.35 for v in w.values())

    calm = PHY.physio_weighting(_frames(20, hr=63, rmssd=41, br=12, motion=0.04), base)
    assert calm["applied"] is True
    assert all(v < 0 for v in calm["signals"].values())
    wc = calm["weights"]
    assert wc["fire"] < 1.0 and wc["wood"] < 1.0 and wc["metal"] < 1.0
    assert all(0.75 <= v <= 1.35 for v in wc.values())


def test_weighting_flat_returns_identity():
    base = PHY.baseline_from_frames(_frames(40))
    same = PHY.physio_weighting(_frames(20), base)
    assert same["applied"] is False
    assert all(v == 1.0 for v in same["weights"].values())
    assert "没有明显偏离" in same["note"]


def test_weighting_sim_frames_do_not_apply_but_band_does():
    sim_base = PHY.baseline_from_frames(_frames(40, src="sim"))
    sim = PHY.physio_weighting(_frames(20, hr=80, rmssd=22, src="sim"), sim_base)
    assert sim["applied"] is False and all(v == 1.0 for v in sim["weights"].values())
    assert "模拟帧" in sim["note"]

    band_base = PHY.baseline_from_frames(_frames(40, src="band"))
    band = PHY.physio_weighting(_frames(20, hr=80, rmssd=22, src="band"), band_base)
    assert band["applied"] is True and band["source"] == "band"


def test_weighting_needs_baseline_and_window():
    base = PHY.baseline_from_frames(_frames(40))
    assert PHY.physio_weighting(_frames(20, hr=80), {"ok": False})["applied"] is False
    short = PHY.physio_weighting(_frames(3, hr=80), base)
    assert short["applied"] is False and "当前窗口" in short["note"]


def test_weighting_is_clamped_to_range():
    base = PHY.baseline_from_frames(_frames(40))
    extreme = PHY.physio_weighting(_frames(20, hr=100, rmssd=10, br=30, motion=0.9), base)
    assert extreme["applied"] is True
    w = extreme["weights"]
    assert w["fire"] == 1.35
    assert all(0.75 <= v <= 1.35 for v in w.values())


# ------------------------------------------------------------------ 加权计分 ----
def test_score_answers_without_physio_is_unchanged():
    r = W.score_answers(ANS, WHEN)
    d = r.to_dict()
    assert d["physioApplied"] is False
    assert all(v == 1.0 for v in d["physioWeights"].values())
    assert d["dominant"] == "wood"                  # 木火并列 → 非助眠/专注顺取木
    assert d["primaryTone"] == "jue"
    assert d["scores"]["wood"] == 4.0 and d["scores"]["fire"] == 4.0


def test_score_answers_physio_weights_can_flip_dominant_and_tone():
    physio = {
        "applied": True, "source": "ppg",
        "weights": {"wood": 1.05, "fire": 1.25, "earth": 1.0, "metal": 1.0, "water": 1.1},
        "signals": {"hr": 0.8, "hrv": 0.6, "br": 0.0, "still": 0.0},
        "deviations": {"stillPct": 88.0},
        "note": "test",
    }
    d = W.score_answers(ANS, WHEN, physio=physio).to_dict()
    assert d["physioApplied"] is True
    assert d["dominant"] == "fire"
    assert d["primaryTone"] == "zhi"                # 火·平缓 → 徵音
    assert d["dominantWithoutPhysio"] == "wood"
    assert d["dominantChangedByPhysio"] is True
    assert d["primaryTone"] != W.score_answers(ANS, WHEN).primary_tone
    # Final(E) = Base(E) × w(E) + 六气 + 时段
    assert d["weightedScores"]["fire"] == pytest.approx(4.0 * 1.25, abs=1e-3)
    assert d["scores"]["fire"] == pytest.approx(4.0 * 1.25, abs=1e-3)
    assert d["scores"]["water"] == pytest.approx(2.0 * 1.1 + 0.8 + 0.3, abs=1e-3)
    assert "生理权重" in d["physioSummary"]


def test_score_answers_clamps_physio_weights():
    physio = {"applied": True, "weights": {"wood": 1.0, "fire": 99.0, "earth": 1.0,
                                           "metal": 1.0, "water": 1.0}}
    d = W.score_answers(ANS, WHEN, physio=physio).to_dict()
    assert d["physioWeights"]["fire"] == W.PHYSIO_WEIGHT_MAX
    assert d["weightedScores"]["fire"] == pytest.approx(4.0 * W.PHYSIO_WEIGHT_MAX, abs=1e-3)


# ------------------------------------------------------------------ 会话链路 ----
def test_session_ppg_physio_weights_participate_in_tone_recommendation():
    """真实 PPG 帧：基线前段 88 bpm / RMSSD 18 → 后段 78 / 28（越坐越松）。"""
    s = manager.create("权重链路", demo=False)
    s.bind_device("PPG-W")
    s.submit_questionnaire({"q1": "A", "q2": "D", "q3": "C", "q4": "C",
                            "q5": "A", "q6": "D", "q7": "A", "q8": "B"},
                           {"tension": 7})
    t0 = s.baseline_started_at
    wave = (P.synth(seconds=90, hr=88, rmssd=18, fs=125, seed=101)
            + P.synth(seconds=92, hr=78, rmssd=28, fs=125, seed=202))
    for i in range(0, len(wave), 250):
        s.add_ppg(wave[i:i + 250], fs=125, now=t0 + (i // 125) + 2)
    s.settle(now=t0 + 181)

    assert s.state == "recommend"
    assert s.physio_weighting["applied"] is True
    assert s.physio_weighting["source"] == "ppg"
    assert s.wuyin["physioApplied"] is True
    w = s.wuyin["physioWeights"]
    assert w["wood"] < 1.0 and w["fire"] < 1.0     # 心率降、RMSSD 升 → 权重整体回落
    assert all(0.75 <= v <= 1.35 for v in w.values())
    assert s.wuyin["physioSummary"].startswith("生理权重")
    # 主推音按加权后的主导五行走；紧绷度只定播放参数，不再换音
    dec = s.recommendation["toneDecision"]
    assert dec["primaryTone"] == s.wuyin["primaryTone"]
    assert dec["toneSource"] == "questionnaire+physio+sixqi"
    assert s.recommendation["audio"] is not None
    log = (SS.SESS_DIR / f"{s.id}.jsonl").read_text(encoding="utf-8")
    assert "baseline_completed" in log and "physioWeights" in log


def test_session_demo_sim_frames_keep_weights_neutral():
    s = manager.create("演示权重", demo=True)
    s.bind_device("X")
    s.submit_questionnaire(ANS, {"tension": 7})
    s.settle(now=s.baseline_started_at + 31)
    assert s.physio_weighting["applied"] is False
    assert s.wuyin["physioApplied"] is False
    assert all(v == 1.0 for v in s.wuyin["physioWeights"].values())
    assert s.recommendation["toneDecision"]["toneSource"] == "questionnaire+sixqi"


def test_session_band_frames_breathing_rate_boosts_metal_weight():
    """手环帧（src=band）带呼吸率：呼吸率 14 → 20 次/分，金（肺）权重被抬高。"""
    s = manager.create("手环呼吸率", demo=False)
    s.bind_device("BAND-W")
    s.submit_questionnaire(ANS, {"tension": 5})
    t0 = s.baseline_started_at
    for i in range(180):
        br = 14.0 if i < 120 else 20.0
        s.add_frame({"hr": 70 + ((i % 5) - 2) * 0.6,
                     "rmssd": 32 - ((i % 5) - 2) * 0.8,
                     "br": br + ((i % 3) - 1) * 0.2,
                     "motion": 0.12, "src": "band"}, now=t0 + i)
    s.settle(now=t0 + 181)
    assert s.state == "recommend"
    pw = s.physio_weighting
    assert pw["applied"] is True and pw["source"] == "band"
    assert pw["signals"]["br"] > 0.8
    assert s.wuyin["physioWeights"]["metal"] == pytest.approx(1.0 + 0.35 * 0.7 * pw["signals"]["br"],
                                                              abs=1e-2)
    assert s.wuyin["physioWeights"]["metal"] > 1.15
    assert s.wuyin["physioApplied"] is True


def test_custom_library_src_is_treated_as_real():
    """后续接新 SDK / 算法库：自定义 src 直接参与，不需要改白名单；只有 sim 被排除。"""
    assert PHY.is_real_source("sim") is False and PHY.is_real_source("") is False
    assert PHY.is_real_source("BLE") is True and PHY.is_real_source("cheez-sdk") is True
    base = PHY.baseline_from_frames(_frames(40, src="cheez-sdk"))
    assert base["isReal"] is True and base["source"] == "cheez-sdk"
    w = PHY.physio_weighting(_frames(20, hr=80, rmssd=22, src="BLE"), base)
    assert w["applied"] is True and w["source"] == "BLE"
    t = PHY.tension_from_frames(_frames(20, hr=80, rmssd=22, src="BLE"), base)
    assert t["isReal"] is True


def test_meta_exposes_physio_weight_spec(client):
    body = client.get("/api/meta").json()
    spec = body["physioWeights"]
    assert spec["lambda"] == PHY.PHYSIO_WEIGHT_LAMBDA
    assert spec["range"] == [W.PHYSIO_WEIGHT_MIN, W.PHYSIO_WEIGHT_MAX]
    assert spec["loadings"]["fire"]["hr"] == 0.6
    assert spec["loadings"]["metal"]["br"] == 0.7
    assert spec["signals"] == ["hr", "hrv", "br", "still"]
    assert spec["sourceSim"] == ["sim"] and "sourceRule" in spec
    assert body["ruleSpec"]["scoring"]["physioWeightRange"] == [0.75, 1.35]
    assert "physioWeight" in body["ruleSpec"]["scoring"]["formula"]