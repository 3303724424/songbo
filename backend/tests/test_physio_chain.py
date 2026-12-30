"""生理链路：PPG → 心率/HRV → 个人基线 → 生理紧绷度 → 融合 → 选曲修正。

分两层测：算法层（纯函数，合成波形已知真值）与链路层（会话 → 推荐 → 报告）。
"""

from __future__ import annotations

import numpy as np
import pytest

from app.core import phy as PHY
from app.core import ppg as P
from app.core import tension as TX
from app.core import wuyin as W
from app.services.manager import manager

ANS = {"q1": "A", "q2": "D", "q3": "C", "q4": "C", "q5": "A", "q6": "D", "q7": "A", "q8": "B"}


def _trend_wave(sec=182, hr1=88, rm1=18, hr2=78, rm2=28, split=90, fs=125):
    """采集期波形：前 90 秒偏紧，后 90 秒慢慢松下来（真实人坐下就会这样）。"""
    a = P.synth(seconds=split, hr=hr1, rmssd=rm1, fs=fs, seed=101)
    b = P.synth(seconds=sec - split, hr=hr2, rmssd=rm2, fs=fs, seed=202)
    return a + b


# ------------------------------------------------------------------ 算法层 ----
def test_parse_line_and_bad_line():
    ok = P.parse_line("512,72,98")
    assert ok == {"adc": 512.0, "deviceHr": 72.0, "deviceHrv": 98.0}
    assert P.parse_line("512,,97.5")["deviceHrv"] == 97.5
    assert P.parse_line("") == {}
    assert P.parse_line("abc,72,98") == {}


def test_ppg_recovers_heart_rate():
    m = P.metrics(P.synth(seconds=20, hr=72, rmssd=35), fs=125)
    assert m["usable"] is True
    assert m["hr"] == pytest.approx(72, abs=2)
    assert m["quality"] >= 60
    assert m["ibiCount"] >= 15
    assert m["polarity"] == 1
    assert m["note"] == ""


def test_ppg_handles_inverted_signal():
    """吸光度极性与血容量极性反相，算法要能自己认出来。"""
    m = P.metrics([-v for v in P.synth(seconds=20, hr=72, rmssd=35)], fs=125)
    assert m["usable"] is True
    assert m["hr"] == pytest.approx(72, abs=2)
    assert m["polarity"] == -1


def test_ppg_rejects_noise():
    noise = list(np.random.default_rng(3).standard_normal(2500))
    m = P.metrics(noise, fs=125)
    assert m["usable"] is False
    assert "噪声" in m["note"] or "周期" in m["note"]


def test_ppg_needs_8_seconds():
    m = P.metrics(P.synth(seconds=3, hr=72), fs=125)
    assert m["usable"] is False
    assert "采样不足" in m["note"]


def test_hrv_ordering_is_physiological():
    """同心率下 RMSSD 高的那段，算出来的 RMSSD 就该更高（相对比较，不比绝对值）。"""
    calm = P.metrics(P.synth(seconds=30, hr=62, rmssd=60), fs=125)
    tense = P.metrics(P.synth(seconds=30, hr=62, rmssd=10), fs=125)
    assert calm["rmssd"] > tense["rmssd"]


def test_frame_of_only_usable():
    assert P.frame_of({"usable": False}) == {}
    f = P.frame_of(P.metrics(P.synth(seconds=20, hr=72), fs=125))
    assert f["src"] == "ppg" and f["hr"] > 60 and f["rr"]


# ------------------------------------------------------------------ 基线与融合 ----
def _frames(n=40, hr=70.0, rmssd=32.0, src="ppg"):
    """带一点抖动的帧序列：真实设备不会每帧一模一样，MAD 才不会是 0。"""
    return [
        {"t": float(i), "hr": hr + ((i % 5) - 2) * 0.6,
         "rmssd": rmssd + ((i % 7) - 3) * 0.8, "src": src}
        for i in range(n)
    ]


def test_baseline_needs_30_frames():
    short = PHY.baseline_from_frames(_frames(12))
    assert short["ok"] is False and "基线帧" in short["note"]
    full = PHY.baseline_from_frames(_frames(40))
    assert full["ok"] is True
    assert full["hrMedian"] == 70 and full["rmssdMedian"] == 32
    assert full["source"] == "ppg" and full["isReal"] is True


def test_physiology_tension_responds_to_hr_and_hrv():
    base = PHY.baseline_from_frames(_frames(40, hr=70, rmssd=32))
    tense = PHY.tension_from_frames(_frames(20, hr=76, rmssd=28), base)
    calm = PHY.tension_from_frames(_frames(20, hr=64, rmssd=36), base)
    assert tense["ok"] and calm["ok"]
    assert tense["hrZ"] > 0 and tense["hrvZ"] < 0
    assert tense["score"] > 60 > calm["score"]
    assert tense["score"] > calm["score"]


