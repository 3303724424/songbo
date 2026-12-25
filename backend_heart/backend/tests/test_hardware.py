import asyncio
import time
from dataclasses import replace

import httpx
import pytest

from app.ppg_adapter import PPGPacket, to_frame, device_status
from app.schemas import SessionCreateRequest, SourceMode, SessionState, InterventionAction
from app.session import SessionError
from app.vector import build_vector
from app.config import DEFAULT
from app.baseline import BaselineModel


def packet(ts=None, **kwargs):
    return PPGPacket(ts=time.time() if ts is None else ts, state="ok", hr=72,
        hrv={"rmssd": 40, "window_sec": 60, "beats": 65},
        signal={"quality": 95}, device={"spo2": 98}, **kwargs)


def test_adapter_quality_and_timestamp():
    p = packet(100)
    frame = to_frame(p, now=100)
    assert frame.hrvRmssd == 40 and frame.spo2 == 98
    assert frame.sourceMode is SourceMode.PPG
    p.hrv.window_sec = 15
    assert to_frame(p, now=100).hrvRmssd is None
    with pytest.raises(ValueError):
        to_frame(p, now=110)
    with pytest.raises(ValueError):
        to_frame(p, now=95)
    p.state = "no_signal"
    assert to_frame(p, now=100).heartRateBpm is None


def test_link_connection_is_separate_from_signal_quality(manager):
    weak = packet()
    weak.signal.quality = 44
    manager.ppg_hub.push(to_frame(weak), time.monotonic())
    status = device_status(manager.ppg_hub)
    assert status["connected"] is True
    assert status["signalUsable"] is False
    assert status["hrvReady"] is False
    assert "已连接" in status["message"]


def test_hardware_timeline_prefers_device_heart_rate(manager):
    now = time.time()

    def push(offset, device_hr, *, hrv_ready=True, quality=95):
        p = packet(now + offset / 1000)
        p.device.hr = device_hr
        p.signal.quality = quality
        if not hrv_ready:
            p.hrv.window_sec = 10
        assert manager.ppg_hub.push(to_frame(p), time.monotonic())

    push(0, 84, hrv_ready=False)
    session = manager.create(SessionCreateRequest(sourceMode="ppg", dataMode="real_device", totalSeconds=600))
    session.start()
    session.tick(1)
    assert session.view().heartRateTimeline[-1]["bpm"] == 84
    assert session.view().heartRateTimeline[-1]["bpmSource"] == "device"
    assert session.last_frame.heartRateBpm == 72  # 评估仍使用原心率字段。

    push(1, None)
    session.tick(1)
    assert session.view().heartRateTimeline[-1]["bpm"] == 72
    assert session.view().heartRateTimeline[-1]["bpmSource"] == "ppg_estimate"

    push(2, 0)
    session.tick(1)
    assert session.view().heartRateTimeline[-1]["bpmSource"] == "ppg_estimate"

    push(3, 87, quality=40)
    session.tick(1)
    assert session.view().heartRateTimeline[-1]["bpm"] is None
    assert session.view().liveHeartRateTimeline[-1] == {"at": 4, "bpm": 87, "weakSignal": True}

    p = packet(now + .004)
    p.hrv.window_sec = 10
    assert manager.ppg_hub.push(to_frame(p), time.monotonic())
    session.tick(1)
    assert session.view().heartRateTimeline[-1]["bpm"] is None
    assert session.view().liveHeartRateTimeline[-1] == {"at": 5, "bpm": 72, "weakSignal": False}

    session.tick(1)  # 同一包仍有效，不新造采样点或断点。
    assert session.view().liveHeartRateTimeline[-1]["at"] == 5
    manager.ppg_hub._received_at = time.monotonic() - 10
    session.tick(3)
    assert session.view().liveHeartRateTimeline[-1]["bpm"] is None


def test_hardware_joint_direction_and_quality():
    settings = replace(DEFAULT, required_metrics=("heartRateBpm", "hrvRmssd"),
                       metric_weights=(("heartRateBpm", .7), ("hrvRmssd", .3)))
    frame = to_frame(packet())
    base = BaselineModel(180, 180, {"heartRateBpm": 72, "hrvRmssd": 40},
                         {"heartRateBpm": 3, "hrvRmssd": 5})
    frame.hrvRmssd = 30
    zs = base.zscores(frame)
    assert zs["hrvRmssd"] == 2
    vector = build_vector(zs, settings)
    assert vector.stress == .6
    assert build_vector(zs, settings, quality=.6).confidence < vector.confidence
    assert build_vector(zs, DEFAULT).stress == 0  # 模拟链路未被硬件字段改变。


def test_real_session_baseline_retest_disconnect(manager):
    req = SessionCreateRequest(sourceMode="ppg", dataMode="real_device", totalSeconds=600)
    with pytest.raises(SessionError):
        manager.create(req)
    now = time.time()
    count = 0

    def push(hr=72, hrv=40):
        nonlocal count
        count += 1
        p = packet(now + count / 1000)
        p.hr, p.hrv.rmssd = hr, hrv
        manager.ppg_hub.push(to_frame(p), time.monotonic())

    push()
    s = manager.create(req)
    assert not s.view().dataIsSimulated
    assert s.scenario.key == "steady"
    s.start()
    for _ in range(180):
        push()
        s.tick(1)
    assert s.baseline is not None and "hrvRmssd" in s.baseline.center
    assert s.state is SessionState.RELAXATION_SUGGESTED
    assert s.recommendations.top is not None
    s.intervention(InterventionAction.ACCEPT)
    initial = s.recommendations
    for _ in range(180):
        push(90, 25)
        s.tick(1)
        assert s.recommendations is initial
    assert s.state is SessionState.INTERVENTION_RETESTING
    for _ in range(29):
        push(90, 25)
        s.tick(1)
        assert s.recommendations is initial
    push(90, 25)
    s.tick(1)
    assert s.state is SessionState.INTERVENTION_RUNNING
    assert s.recommendations.target_beat_band == "theta"
    assert s.view().tensionTimeline and s.view().heartRateTimeline
    assert all(p["source"] == "real_device" for p in s.heart_rate_timeline)
    assert s._acquire_frame() is None  # 不重复计同一包。
    manager.ppg_hub._received_at = time.monotonic() - 10
    assert not device_status(manager.ppg_hub)["connected"]
    s.tick(1)
    assert s.heart_rate_timeline[-1]["bpm"] is None
    assert s.state is SessionState.INTERVENTION_RUNNING  # 缺数不打断音频。


def test_ppg_api_contract(manager, monkeypatch):
    from app.api import create_app
    monkeypatch.delenv("SONGBO_PPG_TOKEN", raising=False)

    async def run():
        transport = httpx.ASGITransport(app=create_app(manager), client=("127.0.0.1", 123))
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            body = packet().model_dump()
            response = await client.post("/api/ppg/realtime", json=body)
            assert response.status_code == 200 and response.json()["connected"]
            assert not (await client.post("/api/ppg/realtime", json=body)).json()["accepted"]
            assert (await client.get("/api/devices/ppg")).json()["hrvReady"]
            body["ts"] -= 20
            assert (await client.post("/api/ppg/realtime", json=body)).status_code == 422
            monkeypatch.setenv("SONGBO_PPG_TOKEN", "test-secret")
            assert (await client.post("/api/ppg/realtime", json=body)).status_code == 401
    asyncio.run(run())
