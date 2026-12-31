"""Verify the mini program contract using the ccy session engine."""
from contextlib import closing
import os
import time

from fastapi.testclient import TestClient


ANSWERS = dict(zip((f"Q{i}" for i in range(1, 9)), "FBCCDEBB"))


def test_questionnaire_audio_session_and_report(tmp_path):
    from app.miniprogram import create_app
    from app.services.manager import SessionManager
    from backend_heart.backend.app.records_db import SQLiteRecordRepository

    now = [time.time()]
    repository = SQLiteRecordRepository(tmp_path / "records.sqlite")
    with closing(TestClient(create_app(SessionManager(), repository, lambda: now[0]))) as client:
        assert client.get("/api/health").json()["algorithm"] == "ccy"
        recommendation = client.post("/api/questionnaire-plan", json=ANSWERS).json()
        assert recommendation["source"] == "ccy"
        assert recommendation["schemaVersion"] == "4.1.0"
        assert max(recommendation["baseScores"].values()) > 6.1
        assert client.get(f"/api/audio/{recommendation['audioId']}/mobile",
                          headers={"Range": "bytes=0-11"}).status_code == 206

        created = client.post("/api/sessions", json={"questionnaire": ANSWERS, "totalSeconds": 240})
        assert created.status_code == 200, created.text
        path = f"/api/sessions/{created.json()['id']}"
        assert client.post(path + "/start").json()["state"] == "baseline_collecting"
        now[0] += 181
        baseline = client.get(path).json()
        assert baseline["state"] == "relaxation_suggested"
        assert baseline["heartRateTimeline"]
        assert baseline["fiveTonePlan"]["source"] == "ccy"
        assert client.post(path + "/intervention", json={"action": "accept"}).json()["state"] == "intervention_running"
        now[0] += 20
        paused = client.post(path + "/intervention", json={"action": "pause"}).json()
        now[0] += 30
        assert client.get(path).json()["clock"] == paused["clock"]
        resumed = client.post(path + "/intervention", json={"action": "resume"}).json()
        assert resumed["interventionElapsed"] == 20
        now[0] += 10
        final = client.post(path + "/intervention", json={"action": "stop"}).json()
        assert final["state"] == "post_session"
        assert final["interventionElapsed"] == 30
        assert client.post(path + "/close").json()["state"] == "ended"

        record = {"id": "ccy-test", "at": int(now[0] * 1000), "durationSeconds": final["clock"],
                  "dataMode": final["dataMode"], "fiveTonePlan": final["fiveTonePlan"], "questionnaire": ANSWERS,
                  "heartRateTimeline": final["heartRateTimeline"], "timeline": final["tensionTimeline"]}
        if os.environ.get("SONGBO_TEST_WORD_EXPORT") == "1":
            import pymupdf
            pdf = client.post("/api/reports/pdf", json=record)
            assert pdf.status_code == 200, pdf.text
            with pymupdf.open(stream=pdf.content, filetype="pdf") as document:
                body = "".join(document[0].get_text().split())
                assert "综合适配分" in body and "主观松弛反馈" in body and "静卧" not in body


def test_real_ppg_enters_ccy_baseline_without_filling_missed_frames(tmp_path):
    from app.miniprogram import create_app
    from app.services.manager import SessionManager
    from backend_heart.backend.app.records_db import SQLiteRecordRepository

    now = [time.time()]
    repository = SQLiteRecordRepository(tmp_path / "records.sqlite")
    with closing(TestClient(create_app(SessionManager(), repository, lambda: now[0]))) as client:
        request = {"dataMode": "real_device", "questionnaire": ANSWERS}
        assert client.post("/api/sessions", json=request).status_code == 409
        frame = {"state": "ok", "hr": 74, "signal": {"quality": 93},
                 "hrv": {"rmssd": 34, "window_sec": 60, "beats": 40}, "ts": time.time()}
        assert client.post("/api/ppg/realtime", json=frame).json()["signalUsable"]
        created = client.post("/api/sessions", json=request)
        assert created.status_code == 200, created.text
        path = f"/api/sessions/{created.json()['id']}"
        client.post(path + "/start")
        frame["ts"] = time.time()
        assert client.post("/api/ppg/realtime", json=frame).json()["accepted"]
        now[0] += 181
        status = client.get(path).json()
        assert status["heartRateTimeline"] == [{"at": 0, "bpm": 74}]
        assert status["state"] == "baseline_collecting"
