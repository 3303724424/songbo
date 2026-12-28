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
from app.schemas import InterventionAction, SessionCreateRequest, SessionState
from app.schemas import InterventionAction, SessionCreateRequest, SessionState


@pytest.fixture()
def client(tmp_path: Path):
    manager = SessionManager(log_dir=tmp_path / "sessions")
    app = create_app(manager=manager, log_dir=tmp_path / "sessions")
    return TestClient(app), manager


def _frame(**overrides) -> dict:
    base = {
        "timestamp": int(time.time() * 1000),
        "sourceMode": "radar_plus_simulation",
        "respBpm": 15.0,
        "heartRateBpm": 70.0,
        "hrvRmssd": 42.0,
        "edaUs": 3.2,
        "motionLevel": 0.05,
        "signalQuality": 95.0,
        "deviceStatus": "connected",
        "fieldSources": {
            "respBpm": "radar",
            "heartRateBpm": "radar",
            "hrvRmssd": "simulation",
            "edaUs": "simulation",
        },
    }
    base.update(overrides)
    return base


# ------------------------------------------------------------------ 基础 ----
def test_health_reports_rules_versions(client):
    tc, _ = client
    body = tc.get("/api/health").json()
    assert body["status"] == "ok"
    assert body["rulesVersion"].startswith("relaxation-rules-")
    assert body["catalogVersion"].startswith("catalog-")
    assert body["ruleProblems"] == []
    # 进程号用于核对"netstat 查到的 PID 是不是我刚起的那个"
    assert isinstance(body["processId"], int) and body["processId"] > 0
    assert body["version"].startswith("0.")


def test_relaxation_levels_endpoint_shape(client):
    """四档放松程度，且必须暴露 suggest 供界面判断要不要弹窗。"""
    tc, _ = client
    body = tc.get("/api/relaxation/levels").json()
    keys = [item["key"] for item in body["levels"]]
    assert keys == ["tense", "slightly_tense", "balanced", "relaxed"]
    assert [item["level"] for item in body["levels"]] == [0, 1, 2, 3]
    for item in body["levels"]:
        assert item["display"] and item["rule"] and item["summary"]
        assert 0.0 <= item["targetCalmness"] <= 1.0
        assert isinstance(item["suggest"], bool)
    # 只有紧张与偏紧主动弹窗
    suggesting = [item["key"] for item in body["levels"] if item["suggest"]]
    assert suggesting == ["tense", "slightly_tense"]
    assert body["cuts"]["tenseMax"] < 0
    assert body["disclaimer"]
    assert body["contraindications"]
    assert "relaxation" in body["formula"]


def test_audio_catalog_endpoint_shape(client):
    tc, _ = client
    body = tc.get("/api/audio/catalog", params={"limit": 5}).json()
    assert body["total"] >= 12, "素材库应覆盖四档，合计不少于 12 条"
    assert body["returned"] == 5, "limit 应生效"
    assert body["placeholderWarning"] is False, "已换成真实素材，不应再有占位音频"
    assert len(body["cuts"]) == 3
    assert sum(body["distribution"].values()) == body["total"]
    assert all(n >= 3 for n in body["distribution"].values()), "每档至少 3 条候选"

    for item in body["items"]:
        assert item["id"] and item["durationSeconds"] > 0
        assert item["fadeOutSeconds"] <= 1.0
        assert 0 <= item["level"] <= 3
        assert item["file"], "必须带原始文件名，播放器要用"
        assert 0.0 <= item["calmness"] <= 1.0

    only_deep = tc.get("/api/audio/catalog", params={"level": 3, "limit": 3}).json()
    assert only_deep["total"] > 0, "按档位筛选必须取得到素材"
    assert all(i["level"] == 3 for i in only_deep["items"])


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
        json={"scenario": "sustained_tension", "demoMode": True, "seed": 7},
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
    assert detail["relaxation"]["label"] in (
        "tense",
        "slightly_tense",
        "balanced",
        "relaxed",
    )
    assert detail["relaxation"]["display"]
    assert "relaxation" in detail["relaxation"]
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
        "/api/sessions", json={"scenario": "sustained_tension", "demoMode": True, "seed": 7}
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
        "/api/sessions", json={"scenario": "sustained_tension", "demoMode": True, "seed": 7}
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
    for _ in range(90):
        v = tc.post(f"/api/sessions/{sid}/tick", json={"dt": 1.0}).json()
        if v.get("outcomeVerdict"):
            break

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
    assert tc.post("/api/sessions/nope/alarm/ack").status_code == 404


def test_session_view_exposes_relaxation_fields(client):
    """SessionView 的字段名是 C 组的契约，改名会直接打断界面。"""
    tc, _ = client
    view = tc.post("/api/sessions", json={"scenario": "steady", "demoMode": True}).json()
    for field in (
        "relaxationLevel",
        "relaxationLabel",
        "relaxationKey",
        "relaxation",
        "relaxationSummary",
        "relaxationRule",
        "relaxationSuggest",
        "relaxationSustainedSeconds",
        "relaxationSuggestAfterSeconds",
        "targetCalmness",
        "targetFrequencyHz",
        "emotionConfidence",
        "emotionDrivers",
        "recommendedAudioId",
        "recommendations",
        "recommendationRulesVersion",
        "audioCatalogVersion",
        "emotionDisclaimer",
        # 生命体征报警（v3.1.0）：C 组靠这组字段决定横幅与确认按钮
        "alarmActive",
        "alarmSeverity",
        "alarmTitle",
        "alarmMessage",
        "alarmAdvice",
        "alarmReasons",
        "alarmTriggeredAt",
        "alarmAcknowledged",
        "alarmDataStale",
        "alarmCount",
        "alarmRulesVersion",
        "alarmDisclaimer",
        "selfReportPath",
        "selfReportSubmitted",
        "selfReportValues",
        "outcomeRelaxationDelta",
        "outcomeConfidence",
    ):
        assert field in view, f"SessionView 缺少字段 {field}"


