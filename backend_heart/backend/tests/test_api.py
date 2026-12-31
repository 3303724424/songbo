"""HTTP 接口层验收：A 组（推数据）/ C 组（读情绪与推荐）会用到的真实契约。

只测接口形状与关键字段，不重复测算法（算法在 test_emotion.py）。
用 TestClient 手动推进会话，避免依赖后台 1 秒定时器。
"""

from __future__ import annotations

import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api import create_app
from app.manager import SessionManager


@pytest.fixture()
def client(tmp_path: Path):
    manager = SessionManager(log_dir=tmp_path / "sessions")
    app = create_app(manager=manager, log_dir=tmp_path / "sessions")
    return TestClient(app), manager


def _frame(**overrides) -> dict:
    base = {
        "timestamp": int(time.time() * 1000),
        "sourceMode": "radar_plus_simulation",
        "heartRateBpm": 70.0,
        "motionLevel": 0.05,
        "signalQuality": 95.0,
        "deviceStatus": "connected",
        "fieldSources": {
            "heartRateBpm": "radar",
        },
    }
    base.update(overrides)
    return base


# ------------------------------------------------------------------ 基础 ----
def test_health_reports_rules_versions(client):
    tc, _ = client
    body = tc.get("/api/health").json()
    assert body["status"] == "ok"
    assert body["rulesVersion"].startswith("heart-rate-3state-")
    assert body["catalogVersion"].startswith("heart-audio-catalog-")
    assert body["ruleProblems"] == []
    # 进程号用于核对"netstat 查到的 PID 是不是我刚起的那个"
    assert isinstance(body["processId"], int) and body["processId"] > 0
    assert body["version"].startswith("1.")


def test_emotion_labels_endpoint_shape(client):
    """7 类标签（6 基本情绪 + 平静），且必须暴露 playSound 供界面判断。"""
    tc, _ = client
    body = tc.get("/api/emotion/labels").json()
    keys = [item["key"] for item in body["labels"]]
    assert keys == ["agitated", "calm", "low"]
    for item in body["labels"]:
        assert item["display"] and item["rule"] and item["summary"]
        # goalVad 是"目标状态"，供推荐匹配；当前 VAD 不按标签查表。
        assert len(item["goalVad"]) == 3
        assert isinstance(item["playSound"], bool)
    # 只有平静不播放——这是"平静不需要听音声"的接口契约
    silent = [item["key"] for item in body["labels"] if not item["playSound"]]
    assert silent == ["calm"]
    assert body["disclaimer"]
    assert body["contraindications"]
    assert "连续计算" in body["vad"]["note"]


def test_audio_catalog_endpoint_shape(client):
    tc, _ = client
    body = tc.get("/api/audio/catalog", params={"limit": 5}).json()
    assert body["total"] == 336, "拍频分区音频库应包含 336 条真实素材"
    assert body["returned"] == 5, "limit 应生效"
    assert body["placeholderWarning"] is False, "已换成真实素材，不应再有占位音频"
    assert set(body["emotionVad"]) == {"high", "down", "calm"}
    assert sum(body["distribution"].values()) == 336

    for item in body["items"]:
        assert item["id"] and item["durationSeconds"] > 0
        assert item["fadeOutSeconds"] <= 1.0
        assert item["emotion"] in body["emotionVad"]
        assert item["file"], "必须带原始文件名，播放器要用"
        assert item["fileUrl"] == f"/api/audio/{item['id']}/file"
        assert len(item["vadProfile"]) == 3
        assert 0.0 <= item["classificationScore"] <= 1.0
        assert item["spectralCentroidHz"] >= 0.0

    only_high = tc.get("/api/audio/catalog", params={"emotion": "high", "limit": 3}).json()
    assert only_high["total"] == 201
    assert all(i["emotion"] == "high" for i in only_high["items"])


def test_heart_rate_calibration_comes_from_real_datasets(client):
    tc, _ = client
    body = tc.get("/api/heart-rate/calibration").json()
    assert body["combined"]["validHeartRateRows"] == 5001
    assert body["combined"]["p05Bpm"] == 59.25
    assert body["combined"]["p95Bpm"] == 98.53
    assert body["thresholds"]["lowBelowBpm"] == 60.0
    assert body["thresholds"]["agitatedAboveBpm"] == 100.0


# ------------------------------------------------------------ A 组数据入口 ----
def test_push_frame_accepts_and_rejects_duplicates(client):
    tc, _ = client
    frame = _frame()
    first = tc.post("/api/frames", json=frame).json()
    assert first["accepted"] is True
    assert first["source"]["hasFrame"] is True

    second = tc.post("/api/frames", json=frame).json()
    assert second["accepted"] is False
    assert second["duplicate"] is True
    assert "重复" in second["reason"]


