from datetime import datetime

from app.core.weighted_score import score, recommendation


def test_report_example_a():
    ans = dict(q1="F", q2="D", q3="D", q4="B", q5="B", q6="C", q7="A", q8="A")
    d = score(ans, datetime(2026, 12, 29, 21, 40), [dict(hr=88, rmssd=20, br=18)])
    assert d["scores"] == dict(earth=54.3, metal=40.3, wood=62.75, fire=1.9, water=87.3)
    assert d["ranked"][:2] == ["water", "wood"]


def test_mode_b_missing_hrv():
    d = score(dict(mode="B", purpose="focus", feeling="confused"),
              datetime(2026, 10, 15, 16), [dict(hr=74, br=18)])
    assert d["weights"]["hr"] == .27
    assert d["weights"]["rmssd"] == 0
    assert d["ranked"][:2] == ["earth", "metal"]
    assert recommendation(dict(mode="B", purpose="focus", feeling="confused"),
                          datetime(2026, 10, 15, 16), [dict(hr=74, br=18)])["primaryTone"] == "gong"


def test_history_and_age():
    from app.core.weighted_score import classify
    t = datetime(2026, 6, 1, 10)
    assert classify(dict(hr=80, rmssd=20, br=17), t, "relax", 55,
                    dict(hr=70, rmssd=30, br=15)) == dict(hr="hr_fast", rmssd="rmssd_low", br="br_fast")
    assert classify(dict(rmssd=20), t, "relax", 55)["rmssd"] == "rmssd_normal"

def test_report_example_b_and_degradation():
    answers = dict(mode="B", purpose="focus", feeling="confused")
    t = datetime(2026, 10, 15, 16)
    full = score(answers, t, [dict(hr=74, rmssd=22, br=18, spo2=98)])
    assert full["scores"] == dict(earth=75.7, metal=72.2, wood=52.75, fire=34.35, water=52.95)
    missing = score(answers, t, [dict(hr=74, br=18)])
    assert missing["scores"] == dict(earth=73.9, metal=72.8, wood=52.75, fire=39.75, water=48.75)
    assert missing["perTone"]["gong"]["total"] == 73.9


def test_boundaries_and_safety():
    from app.core.weighted_score import classify
    t = datetime(2026, 1, 1, 12)
    assert classify(dict(hr=77, rmssd=17, br=17), t, "relax", history=dict(hr=70, rmssd=20, br=15)) == dict(
        hr="hr_normal", rmssd="rmssd_low", br="br_fast")
    frames = [dict(t=i, hr=111, rmssd=30, br=29, spo2=93, src="band") for i in range(35)]
    result = score(dict(mode="B", purpose="relax", feeling="tense"), t, frames)
    assert set(result["safetyFlags"]) == {"hr", "br", "spo2"}
    assert result["provisional"]
    assert "spo2" not in result["effectiveWeights"]


def test_spec_contract(client):
    spec = client.get("/api/meta").json()["weightedScoring"]
    assert abs(sum(spec["modeA"]["weights"].values()) - 1) < 1e-8
    assert abs(sum(spec["modeB"]["weights"].values()) - 1) < 1e-8
    assert len(spec["physiologyTable"]) == 10
    assert spec["safety"]["spo2Weight"] == 0

def test_all_quick_choices_use_only_two_inputs():
    from app.core.weighted_score import PURPOSE, FEELING
    t = datetime(2026, 10, 15, 16)
    for purpose, p in PURPOSE.items():
        for feeling, f in FEELING.items():
            d = score(dict(mode="B", purpose=purpose, feeling=feeling), t, [dict(hr=74)])
            assert d["rawTables"]["purpose"] == dict(zip(("earth","metal","wood","fire","water"), p))
            assert d["rawTables"]["feeling"] == dict(zip(("earth","metal","wood","fire","water"), f))
            assert "questionnaire" not in d["rawTables"]


def test_quick_flow(client):
    sid = client.post("/api/sessions", json={"demoMode": True}).json()["id"]
    assert client.post(f"/api/sessions/{sid}/device", json={"deviceId": "test"}).status_code == 200
    start = client.post(f"/api/sessions/{sid}/questionnaire/start").json()
    assert len(start["quickChoices"]["purpose"]) == 5
    assert len(start["quickChoices"]["feeling"]) == 6
    bad = client.post(f"/api/sessions/{sid}/questionnaire",
                      json={"answers": {"mode":"B", "purpose":"focus"}})
    assert bad.status_code == 400
    response = client.post(f"/api/sessions/{sid}/questionnaire",
                           json={"answers":{"mode":"B","purpose":"focus","feeling":"confused"}})
    assert response.status_code == 200
    assert response.json()["state"] == "baseline"