def test_physiology_stays_quiet_when_nothing_changes():
    """与自己刚坐下时一模一样 → 生理项无信息，不参与融合（不能拿 50 分去拽问卷分）。"""
    base = PHY.baseline_from_frames(_frames(40, hr=70, rmssd=32))
    same = PHY.tension_from_frames(_frames(20, hr=70, rmssd=32), base)
    assert same["ok"] is False
    assert "没有明显变化" in same["note"]
    assert PHY.fuse({"score": 70.0}, same)["source"] == "questionnaire"


def test_z_uses_noise_floor_when_baseline_is_flat():
    """基线完全不动时用 4 bpm / 4 ms 的噪声下限当尺度，而不是把 1 bpm 放大成 3σ。"""
    assert PHY.z_of(78, 70, 0.0, 0.0, PHY.HR_Z_FLOOR) == pytest.approx(2.0)
    assert PHY.z_of(71, 70, 0.0, 0.0, PHY.HR_Z_FLOOR) == pytest.approx(0.25)


def test_physiology_needs_live_window_and_baseline():
    base = PHY.baseline_from_frames(_frames(40))
    assert PHY.tension_from_frames(_frames(3, hr=80), base)["ok"] is False
    assert PHY.tension_from_frames(_frames(20, hr=80), None)["ok"] is False


def test_fuse_is_70_30_and_falls_back():
    q = TX.tension_of(ANS, {"tension": 8})
    p = {"ok": True, "score": 40.0, "source": "ppg"}
    fused = PHY.fuse(q, p)
    assert fused["source"] == "fused"
    assert fused["score"] == pytest.approx(0.7 * q["score"] + 0.3 * 40, abs=0.2)
    assert fused["physiologyScore"] == 40
    assert fused["fusion"]["lambda"] == TX.PHYSIO_FUSE_LAMBDA
    # 生理不可用 → 原样退回问卷分，并标记来源
    only_q = PHY.fuse(q, {"ok": False, "score": None})
    assert only_q["source"] == "questionnaire" and only_q["score"] == q["score"]


# ------------------------------------------------------------------ 路由修正 ----
def test_tension_route_three_bands():
    low = W.tension_route("water", "balanced", 40)
    assert low["primaryTone"] == "yu" and low["changed"] is False
    assert low["profile"]["gainDb"] == 0

    mid = W.tension_route("water", "balanced", 60)
    assert mid["primaryTone"] == "yu" and mid["changed"] is False
    assert mid["profile"]["gainDb"] == -3 and mid["profile"]["leadInSeconds"] == 30

    high = W.tension_route("water", "balanced", 90)
    assert high["changed"] is True
    assert high["primaryTone"] == "gong"          # 土克水·定锚
    assert high["rule"] == "土克水·定锚"
    assert high["profile"]["gainDb"] == -6


def test_tension_route_keeps_counter_branch_unchanged():
    """已经是相克分支的，不重复改路由，只降音量。"""
    d = W.tension_route("water", "excess", 90)
    assert d["changed"] is False and d["primaryTone"] == "gong"


# ------------------------------------------------------------------ 链路层 ----
def _session_at_baseline(name="链路"):
    s = manager.create(name, demo=False)
    s.bind_device("PPG-1")
    s.submit_questionnaire(ANS, {"tension": 7})
    return s


