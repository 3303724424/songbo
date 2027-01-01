import numpy as np
import pytest

from app.core.activity import from_acceleration, from_counts


def test_counts_threshold():
    r = from_counts([0, 1, 2, 3, 4, 5], 2)
    assert r["usable"] and r["motion"] == 0.5
    assert r["stillnessPct"] == 50


def test_acceleration():
    x = np.zeros((50 * 10, 3))
    x[:, 2] = 1
    assert from_acceleration(x, 50)["stillnessPct"] == 100
    x[:250, 2] = 1.2
    r = from_acceleration(x, 50)
    assert r["usable"] and r["stillnessPct"] == 50


def test_missing_and_invalid():
    assert not from_counts([0, 1], 1)["usable"]
    assert not from_counts([float("nan")] * 10, 1)["usable"]
    with pytest.raises(ValueError):
        from_acceleration([[1, 2]], 50)


def test_activity_endpoint(client):
    session = client.post("/api/sessions", json={}).json()
    response = client.post(f"/api/sessions/{session['id']}/activity",
                           json={"counts": [0, 0, 0, 3, 3], "threshold": 1})
    assert response.status_code == 200
    assert response.json()["stillnessPct"] == 60
    assert client.post(f"/api/sessions/{session['id']}/activity", json={}).status_code == 422
