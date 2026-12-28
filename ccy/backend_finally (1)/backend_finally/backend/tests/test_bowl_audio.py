"""颂钵音频接口：模拟音合成、provider 契约、回落、Range、会话与报告接线。"""

import wave

import numpy as np
import pytest

from app.core import bowl_synth as S
from app.services import audio_lib as A
from app.services import bowl_audio as B
from app.services.manager import manager

ANS = {"q1": "F", "q2": "D", "q3": "D", "q4": "D", "q5": "D", "q6": "D", "q7": "B", "q8": "A"}
MOOD_B = {"tension": 7, "fatigue": 6, "calm": 4, "sleepiness": 5}
MOOD_A = {"tension": 3, "fatigue": 3, "calm": 8, "sleepiness": 8}


@pytest.fixture(autouse=True)
def mock_dir(tmp_path, monkeypatch):
    """模拟音频落到 tmp，不污染真实 data/。"""
    monkeypatch.setattr(B, "MOCK_DIR", tmp_path / "mock_bowl")
    monkeypatch.delenv(B.POLICY_ENV, raising=False)
    yield


def _to_recommend(demo: bool = True):
    s = manager.create("音频测试", demo)
    t = s.created_at
    s.bind_device("BAND-A", now=t)
    s.start_questionnaire(now=t)
    s.submit_questionnaire(ANS, MOOD_B, now=t)
    s.settle(now=t + (30.5 if demo else 180.5))
    assert s.state == "recommend"
    return s, t


# --------------------------------------------------------------- 合成 ------
def test_mock_wav_header(tmp_path):
    path = B.mock_file("mock-jue", seconds=6)
    assert path.is_file() and path.stat().st_size > 10000
    with wave.open(str(path), "rb") as wf:
        assert wf.getnchannels() == 1
        assert wf.getsampwidth() == 2
        assert wf.getframerate() == S.SAMPLE_RATE
        assert abs(wf.getnframes() / S.SAMPLE_RATE - 6) < 0.05
    assert abs(S.duration_of(path) - 6) < 0.05


def test_mock_reuse_cache(tmp_path):
    p1 = B.mock_file("mock-yu", seconds=6)
    mtime = p1.stat().st_mtime_ns
    p2 = B.mock_file("mock-yu", seconds=6)
    assert p1 == p2 and p2.stat().st_mtime_ns == mtime, "同参数应复用缓存，不重复合成"


def test_render_shape_and_peak():
    y = S.render("gong", seconds=5)
    assert y.dtype == np.float32 and y.ndim == 1
    assert abs(float(np.abs(y).max()) - S.PEAK) < 0.02
    assert abs(float(y[0])) < 1e-3, "起点必须接近 0，否则循环会爆音"


def test_render_deterministic_and_tones_differ():
    a = S.render("jue", seconds=5)
    b = S.render("jue", seconds=5)
    c = S.render("yu", seconds=5)
    assert np.array_equal(a, b)
    assert float(np.abs(a - c).max()) > 0.1, "不同五音应有不同基频"


def test_pitch_matches_tone_table():
    """50–320 Hz 内的频谱主峰应落在该音基频上（±2%）。"""
    for tone, meta in S.TONE_META.items():
        y = S.render(tone, seconds=5)
        seg = y[int(0.05 * S.SAMPLE_RATE):int(1.0 * S.SAMPLE_RATE)]
        spec = np.abs(np.fft.rfft(seg * np.hanning(len(seg))))
        freqs = np.fft.rfftfreq(len(seg), 1 / S.SAMPLE_RATE)
        band = (freqs > 50) & (freqs < 320)
        peak = float(freqs[band][np.argmax(spec[band])])
        assert abs(peak - meta["pitch"]) / meta["pitch"] < 0.02, f"{tone} 基频偏离：{peak:.1f} Hz"


# ------------------------------------------------------------- provider ----
def test_policy_env_and_default(monkeypatch):
    assert B.policy() == "auto"
    monkeypatch.setenv(B.POLICY_ENV, "MOCK")
    assert B.policy() == "mock"
    monkeypatch.setenv(B.POLICY_ENV, "nonsense")
    assert B.policy() == "auto"


def test_resolve_mock_default(monkeypatch):
    track = B.resolve("jue", gain_db=-3, lead_in=30)
    assert track["provider"] == "mock"
    assert track["policy"] == "auto"
    assert track["trackId"] == "mock-jue"
    assert track["url"] == "/api/bowl/audio/mock-jue"
    assert track["placeholder"] is True and track["fallback"] is False
    assert track["gainDb"] == -3.0 and track["leadInSeconds"] == 30
    for key in B.CONTRACT_FIELDS:
        assert key in track, f"契约字段缺 {key}"


def test_resolve_library_falls_back(monkeypatch):
    monkeypatch.setenv(B.POLICY_ENV, "library")
    track = B.resolve("shang")
    assert track["provider"] == "mock"
    assert track["fallback"] is True
    assert "暂用模拟钵音" in track["note"]


