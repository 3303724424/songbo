import csv
import io
import json
from app.services import manager as MG
from app.services.manager import manager
from app.services import recording as R


def read(s, kind):
    with R.path(MG.SESS_DIR, s.id, kind).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_complete_raw_beyond_rolling_buffer_and_missing_values(client):
    s = manager.create()
    start = s.created_at
    s.bind_device("device", "ble", now=start)
    s.submit_questionnaire({"mode":"B","purpose":"focus","feeling":"calm"}, now=start)
    # 61s raw input in batches, without requiring any respiratory signal.
    for i in range(61):
        s.add_band_samples([(1000 + i*125 + j, 72, 100 if i == 0 else 35)
                            for j in range(125)], 125, "ms", now=start+i+1)
    raw = read(s, "raw")
    assert len(raw) == 61 * 125
    assert len(s.ppg_samples) == 60 * 125
    assert float(raw[0]["adc"]) == 1000
    assert float(raw[0]["device_hrv"]) == 100
    assert raw[-1]["source"] == "ble" and raw[-1]["fs_hz"] == "125"
    vitals = read(s, "vitals")
    assert len(vitals) == 61 and vitals[0]["rmssd"] == "" and vitals[0]["br"] == ""
    frames = read(s, "frames")
    assert len(frames) == 60 and all(f["recordingSource"] == "ble" for f in frames)
    s._checkpoint(force=True)
    snap = json.loads((MG.SESS_DIR / f"{s.id}.json").read_text(encoding="utf-8"))
    assert len(snap["baselineFrames"]) == 60 and snap["state"] == "baseline"
    # Downloads remain accessible after losing the in-memory session.
    manager._sessions.pop(s.id)
    response = client.get(f"/api/sessions/{s.id}/recordings/raw")
    assert response.status_code == 200
    assert len(list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))) == len(raw)
    assert client.get(f"/api/sessions/{s.id}/recordings").json()["recordings"][0]["available"]


def test_trend_and_replay_source_and_historical_export(client):
    s = manager.create()
    t = s.created_at
    s.state = "playing"
    s.playback_started_at = t
    s.tension = {"score": 40, "source": "questionnaire"}
    s.add_frame({"hr": 75, "rmssd": 30, "br": 12, "src": "band"}, now=t+5)
    s._record_tension_trend(t+15)
    assert [int(row["t"]) for row in read(s, "tension")] == [0, 5, 10, 15]
    assert [row["score"] for row in read(s, "tension")][1:] == ["", "", ""]
    s.add_ppg([1., 2., 1.], fs=125, now=t+16, recording_source="ppg_replay")
    assert read(s, "raw")[0]["source"] == "ppg_replay"
    # Historical frames without newly introduced CSV can still be exported.
    old = "abcdef123456"
    (MG.SESS_DIR / f"{old}.json").write_text(json.dumps({
        "baselineStartedAt": 1000, "baselineFrames":[{"t": 1, "hr": 70, "src":"band"}]
    }), encoding="utf-8")
    r = client.get(f"/api/sessions/{old}/recordings/frames")
    assert r.status_code == 200
    data = list(csv.DictReader(io.StringIO(r.content.decode("utf-8-sig"))))
    assert data[0]["at"] == "1001" and data[0]["hr"] == "70"
    assert client.get(f"/api/sessions/{old}/recordings/raw").status_code == 404
    assert client.get(f"/api/sessions/{old}/recordings/invalid").status_code == 404

def test_periodic_checkpoint_and_write_error_does_not_stop_analysis(monkeypatch):
    s = manager.create()
    t = s.created_at
    s.bind_device("device", "ble", now=t)
    s.submit_questionnaire({"mode":"B","purpose":"focus","feeling":"calm"}, now=t)
    s._last_checkpoint = 0
    s.add_band_samples([(1000, 72, 35)], 125, "ms", now=t+1)
    saved = json.loads((MG.SESS_DIR / f"{s.id}.json").read_text(encoding="utf-8"))
    assert saved["baselineFrames"][0]["hr"] == 72
    original = R.append
    def fail_raw(root, sid, kind, rows):
        if kind == "raw":
            raise OSError("test disk failure")
        return original(root, sid, kind, rows)
    monkeypatch.setattr(R, "append", fail_raw)
    result = s.add_band_samples([(1001, 73, 36)], 125, "ms", now=t+2)
    assert result["hr"] == 73
    assert "test disk failure" in s.recording_error
    assert len(read(s, "frames")) == 2


def test_ble_disconnect_drains_trailing_raw(monkeypatch):
    from app.services import ble
    class FakeConnection:
        def __init__(self, stop, update, characteristic, callback):
            self.callback = callback
        def __enter__(self):
            self.callback("test-notify", b"1000,72,35\n")
            return self
        def __exit__(self, *args):
            self.callback("test-notify", b"1001,73,36\n")
    monkeypatch.setattr(ble, "NativeConnection", FakeConnection)
    s = manager.create()
    receiver = ble.Receiver()
    original = s.add_band_samples
    def stop_after_batch(*args, **kwargs):
        result = original(*args, **kwargs)
        receiver.stop.set()
        return result
    monkeypatch.setattr(s, "add_band_samples", stop_after_batch)
    receiver.start(s, 125, "ms", None, "line")
    receiver.thread.join(5)
    assert not receiver.thread.is_alive()
    assert [float(row["adc"]) for row in read(s, "raw")] == [1000, 1001]
