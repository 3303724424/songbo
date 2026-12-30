import time

from app.services import baseline_store


def start_baseline(client, **kwargs):
    sid = client.post("/api/sessions", json=kwargs).json()["id"]
    client.post(f"/api/sessions/{sid}/device", json={"deviceId":"watch-1"})
    response = client.post(f"/api/sessions/{sid}/questionnaire",
                           json={"answers":{"mode":"B","purpose":"focus","feeling":"calm"}})
    assert response.status_code == 200
    return sid


def test_device_and_activity(client):
    sid = start_baseline(client)
    now = time.time()
    frame = {"deviceId":"watch-1", "timestamp":now, "hr":72,
             "rmssd":0.032, "rmssdUnit":"s", "br":0.25, "brUnit":"Hz"}
    assert client.post(f"/api/sessions/{sid}/device-data", json=frame).status_code == 200
    assert client.post(f"/api/sessions/{sid}/device-data", json=frame).status_code == 400
    assert client.post(f"/api/sessions/{sid}/device-data", json=frame | {"deviceId":"other"}).status_code == 409
    response = client.post(f"/api/sessions/{sid}/activity",
                           json={"counts":[0,0,0,2,2], "threshold":1})
    assert response.json()["stillnessPct"] == 60
    assert client.get(f"/api/sessions/{sid}/activity").json()["stillnessPct"] == 60
    assert client.get(f"/api/sessions/{sid}/vitals").json()["activity"]["motion"] == 0.4


def test_baseline_opt_in(tmp_path, monkeypatch, client):
    monkeypatch.setattr(baseline_store, "DATA_DIR", tmp_path / "baseline")
    assert client.post("/api/sessions", json={"rememberBaseline":True}).status_code == 422
    baseline_store.save("test-user", {"source":"watch","provisional":False,
                                    "values":{"hr":70,"rmssd":30,"br":15}})
    assert baseline_store.load("test-user")["hr"] == 70
    sid = start_baseline(client, userId="test-user", rememberBaseline=True)
    from app.services.manager import manager
    assert manager.get(sid).historical_baseline["rmssd"] == 30
    sid2 = start_baseline(client, userId="test-user", rememberBaseline=False)
    assert not manager.get(sid2).historical_baseline
