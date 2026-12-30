import json
from app.core import phy as PHY
from app.services.session import Session
from app.services import manager as MG


def sample_session():
    s=Session(id="tension-trend-test",user_name="test",demo=False,state="playing",created_at=1000,
              playback_started_at=1000,device={"source":"ble"})
    s.phy_baseline=PHY.baseline_from_frames([{"hr":70,"rmssd":50,"src":"band","t":i} for i in range(60)])
    s.tension_questionnaire={"score":60}
    s.tension={"score":60,"source":"questionnaire"}
    return s


def test_trend_fixed_ticks_gap_and_no_future_data():
    s=sample_session()
    for t in range(1,26):
        s.add_frame({"hr":90,"rmssd":20,"src":"band"},now=1000+t)
    assert [p["t"] for p in s.tension_trend]==[0,5,10,15,20,25]
    assert s.tension_trend[0]["status"]=="baseline"
    assert s.tension_trend[1]["score"] is None
    assert s.tension_trend[2]["source"]=="fused"
    assert s.tension_trend[2]["score"]>60
    s._record_tension_trend(1040)
    assert all(p["score"] is None for p in s.tension_trend[-3:])
    # No duplicate ticks with repeated polls.
    s._record_tension_trend(1040)
    assert len(s.tension_trend)==9
    s.add_frame({"hr":70,"rmssd":50,"src":"band"},now=1046)
    assert s.tension_trend[-1]["t"]==45 and s.tension_trend[-1]["score"] is None


def test_no_change_label_and_invalid_frames_not_scored():
    s=sample_session()
    for t in range(1,16):
        s.add_frame({"hr":70,"rmssd":50,"src":"band"},now=1000+t)
    assert s.tension_trend[-1]["source"]=="questionnaire_no_change"
    assert s.tension_trend[-1]["score"]==60
    assert s.tension_trend[-1]["physiologyScore"] is None
    for t in range(16,26):
        s.add_frame({"hr":70,"rmssd":None,"src":"band"},now=1000+t)
    assert s.tension_trend[-1]["score"] is None


def test_report_and_auto_persistence(monkeypatch,tmp_path):
    s=sample_session()
    for t in range(1,16):
        s.add_frame({"hr":90,"rmssd":20,"src":"band"},now=1000+t)
    # Build the actual report with its existing recommendation machinery.
    s._finish_playback(1020)
    assert s.state=="report"
    assert s.report["tensionTrend"]==s.tension_trend
    saved=json.loads((MG.SESS_DIR / f"{s.id}.json").read_text(encoding="utf-8"))
    assert saved["state"]=="report"
    assert saved["tensionTrend"]==s.report["tensionTrend"]==saved["report"]["tensionTrend"]
