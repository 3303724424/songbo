import numpy as np

from app.core.respiration import estimate
from app.services.session import Session


def modulated_ppg(br=15, fs=125, seconds=60):
    t = np.arange(int(fs * seconds)) / fs
    f = br / 60
    phase = 2*np.pi*(1.2*t + 0.05/(2*np.pi*f)*np.sin(2*np.pi*f*t))
    return (1 + 0.3*np.sin(2*np.pi*f*t))*np.sin(phase)


def test_respiratory_modulation():
    result = estimate(modulated_ppg(), 125)
    assert result["usable"]
    assert abs(result["br"] - 15) < 1
    assert set(result["channels"]) == {"FM", "AM"}


def test_unavailable():
    assert estimate(np.ones(125*60), 125)["br"] is None
    assert estimate(modulated_ppg(seconds=10), 125)["reason"] == "insufficient_duration"


def test_ppg_session_exposes_respiration():
    s = Session(id="resp-test", user_name="test", demo=False, state="baseline", created_at=0, baseline_started_at=0)
    m = s.add_ppg(modulated_ppg().tolist(), fs=125)
    assert m["respiration"]["usable"]
    assert abs(m["br"] - 15) < 1
