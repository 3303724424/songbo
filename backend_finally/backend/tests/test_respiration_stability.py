import numpy as np
import pytest
from app.core import respiration_stability as S
from app.services.session import Session

WAVE = list(2000+100*np.sin(np.arange(7500)*2*np.pi*1.6/125))

def fake(monkeypatch, values):
    calls=[]
    seq=iter(values)
    def estimate(samples, fs):
        v=next(seq)
        calls.append(v)
        return dict(br=v,usable=v is not None,reason="insufficient_agreement" if v is None else "",
                    method=S.R.METHOD,channels={},usedChannels=[],windowSeconds=60)
    monkeypatch.setattr(S.R,"estimate",estimate)
    return calls

def test_confirmation_cadence_and_median(monkeypatch):
    calls=fake(monkeypatch,[8.8,15.,15.2,14.8])
    tracker=S.RespirationStability()
    assert tracker.update(WAVE,125,0)["br"] is None
    for t in range(1,5):
        assert tracker.update(WAVE,125,t)["br"] is None
    assert len(calls)==1
    assert tracker.update(WAVE,125,5)["reason"]=="awaiting_confirmation"
    assert tracker.update(WAVE,125,10)["br"]==pytest.approx(15.1)
    assert tracker.update(WAVE,125,15)["br"]==15.0
    assert len(calls)==4

def test_history_not_scoring_and_expires(monkeypatch):
    fake(monkeypatch,[15.,15.,None,None,None])
    tr=S.RespirationStability()
    tr.update(WAVE,125,0)
    assert tr.update(WAVE,125,5)["br"]==15
    lost=tr.update(WAVE,125,10)
    assert lost["br"] is None and not lost["usable"]
    assert lost["displayBr"]==15 and lost["displayStatus"]=="historical"
    assert tr.update(WAVE,125,15)["displayBr"]==15
    assert tr.update(WAVE,125,16)["displayBr"] is None
    assert tr.update(WAVE,125,20)["displayStatus"]=="unavailable"

def test_flat_signal_immediately_invalidates_and_reset(monkeypatch):
    fake(monkeypatch,[12.,12.])
    tr=S.RespirationStability()
    tr.update(WAVE,125,0)
    assert tr.update(WAVE,125,5)["br"]==12
    bad=tr.update(WAVE[:-250]+[0]*250,125,6)
    assert bad["br"] is None and bad["displayStatus"]=="historical"
    assert tr.update(WAVE,125,7,rate_ok=False)["displayBr"] is None

def test_session_never_scores_history(monkeypatch):
    fake(monkeypatch,[15.,15.,None])
    s=Session(id="stability",user_name="test",demo=False,state="baseline",created_at=0,baseline_started_at=0)
    for i in range(40):
        batch=WAVE[i*125:(i+1)*125]
        v=s.add_band_samples([(x,75,40) for x in batch],125,"ms",now=i+1)
    assert v["respiration"]["displayStatus"]=="historical"
    assert v["respiration"]["displayBr"]==15
    assert v["br"] is None
    assert s.baseline_frames[-1]["br"] is None
    assert any(f["br"]==15 for f in s.baseline_frames[:-1])