def test_session_ppg_builds_baseline_and_fuses_tension():
    s = _session_at_baseline()
    t0 = s.baseline_started_at
    # 180 秒基线：74 bpm / RMSSD 34，看成"静息"；整段波形切片喂，避免相位断裂
    wave = _trend_wave()
    step = 125
    for i in range(0, len(wave), step * 2):      # 每 2 秒一批，够快
        s.add_ppg(wave[i:i + step * 2], fs=125, now=t0 + (i // step) + 2)
    assert s.vitals and s.vitals["usable"] is True
    assert len(s.baseline_frames) >= 30

    s.settle(now=t0 + 181)
    assert s.state == "recommend"
    assert s.phy_baseline["ok"] is True
    assert s.phy_baseline["source"] == "ppg"
    assert s.tension["source"] == "fused"
    assert s.tension["physiologyScore"] is not None
    assert s.recommendation["toneDecision"]["band"] in ("relaxed", "tense", "very_tense")
    assert s.recommendation["playProfile"] is not None
    assert s.wuyin["toneChangedByTension"] in (True, False)


def test_session_demo_frames_do_not_fuse():
    """演示帧标 src=sim，不参与融合，仍以问卷分为准。"""
    s = manager.create("演示", demo=True)
    s.bind_device("X")
    s.submit_questionnaire(ANS, {"tension": 7})
    s.settle(now=s.baseline_started_at + 181)
    assert s.phy_baseline["source"] == "sim"
    assert s.tension["source"] == "questionnaire"


def test_live_tension_during_playback():
    s = _session_at_baseline("实时")
    t0 = s.baseline_started_at
    wave = _trend_wave()
    for i in range(0, len(wave), 250):
        s.add_ppg(wave[i:i + 250], fs=125, now=t0 + (i // 125) + 2)
    s.settle(now=t0 + 181)
    s.start_playback(now=t0 + 182)
    # 播放中继续喂一段"更紧"的波形（心率上去、HRV 下来）
    tight = P.synth(seconds=70, hr=96, rmssd=12, fs=125, seed=9)
    p0 = s.playback_started_at
    for i in range(0, len(tight), 250):
        s.add_ppg(tight[i:i + 250], fs=125, now=p0 + (i // 125) + 2)
    live = s.live_tension(now=p0 + 70)
    assert live is not None and live["source"] == "fused"
    assert live["physiology"]["hrZ"] > 0


def test_api_ppg_endpoints(client):
    # 设备行协议：只进 1 个采样点，应该只缓存、不判读
    v = client.post("/api/sessions", json={"userName": "接口A"}).json()
    sid = v["id"]
    client.post(f"/api/sessions/{sid}/device", json={"deviceId": "PPG-2"})
    client.post(f"/api/sessions/{sid}/questionnaire",
                json={"answers": ANS, "moodBefore": {"tension": 6}})
    r = client.post(f"/api/sessions/{sid}/ppg", json={"line": "512,74,98"}).json()
    assert r["hr"] == 74 and r["deviceHrv"] == 98 and r["rmssd"] is None and r["spo2"] is None

    # 回放：另起一场（避免与上一条 ADC 量纲混在一起），20 秒应能判读
    v2 = client.post("/api/sessions", json={"userName": "接口B"}).json()
    sid2 = v2["id"]
    client.post(f"/api/sessions/{sid2}/device", json={"deviceId": "PPG-3"})
    client.post(f"/api/sessions/{sid2}/questionnaire",
                json={"answers": ANS, "moodBefore": {"tension": 6}})
    r = client.post(f"/api/sessions/{sid2}/ppg/replay",
                    json={"seconds": 20, "hr": 76, "rmssd": 30}).json()
    assert r["ok"] is True
    assert r["vitals"]["hr"] == pytest.approx(76, abs=2)
    assert r["vitals"]["usable"] is True
    assert r["state"] == "baseline"

    g = client.get(f"/api/sessions/{sid2}/vitals").json()
    assert g["vitals"]["usable"] is True
    assert g["phyBaseline"] is None            # 还没到基线结算

    meta = client.get("/api/meta").json()["ppg"]
    assert meta["fs"] == 125.0 and meta["fuseLambda"] == 0.3
    assert meta["endpoints"]["ingest"].startswith("POST")


def test_report_carries_physiology_source(client):
    """完整走一遍：问卷 → 基线 PPG → 推荐 → 播放 → 报告。"""
    from app.core.config import Settings

    s = manager.create("报告", demo=False)
    s.settings = Settings(baseline_seconds=180.0, playback_seconds=125.0)
    s.bind_device("PPG-4")
    s.submit_questionnaire(ANS, {"tension": 8})
    t0 = s.baseline_started_at
    wave = _trend_wave(hr1=84, rm1=20, hr2=74, rm2=30)
    for i in range(0, len(wave), 250):
        s.add_ppg(wave[i:i + 250], fs=125, now=t0 + (i // 125) + 2)
    s.settle(now=t0 + 181)
    assert s.state == "recommend"

    s.start_playback(now=t0 + 182)
    p0 = s.playback_started_at
    calm = P.synth(seconds=120, hr=64, rmssd=45, fs=125, seed=17)
    for i in range(0, len(calm), 250):
        s.add_ppg(calm[i:i + 250], fs=125, now=p0 + (i // 125) + 2)
    s.submit_mood_after({"tension": 3}, now=p0 + 125)
    s.settle(now=p0 + 126)
    assert s.state == "report"

    rep = s.report
    assert rep["tensionSource"] == "fused"
    assert rep["tensionPhysiologyScore"] is not None
    assert rep["tensionAfterSource"] == "fused"
    assert rep["tensionDelta"] < 0            # 体验后心率降、HRV 升 → 紧绷度下降
    assert rep["tensionFusion"]["source"] == "ppg"