def test_push_frame_validates_types(client):
    tc, _ = client
    bad = _frame(heartRateBpm="很快")
    resp = tc.post("/api/frames", json=bad)
    assert resp.status_code == 422


def test_scenarios_endpoint_returns_exactly_eight(client):
    tc, _ = client
    items = tc.get("/api/scenarios").json()["items"]
    assert len(items) == 8
    by_key = {item["key"]: item for item in items}
    assert by_key["low_quality"]["judgementName"] == "不可判定场景"
    assert by_key["low_quality"]["ratingMessage"] == "本次评级未生成：输入信号不足"
    assert by_key["disconnect"]["ratingMessage"] == "本次评级未生成：数据没取全"
    assert by_key["high_recover_after_playback"]["title"] == "偏高播放后恢复场景"
    assert by_key["low_recover_after_playback"]["title"] == "偏低播放后恢复场景"


def test_user_profiles_are_removed_from_api_and_session_contract(client):
    tc, _ = client
    assert tc.get("/api/profiles").status_code == 404
    rejected = tc.post(
        "/api/sessions",
        json={"scenario": "steady", "demoMode": True, "profileId": "S01"},
    )
    assert rejected.status_code == 422
    view = tc.post("/api/sessions", json={"scenario": "steady", "demoMode": True}).json()
    assert "profileId" not in view


def test_panel_has_no_user_profile_controls():
    html = (Path(__file__).parents[1] / "app" / "static" / "index.html").read_text(
        encoding="utf-8"
    )
    assert "/api/profiles" not in html
    assert 'id="profile"' not in html


def test_player_supports_same_type_autoplay_and_stop_button():
    html = (Path(__file__).parents[1] / "app" / "static" / "index.html").read_text(
        encoding="utf-8"
    )
    assert 'a.addEventListener("ended"' in html
    assert "playNextSameType" in html
    assert "Math.random()" in html
    assert "停止播放" in html
    assert "playlistStopped = true" in html


def test_push_frames_batch(client):
    tc, _ = client
    now = int(time.time() * 1000)
    frames = [_frame(timestamp=now - 3000 + i * 1000) for i in range(4)]
    body = tc.post("/api/frames/batch", json=frames).json()
    assert body["accepted"] is True
    assert body["source"]["hasFrame"] is True


def test_source_status_endpoint(client):
    tc, _ = client
    tc.post("/api/frames", json=_frame())
    body = tc.get("/api/source").json()
    assert body["lastFrame"]["heartRateBpm"] == 70.0


# ------------------------------------------------------------ C 组读取 ----
def test_session_view_carries_emotion_and_recommendation(client):
    tc, _ = client
    view = tc.post(
        "/api/sessions",
        json={"scenario": "heart_rate_high", "demoMode": True, "seed": 7},
    ).json()
    sid = view["id"]
    tc.post(f"/api/sessions/{sid}/start")

    # 推进到基线结束 + 紧张成立。150 帧是因为：基线 30 秒 + 平滑窗口 15 秒
    # + 情绪需持续 emotion_suggest_seconds(演示 15 秒)，40 帧时还判「平静」，
    # 平静按设定不播放，自然也没有候选。
    for _ in range(150):
        tc.post(f"/api/sessions/{sid}/tick", json={"dt": 1.0})

    detail = tc.get(f"/api/sessions/{sid}/emotion").json()
    assert detail["available"] is True
    assert detail["emotion"]["label"] in ("agitated", "calm", "low")
    assert detail["emotion"]["display"]
    assert len(detail["emotion"]["vad"]) == 3
    assert len(detail["emotion"]["goalVad"]) == 3
    assert detail["recommendation"]["items"], "必须有候选音频"
    assert detail["recommendation"]["rulesVersion"]
    assert detail["disclaimer"]


def test_emotion_endpoint_says_unavailable_during_baseline(client):
    tc, _ = client
    view = tc.post("/api/sessions", json={"scenario": "steady", "demoMode": True}).json()
    sid = view["id"]
    tc.post(f"/api/sessions/{sid}/start")

    body = tc.get(f"/api/sessions/{sid}/emotion").json()
    assert body["available"] is False
    assert "基线" in body["note"]


def test_recommendation_endpoint_respects_limit(client):
    tc, _ = client
    view = tc.post(
        "/api/sessions", json={"scenario": "heart_rate_high", "demoMode": True, "seed": 7}
    ).json()
    sid = view["id"]
    tc.post(f"/api/sessions/{sid}/start")
    for _ in range(150):
        tc.post(f"/api/sessions/{sid}/tick", json={"dt": 1.0})

    body = tc.get(f"/api/sessions/{sid}/recommendation", params={"limit": 1}).json()
    assert body["available"] is True
    assert len(body["items"]) == 1
    assert body["items"][0]["playback"]["volume"] > 0


