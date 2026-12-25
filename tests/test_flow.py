"""完整流程：绑定 → 问卷 → 基线 → 推荐 → 三音轨播放 → 报告。"""

import io

import numpy as np
import pytest
import soundfile as sf

from app.services import audio_lib as A
from app.services.manager import manager

ANS = {"q1": "F", "q2": "D", "q3": "D", "q4": "D", "q5": "D", "q6": "D", "q7": "B", "q8": "A"}
MOOD_B = {"tension": 7, "fatigue": 6, "calm": 4, "sleepiness": 5}
MOOD_A = {"tension": 3, "fatigue": 3, "calm": 8, "sleepiness": 8}


def _wav_bytes(freq: float = 220.0, seconds: float = 0.3) -> bytes:
    sr = 8000
    t = np.arange(int(sr * seconds)) / sr
    data = 0.1 * np.sin(2 * np.pi * freq * t)
    buf = io.BytesIO()
    sf.write(buf, data, sr, format="WAV")
    return buf.getvalue()


def _start(demo: bool = True):
    s = manager.create("测试", demo)
    t = s.created_at
    s.bind_device("BAND-1", now=t)
    s.start_questionnaire(now=t)
    s.submit_questionnaire(ANS, MOOD_B, now=t)
    return s, t


def test_demo_timeline():
    """演示模式：30s 基线、120s 播放（6 阶段压缩）。"""
    s, t = _start(demo=True)
    assert s.state == "baseline"
    s.settle(now=t + 29)
    assert s.state == "baseline", "未满 30s 不进入推荐"
    s.settle(now=t + 30.5)
    assert s.state == "recommend"
    assert s.wuyin is not None
    assert s.wuyin["primaryTone"] in ("jue", "zhi", "gong", "shang", "yu")
    s.start_playback(now=t + 31)
    assert s.state == "playing"
    s.submit_mood_after(MOOD_A, now=t + 40)
    s.settle(now=t + 31 + 121)
    assert s.state == "report"
    r = s.report
    assert r is not None
    assert len(r["curvePoints"]) == 6
    assert 0 <= r["score"] <= 10
    assert r["hrBefore"] > 0 and r["hrAfter"] > 0
    assert r["reportId"].startswith("WY")
    assert r["tips"] and len(r["tips"]) == 3


def test_baseline_180_in_real_mode():
    s, t = _start(demo=False)
    s.settle(now=t + 179)
    assert s.state == "baseline"
    s.settle(now=t + 181)
    assert s.state == "recommend"


def test_questionnaire_validation():
    s, t = _start(demo=True)
    s2 = manager.create("测试2", True)
    s2.bind_device("BAND-2", now=t)
    with pytest.raises(Exception) as ei:
        s2.submit_questionnaire({"q1": "F"}, None, now=t)
    assert "缺少题目" in str(ei.value) or "q2" in str(ei.value)


def test_empty_audio_library_marks_pending():
    s, t = _start(demo=True)
    s.settle(now=t + 31)
    rec = s.recommendation
    assert rec["audioPending"] is True
    assert rec["bowl"] is None


def test_upload_audio_and_recommend(client):
    # 上传一首 羽 音色（与当前推荐主推一致的话优先命中；这里按五音都传）
    for tone, name in [("jue", "角"), ("zhi", "徵"), ("gong", "宫"), ("shang", "商"), ("yu", "羽")]:
        r = client.post(
            "/api/admin/audio",
            files={"file": (f"{name}.wav", _wav_bytes(), "audio/wav")},
            data={
                "role": "bowl",
                "tone": tone,
                "timbre": "deep_low",
                "scene": "sleep",
                "audioId": f"ai_{tone}",
                "title": f"AI {name}",
                "source": "ai",
            },
        )
        assert r.status_code == 200, r.text
    r = client.post(
        "/api/admin/audio",
        files={"file": ("bg.wav", _wav_bytes(440), "audio/wav")},
        data={"role": "bg", "title": "背景风", "audioId": "bg_1"},
    )
    assert r.status_code == 200
    r = client.post(
        "/api/admin/audio",
        files={"file": ("v.wav", _wav_bytes(330), "audio/wav")},
        data={"role": "voice", "stage": "arrive", "title": "进场引导", "audioId": "v_arrive"},
    )
    assert r.status_code == 200

    listed = client.get("/api/admin/audio").json()
    assert listed["count"] == 7

    s, t = _start(demo=True)
    s.settle(now=t + 31)
    rec = s.recommendation
    assert rec["audioPending"] is False
    assert rec["bowl"]["tone"] == s.wuyin["primaryTone"]
    assert rec["background"]["id"] == "bg_1"
    assert rec["voices"]["arrive"]["id"] == "v_arrive"

    # 播放文件可访问
    fid = rec["bowl"]["id"]
    file_resp = client.get(f"/api/audio/{fid}/file")
    assert file_resp.status_code == 200
    assert "audio" in file_resp.headers.get("content-type", "")


def test_api_end_to_end(client):
    r = client.post("/api/sessions", json={"userName": "端到端", "demoMode": True})
    assert r.status_code == 200
    sid = r.json()["id"]
    assert r.json()["state"] == "wait_device"

    r = client.post(f"/api/sessions/{sid}/device", json={"deviceId": "B-9", "source": "band"})
    assert r.json()["state"] == "questionnaire"

    q = client.post(f"/api/sessions/{sid}/questionnaire/start").json()
    assert len(q["questions"]) == 8

    r = client.post(f"/api/sessions/{sid}/questionnaire", json={"answers": ANS, "moodBefore": MOOD_B})
    assert r.json()["state"] == "baseline"

    # 直接跳时间验证状态机（不依赖真实 30 秒等待）
    s = manager.get(sid)
    t = s.baseline_started_at
    s.settle(now=t + 31)
    v = client.get(f"/api/sessions/{sid}").json()
    assert v["state"] == "recommend"
    assert v["wuyin"]["primary"]["track"] in ("舒展", "和光", "归心", "澄怀", "静夜")

    r = client.post(f"/api/sessions/{sid}/playback/start")
    assert r.json()["state"] == "playing"

    s = manager.get(sid)
    s.submit_mood_after(MOOD_A, now=s.playback_started_at + 60)
    s.settle(now=s.playback_started_at + 121)
    rep = client.get(f"/api/sessions/{sid}/report")
    assert rep.status_code == 200
    assert rep.json()["report"]["trackName"]


def test_audio_delete_and_disable(client):
    r = client.post(
        "/api/admin/audio",
        files={"file": ("a.wav", _wav_bytes(), "audio/wav")},
        data={"role": "bowl", "tone": "jue", "audioId": "tmp_jue"},
    )
    assert r.status_code == 200
    r = client.patch("/api/admin/audio/tmp_jue", json={"enabled": False})
    assert r.json()["enabled"] is False
    assert A.list_audio("bowl", enabled_only=True) == []
    r = client.delete("/api/admin/audio/tmp_jue")
    assert r.json()["ok"] is True
    assert client.get("/api/admin/audio").json()["count"] == 0