def test_resolve_uses_real_file(monkeypatch, tmp_path):
    A.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    real = A.UPLOAD_DIR / "real_jue.wav"
    S.write_wav(real, "jue", seconds=6)
    item = {"id": "real_jue_1", "title": "真实·舒展", "tone": "jue", "file": "real_jue.wav",
            "role": "bowl", "duration": 6.0}
    monkeypatch.setattr(A, "list_audio", lambda role=None, enabled_only=True: [item])
    monkeypatch.setenv(B.POLICY_ENV, "library")
    track = B.resolve("jue")
    assert track["provider"] == "library"
    assert track["url"] == "/api/audio/real_jue_1/file"
    assert track["placeholder"] is False and track["fallback"] is False
    assert track["durationSeconds"] == 6.0


def test_catalog_five_tones():
    cat = B.catalog()
    assert [t["tone"] for t in cat["tones"]] == list(S.TONES)
    assert cat["sampleRate"] == S.SAMPLE_RATE
    for t in cat["tones"]:
        assert t["preview"]["url"].startswith("/api/")
        assert t["preview"]["tone"] == t["tone"]


# ------------------------------------------------------------------ API ----
def test_api_bowl_file_full(client):
    r = client.get("/api/bowl/audio/mock-zhi", params={"seconds": 6})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("audio/wav")
    assert r.headers["accept-ranges"] == "bytes"
    assert len(r.content) > 10000


def test_api_bowl_file_range(client):
    full = client.get("/api/bowl/audio/mock-zhi", params={"seconds": 6})
    r = client.get("/api/bowl/audio/mock-zhi", params={"seconds": 6},
                   headers={"Range": "bytes=0-99"})
    assert r.status_code == 206
    assert len(r.content) == 100
    assert r.headers["content-range"] == f"bytes 0-99/{len(full.content)}"
    tail = client.get("/api/bowl/audio/mock-zhi", params={"seconds": 6},
                      headers={"Range": "bytes=-16"})
    assert tail.status_code == 206 and len(tail.content) == 16


def test_api_bowl_file_404(client):
    assert client.get("/api/bowl/audio/mock-bad").status_code == 404
    assert client.get("/api/bowl/audio/nope").status_code == 404


def test_api_bowl_catalog_and_meta(client):
    cat = client.get("/api/bowl/catalog").json()
    assert len(cat["tones"]) == 5
    meta = client.get("/api/meta").json()
    assert meta["bowlAudio"]["policy"] in B.POLICIES
    assert "mock" in meta["bowlAudio"]["policies"]
    assert meta["bowlAudio"]["endpoints"]["file"].startswith("GET /api/bowl/audio")


def test_api_trial_has_mock_when_library_empty(client):
    """试听态与播放态同口径：只回当前一首（不带曲名/五音/音色），总数另给。"""
    s = manager.create("试听", True)
    s.bind_device("BAND-T", now=s.created_at)
    data = client.post(f"/api/sessions/{s.id}/questionnaire/start").json()
    trial = data["trial"]
    assert trial["total"] == 5 and set(trial["track"]) == {"id", "url", "durationSeconds", "mock"}
    assert trial["track"]["id"].startswith("mock-")
    # 试听地址本身必须能出声
    r = client.get(trial["track"]["url"], params={"seconds": 6})
    assert r.status_code == 200 and len(r.content) > 10000
    # 切换后仍是当前一首，且换到别的音
    nxt = client.post(f"/api/sessions/{s.id}/bowl/next").json()
    assert nxt["state"] == "questionnaire"
    assert set(nxt["track"]) == {"id", "url", "durationSeconds"}
    assert nxt["track"]["id"] != trial["track"]["id"]
    # 带会话查询与试听同口径
    again = client.get("/api/audio/trial", params={"session": s.id}).json()
    assert again["track"]["id"] == nxt["track"]["id"]


# ------------------------------------------------------- 会话与报告接线 ----
def test_recommendation_carries_audio():
    s, _ = _to_recommend()
    a = s.recommendation["audio"]
    assert a["provider"] == "mock" and a["placeholder"] is True
    assert a["tone"] == s.recommendation["toneDecision"]["primaryTone"]
    assert a["gainDb"] == s.recommendation["playProfile"]["gainDb"]
    assert a["leadInSeconds"] == s.recommendation["playProfile"]["leadInSeconds"]
    assert s.recommendation["audioPending"] is True, "库空仍应如实标记待补真实音源"


def test_report_carries_audio_fields():
    s, t = _to_recommend(demo=True)
    s.start_playback(now=t + 31)
    s.submit_mood_after(MOOD_A, now=t + 40)
    s.settle(now=t + 31 + 121)
    assert s.state == "report"
    r = s.report
    assert r["audioProvider"] == "mock"
    assert r["audioUrl"].startswith("/api/bowl/audio/mock-")
    assert r["audioPlaceholder"] is True
    assert r["audioTitle"]
    assert r["audioFile"].endswith(".mp3"), "旧字段保留，兼容旧模板"
    assert r["audioTrack"]["trackId"] == r["audioTrackId"]