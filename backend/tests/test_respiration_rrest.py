import numpy as np
import pytest
from app.core import respiration_rrest as R
from app.services.session import Session

def waveform(br=15, seconds=60, polarity=1, fm=.05, am=.3, bw=.2, noise=0):
    t=np.arange(int(125*seconds))/125
    f=br/60
    phase=2*np.pi*(1.6*t+fm/(2*np.pi*f)*np.sin(2*np.pi*f*t))
    return 2000+polarity*100*((1+am*np.sin(2*np.pi*f*t))*np.sin(phase)+bw*np.sin(2*np.pi*f*t))+np.random.default_rng(5).normal(0,noise,len(t))

@pytest.mark.parametrize("br",[8,12,15,20,24])
def test_known_rates(br):
    r=R.estimate(waveform(br,noise=1),125)
    assert r["usable"],r
    assert r["br"]==pytest.approx(br,abs=1.5)
    assert len(r["usedChannels"])>=2

def test_inverted_and_weak_fm():
    r=R.estimate(waveform(18,polarity=-1,fm=0),125)
    assert r["usable"] and r["br"]==pytest.approx(18,abs=1.5)
    assert {"AM","BW"} <= set(r["usedChannels"])

def test_refuse_no_respiration_and_short_signal():
    assert R.estimate(waveform(fm=0,am=0,bw=0),125)["br"] is None
    assert R.estimate(np.ones(7500),125)["br"] is None
    assert R.estimate(waveform(seconds=10),125)["reason"]=="insufficient_duration"
    assert R.estimate(np.random.default_rng(4).normal(0,1,7500),125)["br"] is None

def test_real_band_pipeline():
    s=Session(id="rrest-test",user_name="test",demo=False,state="baseline",
              created_at=0,baseline_started_at=0)
    wave=waveform(15)
    for i in range(60):
        m=s.add_band_samples([(v,96.,35.) for v in wave[i*125:(i+1)*125]],125,"ms",now=i+1)
    assert m["hr"]==96 and m["rmssd"]==35
    assert m["br"]==pytest.approx(15,abs=1.5)
    assert m["respiration"]["method"]==R.METHOD
    assert s.baseline_frames[-1]["br"]==pytest.approx(15,abs=1.5)
