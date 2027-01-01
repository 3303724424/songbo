import pytest

from app.services.ble import parse_record, Receiver
from app.services.manager import manager
from app.core.metrics import compute_report_stats
from app.core.ppg import pulse_hrv, synth


def test_parse_three_fields():
    assert parse_record("1234,75,35\r\n") == (1234., 75., 35.)
    assert parse_record("1234,0,0") == (1234., None, None)
    assert parse_record("1234,75,NaN") == (1234., 75., None)
    assert parse_record("1234,75,") == (1234., 75., None)
    for line in ("hello", "12,3", "1,2,3,4", "NaN,75,30"):
        with pytest.raises(ValueError):
            parse_record(line)


def test_real_ble_never_uses_simulated_frames():
    s = manager.create(demo=True)
    t = s.created_at
    s.bind_device("CC:00:09:13:07:27", "ble", now=t)
    s.submit_questionnaire({"mode": "B", "purpose": "sleep", "feeling": "calm"}, now=t)
    s.settle(t + 31)
    assert s.state == "baseline" and not s.baseline_frames
    wave = synth(60, hr=75, rmssd=40, fs=125)
    for index in range(60):
        rows = [(v+2000., 75., 35.) for v in wave[index*125:(index+1)*125]]
        s.add_band_samples(rows, 125, "ms", now=t+32+index)
    assert len(s.baseline_frames) >= 45
    assert all(f["src"] == "band" and f["spo2"] is None and f["motion"] is None for f in s.baseline_frames)
    assert s.vitals["deviceHrv"] == 35 and s.vitals["hrvSource"] == "device_hrv"
    assert s.vitals["rmssd"] == 35
    assert s.vitals["ppgHrv"]["rmssd"] == pytest.approx(33, abs=8)
    assert all(f["rmssd"] != 100 for f in s.baseline_frames)
    s.settle(t+92)
    assert s.state == "recommend"


def test_real_report_does_not_invent_missing_metrics():
    frame = {"hr": 72., "rmssd": 35., "src": "band"}
    r = compute_report_stats([frame], [frame], strict_measured=True)
    assert r["hrBefore"] == 72.
    assert r["spo2Before"] is None and r["stillPct"] is None and r["brAfter"] is None
    assert r["totalScore"] is None and r["curvePoints"] == []


def test_notification_to_session(monkeypatch):
    from app.services import ble

    class FakeConnection:
        def __init__(self, _stop, _update, _characteristic, callback):
            self.callback = callback

        def __enter__(self):
            self.callback("test-notify", b"1000,72,38\n1001,73,39\n")
            return self

        def __exit__(self, *_args):
            pass

    monkeypatch.setattr(ble, "NativeConnection", FakeConnection)
    s = manager.create(demo=True)
    r = Receiver()
    original = s.add_band_samples

    def received(*a, **kw):
        result = original(*a, **kw)
        r.stop.set()
        return result

    monkeypatch.setattr(s, "add_band_samples", received)
    r.start(s, None, "ms", None, "packet")
    r.thread.join(5)
    assert not r.thread.is_alive()
    assert s.real_band and s.state == "questionnaire"
    assert r.snapshot()["packets"] == 2
    assert s.vitals["hr"] == 72.5 and s.vitals["deviceHrv"] == 38.5
    assert s.vitals["rmssd"] == 38.5
    assert s.vitals["spo2"] is None


def test_ble_api_status_and_disconnect(monkeypatch):
    from app.api import routes
    from app.api.schemas import BleConnectIn
    from app.services import ble

    class FakeConnection:
        def __init__(self, _stop, _update, _characteristic, callback):
            self.callback = callback
        def __enter__(self):
            self.callback("test-notify", b"1000,72,")
            self.callback("test-notify", b"38\n1001,73,39\n")
            return self
        def __exit__(self, *_args):
            pass

    monkeypatch.setattr(ble, "NativeConnection", FakeConnection)
    r = Receiver()
    monkeypatch.setattr(routes, "receiver", r)
    s = manager.create(demo=True)
    routes.ble_connect(s.id, BleConnectIn(fs=None, hrvUnit="ms"))
    import time
    deadline = time.monotonic() + 3
    while (not s.real_band or s.vitals is None) and time.monotonic() < deadline:
        time.sleep(.05)
    assert routes.ble_status(s.id)["packets"] == 2
    assert s.real_band
    assert s.vitals["hr"] == 72.5 and s.vitals["deviceHrv"] == 38.5
    assert s.vitals["rmssd"] == 38.5
    assert routes.ble_disconnect(s.id)["ok"]
    r.thread.join(3)
    assert routes.ble_status(s.id)["state"] == "disconnected"


def test_ppg_rmssd_known_pulse_intervals():
    import numpy as np
    fs = 125
    t = np.arange(60 * fs) / fs
    beats = np.cumsum(np.tile([.78, .82], 40))
    # Known alternating 780/820 ms IBI: theoretical RMSSD = 40 ms.
    wave = 2500 + 10*np.sin(2*np.pi*.15*t)
    for beat in beats:
        wave += 150*np.exp(-.5*((t-beat)/.08)**2)
    result = pulse_hrv(wave, fs)
    assert result["usable"], result
    assert result["rmssd"] == pytest.approx(40, abs=5)
    assert result["hr"] == pytest.approx(75, abs=3)
    assert pulse_hrv(wave[:1250], fs)["rmssd"] is None
    assert pulse_hrv(np.full(5000, 2500.), fs)["rmssd"] is None


def test_rate_mismatch_and_firmware_placeholder():
    s = manager.create(demo=True)
    t = s.created_at
    s.bind_device("CC:00:09:13:07:27", "ble", now=t)
    s.submit_questionnaire({"mode": "B", "purpose": "sleep", "feeling": "calm"}, now=t)
    # 60 Hz received while configured for 125 Hz; do not invent pulse intervals.
    wave = synth(40, fs=60)
    for i in range(40):
        s.add_band_samples([(v, 75, 100) for v in wave[i*60:(i+1)*60]],
                           125, "ms", now=t+i+1)
    assert s.vitals["observedFs"] == 60
    assert s.vitals["rmssd"] is None and not s.baseline_frames


def test_device_hrv_is_primary_and_default_100_is_excluded():
    s = manager.create(demo=False)
    v = s.add_band_samples([(2000, 75, 28), (2001, 75, 30)], 125, "ms")
    assert v["rmssd"] == 29 and v["hrvSource"] == "device_hrv"
    assert v["ppgHrv"]["rmssd"] is None
    v = s.add_band_samples([(2000, 75, 100)] * 125, 125, "ms")
    assert v["deviceHrv"] == 100 and v["rmssd"] is None and not v["usable"]
    v = s.add_band_samples([(2000, 75, .035)], 125, "s")
    assert v["rmssd"] == pytest.approx(35)
    v = s.add_band_samples([(2000, 75, 35)], 125, "unknown")
    assert v["rmssd"] is None