def test_outcome_endpoints_mark_non_improvement(client):
    """「听完没改善」的会话要能被接口查出来，且模拟数据必须标明不可下结论。"""
    tc, _ = client
    view = tc.post(
        "/api/sessions", json={"scenario": "heart_rate_high", "demoMode": True, "seed": 7}
    ).json()
    sid = view["id"]
    tc.post(f"/api/sessions/{sid}/start")

    for _ in range(140):
        v = tc.post(f"/api/sessions/{sid}/tick", json={"dt": 1.0}).json()
        if v["state"] == "relaxation_suggested":
            break
    assert v["state"] == "relaxation_suggested"

    before = tc.get(f"/api/sessions/{sid}/outcome").json()
    assert before["outcome"] is None, "还没复测就不该有结果"

    tc.post(f"/api/sessions/{sid}/intervention", json={"action": "accept"})
    # 持续偏高场景改为持续播放，只有用户手动停止才进入复测。
    for _ in range(60):
        v = tc.post(f"/api/sessions/{sid}/tick", json={"dt": 1.0}).json()
    assert v["state"] == "intervention_running"
    tc.post(f"/api/sessions/{sid}/intervention", json={"action": "stop"})
    for _ in range(90):
        v = tc.post(f"/api/sessions/{sid}/tick", json={"dt": 1.0}).json()
    # 复测阶段持续追踪，只有会话结束后才冻结 outcome。
    v = tc.post(f"/api/sessions/{sid}/close").json()

    assert v["outcomeVerdict"] == "no_clear_change"
    assert v["outcomeConclusive"] is False
    assert v["needsFollowUp"] is False, "模拟数据不该进待回看名单"

    detail = tc.get(f"/api/sessions/{sid}/outcome").json()
    assert detail["outcome"]["verdict"] == "no_clear_change"
    assert detail["outcome"]["persistentNegative"] is True
    assert detail["outcome"]["reasons"]

    listing = tc.get("/api/outcomes").json()
    assert listing["summary"]["total"] >= 1
    assert listing["summary"]["evaluable"] == 0, "全是模拟数据，可下结论的应为 0"
    assert any(x["sessionId"] == sid for x in listing["items"])

    filtered = tc.get("/api/outcomes", params={"verdict": "improved"}).json()
    assert all(x["outcome"]["verdict"] == "improved" for x in filtered["items"])


def test_unknown_session_returns_404(client):
    tc, _ = client
    assert tc.get("/api/sessions/nope/emotion").status_code == 404


def test_session_view_has_emotion_fields_on_websocket_payload(client):
    """SessionView 的字段名是 C 组的契约，改名会直接打断界面。"""
    tc, _ = client
    view = tc.post("/api/sessions", json={"scenario": "steady", "demoMode": True}).json()
    for field in (
        "emotionLabel",
        "emotionDisplay",
        "emotionSummary",
        "arousal",
        "comfort",
        "emotionIntensity",
        "emotionConfidence",
        "emotionDrivers",
        "recommendedAudioId",
        "recommendations",
        "recommendationRulesVersion",
        "audioCatalogVersion",
        "emotionDisclaimer",
    ):
        assert field in view, f"SessionView 缺少字段 {field}"


# ------------------------------------------------------- 档案报告 PDF ----
def test_archive_pdf_keeps_display_alias_and_marks_missing_curves(client):
    """本地原型档案没有逐点体征；PDF 保留展示别名并按缺失数据如实输出。"""
    import pymupdf

    tc, _ = client
    payload = {
        "id": "demo-yu-20",
        "title": "羽音《月色微光》· 20 分钟",
        "displayTone": "羽音《月色微光》",
        "at": 1797426360000,
        "durationSeconds": 1200,
        "dataMode": "questionnaire",
        "fiveTonePlan": {"trackId": "03_yu"},
        "timeline": [],
        "heartRateTimeline": [],
        "questionnaire": {},
        "feedback": "",
    }
    response = tc.post("/api/reports/pdf", json=payload)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/pdf")
    assert "songbo-experience-report.pdf" in response.headers["content-disposition"]
    assert response.content[:5] == b"%PDF-"
    doc = pymupdf.open(stream=response.content, filetype="pdf")
    text = "\n".join(page.get_text() for page in doc)
    doc.close()
    compact = "".join(text.split())
    assert "本次五音匹配·羽音《月色微光》" in compact
    assert "本次五音匹配·羽音《静夜》" not in compact
    assert "demo-yu-20" in text
    assert "暂无有效心率曲线" in text
    assert "暂无有效紧绷曲线" in text
    assert "仅问卷" in text