def test_alarm_ack_endpoint_shape(client):
    """确认报警的接口契约：无报警时也返回完整视图，不报错。"""
    tc, _ = client
    sid = tc.post("/api/sessions", json={"scenario": "steady", "demoMode": True}).json()["id"]
    body = tc.post(f"/api/sessions/{sid}/alarm/ack").json()
    assert body["alarmActive"] is False
    assert body["alarmAcknowledged"] is False
    assert body["alarmRulesVersion"] == "alarm-rules-1.0.0"
    assert "不构成诊断" in body["alarmDisclaimer"]


def test_subject_self_report_flow(client):
    """自评只能由受试者通过专属链接提交，操作端不能代填。"""
    tc, manager = client
    session = manager.create(
        SessionCreateRequest(scenario="recover_after_playback", demoMode=True, seed=7)
    )
    session.start()
    for _ in range(300):
        if session.state is SessionState.RELAXATION_SUGGESTED:
            break
        session.tick(1.0)
    assert session.state is SessionState.RELAXATION_SUGGESTED
    session.intervention(InterventionAction.ACCEPT)
    for _ in range(120):
        if session.state is SessionState.POST_SESSION:
            break
        session.tick(1.0)
    assert session.state is SessionState.POST_SESSION
    # 自评入口要等复测完成：否则结果评估拿到 0 条样本，必然"数据不足"
    for _ in range(40):
        if session.trend is not None:
            break
        session.tick(1.0)
    assert session.trend is not None

    view = session.view()
    assert view.selfReportPath and view.selfReportSubmitted is False
    token = view.selfReportPath.rsplit("/", 1)[-1]

    # 页面可打开，元信息可读，且不包含算法结论
    page = tc.get(view.selfReportPath)
    assert page.status_code == 200
    assert "颂钵体验反馈" in page.text
    meta = tc.get(f"/api/self-report/{token}").json()
    assert meta["available"] is True
    assert "relaxation" not in meta and "verdict" not in meta

    # 操作端代填被明确拒绝
    payload = {"tension": 3, "comfort": 7, "willingness": 8, "discomfort": None}
    blocked = tc.post(f"/api/sessions/{session.id}/self-report", json=payload)
    assert blocked.status_code == 403

    # 受试者提交成功，会话结束
    ok = tc.post(f"/api/self-report/{token}", json=payload)
    assert ok.status_code == 200
    assert ok.json()["submitted"] is True
    view = session.view()
    assert view.state is SessionState.ENDED
    assert view.selfReportSubmitted is True
    assert view.selfReportValues["tension"] == 3
    assert view.selfReportValues["willingness"] == 8

    # 不能重复提交
    again = tc.post(f"/api/self-report/{token}", json=payload)
    assert again.status_code >= 400


def test_self_report_link_rejects_unknown_token(client):
    tc, _ = client
    assert tc.get("/api/self-report/not-a-real-token").status_code == 404
    assert tc.get("/self-report/not-a-real-token").status_code == 404


def test_subject_self_report_flow(client):
    """自评只能由受试者通过专属链接提交，操作端不能代填。"""
    tc, manager = client
    session = manager.create(
        SessionCreateRequest(scenario="recover_after_playback", demoMode=True, seed=7)
    )
    session.start()
    for _ in range(300):
        if session.state is SessionState.RELAXATION_SUGGESTED:
            break
        session.tick(1.0)
    assert session.state is SessionState.RELAXATION_SUGGESTED
    session.intervention(InterventionAction.ACCEPT)
    for _ in range(120):
        if session.state is SessionState.POST_SESSION:
            break
        session.tick(1.0)
    assert session.state is SessionState.POST_SESSION
    # 自评入口要等复测完成：否则结果评估拿到 0 条样本，必然"数据不足"
    for _ in range(40):
        if session.trend is not None:
            break
        session.tick(1.0)
    assert session.trend is not None

    view = session.view()
    assert view.selfReportPath and view.selfReportSubmitted is False
    token = view.selfReportPath.rsplit("/", 1)[-1]

    # 页面可打开，元信息可读，且不包含算法结论
    page = tc.get(view.selfReportPath)
    assert page.status_code == 200
    assert "颂钵体验反馈" in page.text
    meta = tc.get(f"/api/self-report/{token}").json()
    assert meta["available"] is True
    assert "relaxation" not in meta and "verdict" not in meta

    # 操作端代填被明确拒绝
    payload = {"tension": 3, "comfort": 7, "willingness": 8, "discomfort": None}
    blocked = tc.post(f"/api/sessions/{session.id}/self-report", json=payload)
    assert blocked.status_code == 403

    # 受试者提交成功，会话结束
    ok = tc.post(f"/api/self-report/{token}", json=payload)
    assert ok.status_code == 200
    assert ok.json()["submitted"] is True
    view = session.view()
    assert view.state is SessionState.ENDED
    assert view.selfReportSubmitted is True
    assert view.selfReportValues["tension"] == 3
    assert view.selfReportValues["willingness"] == 8

    # 不能重复提交
    again = tc.post(f"/api/self-report/{token}", json=payload)
    assert again.status_code >= 400


def test_self_report_link_rejects_unknown_token(client):
    tc, _ = client
    assert tc.get("/api/self-report/not-a-real-token").status_code == 404
    assert tc.get("/self-report/not-a-real-token").status_code == 404
