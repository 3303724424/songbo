"""MOCK 数据/场景驱动/本地 mock 服务验收。

覆盖：
- 8 个固定场景 + 7 个边界流程全部可驱动且断言通过（进程内 & HTTP 两种适配器）；
- 种子数据集确定性（同 seed + now 字节级复现）且动态（不同 seed 变化）；
- 记录曲线/会话日志/SQLite/PDF 真正落盘且按用户隔离；
- mock FastAPI 应用的关键 API 链路（含音频回退、PDF、PPG、雷达帧、WebSocket）；
- CLI 的 list/generate/drive/info/reset 可运行。
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import pytest

BACKEND_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture()
def mock_env(monkeypatch):
    """把进程切到 mock/dev 环境，测试结束恢复，避免污染其他测试。"""
    from app.mock_data import MOCK_AUTH_SECRET, apply_mock_environment, restore_mock_environment

    monkeypatch.delenv("WECHAT_APPID", raising=False)
    monkeypatch.delenv("WECHAT_SECRET", raising=False)
    monkeypatch.delenv("SONGBO_PPG_TOKEN", raising=False)
    previous = apply_mock_environment(MOCK_AUTH_SECRET)
    try:
        yield
    finally:
        restore_mock_environment(previous)


def test_flow_registry_covers_all_fixed_scenarios_and_edges():
    from app import mock_data as md
    from app.scenarios import SCENARIOS

    assert len(SCENARIOS) == 8
    assert tuple(md.ALL_FLOWS[: len(SCENARIOS)]) == tuple(SCENARIOS)
    assert set(md.EDGE_FLOWS) == {
        "decline_after_suggestion",
        "voice_guide_flow",
        "pause_resume_stop",
        "custom_duration_flow",
        "questionnaire_only_flow",
        "ppg_real_device_flow",
        "radar_source_flow",
    }
    assert len(md.ALL_FLOWS) == len(set(md.ALL_FLOWS)) == 15
    items = md.list_mock_scenarios()
    assert [item["key"] for item in items] == list(md.ALL_FLOWS)
    kinds = {item["key"]: item["kind"] for item in items}
    assert kinds["steady"] == "scenario"
    assert kinds["ppg_real_device_flow"] == "edge"


def test_all_mock_flows_pass_in_process(tmp_path, mock_env):
    from app import mock_data as md
    from app.manager import SessionManager

    manager = SessionManager(log_dir=tmp_path / "sessions")
    outcomes = md.drive_all_flows(md.InProcessAdapter(manager), seed=md.FLOW_SEED)
    assert [outcome.key for outcome in outcomes] == list(md.ALL_FLOWS)
    failed = {outcome.key: outcome.failed for outcome in outcomes if not outcome.passed}
    assert failed == {}, f"失败的 mock 流程: {failed}"
    assert all(len(outcome.checks) >= 6 for outcome in outcomes)

    by_key = {outcome.key: outcome for outcome in outcomes}
    assert by_key["steady"].emotion == "calm"
    assert by_key["steady"].outcome_verdict == "not_attempted"
    assert by_key["heart_rate_high"].outcome_verdict == "no_clear_change"
    assert by_key["heart_rate_high"].outcome_conclusive is False
    assert by_key["heart_rate_low"].emotion == "low"
    assert by_key["heart_rate_low"].outcome_verdict == "no_clear_change"
    assert by_key["high_recover_after_playback"].outcome_verdict == "improved"
    assert by_key["high_recover_after_playback"].emotion == "calm"
    assert by_key["low_recover_after_playback"].emotion == "calm"
    assert by_key["low_recover_after_playback"].outcome_verdict in ("improved", "no_clear_change")
    assert by_key["motion_artifact"].clock == 62.0
    assert by_key["low_quality"].state == "ended"
    assert by_key["disconnect"].state == "ended"
    assert by_key["decline_after_suggestion"].outcome_verdict == "not_attempted"
    assert by_key["voice_guide_flow"].outcome_verdict == "improved"
    assert by_key["pause_resume_stop"].state == "ended"
    assert by_key["custom_duration_flow"].clock == 600.0
    assert by_key["questionnaire_only_flow"].clock == 240.0
    assert by_key["ppg_real_device_flow"].outcome_verdict == "no_clear_change"
    assert by_key["ppg_real_device_flow"].outcome_conclusive is True
    assert by_key["radar_source_flow"].emotion == "calm"


def test_dataset_generation_is_deterministic_and_dynamic(tmp_path, mock_env):
    from app import mock_data as md
    from app.auth import issue_token, user_from_authorization
    from app.five_tone import TONE_NAMES

    now_ms = md.parse_now_ms("2026-12-28T12:00:00+08:00")
    first = md.generate_mock_dataset(
        out_dir=tmp_path / "run1",
        seed=20260101,
        now_ms=now_ms,
        users_count=1,
        records_per_user=6,
        write_reports=False,
    )
    second = md.generate_mock_dataset(
        out_dir=tmp_path / "run2",
        seed=20260101,
        now_ms=now_ms,
        users_count=1,
        records_per_user=6,
        write_reports=False,
    )
    # 同 seed + 同 now：records.json 字节级一致，manifest 流程结果一致。
    assert (tmp_path / "run1" / "records.json").read_bytes() == (tmp_path / "run2" / "records.json").read_bytes()
    assert first.manifest["flows"] == second.manifest["flows"]
    # 1 个用户 × 6 条记录覆盖 6 种配方：5 个流程会话 + 其余 10 个固定/边界流程 = 15 个流程会话。
    assert first.manifest["counts"] == {
        "users": 1,
        "records": 6,
        "flows": len(md.ALL_FLOWS),
        "sessions": len(md.ALL_FLOWS),
    }
    assert all(flow["passed"] for flow in first.manifest["flows"])
    assert {flow["key"] for flow in first.manifest["flows"]} == set(md.ALL_FLOWS)

    # 不同 seed：记录 id、问卷答案与五音方案随时间/种子确定性变化。
    other_plan = md.make_seed_plan(99, now_ms, users_count=1, records_per_user=6)
    base_plan = md.make_seed_plan(20260101, now_ms, users_count=1, records_per_user=6)
    assert [spec.record_id for spec in other_plan.records] != [spec.record_id for spec in base_plan.records]
    assert [spec.record_id for spec in other_plan.runs] != [spec.record_id for spec in base_plan.runs]
    assert other_plan.records[0].questionnaire != base_plan.records[0].questionnaire or other_plan.records[1].questionnaire != base_plan.records[1].questionnaire

    # SQLite 真实落盘、按用户隔离；token 可由真实鉴权函数验证。
    manifest = first.manifest
    user = manifest["users"][0]
    repository = md.SQLiteRecordRepository(tmp_path / "run1" / "mock.sqlite3")
    persisted = repository.list(user["userId"])
    assert len(persisted) == 6
    assert {item["id"] for item in persisted} == set(user["recordIds"])
    assert repository.list("someone-else") == []
    fresh_token = issue_token(user["userId"])
    assert user_from_authorization("Bearer " + fresh_token) == user["userId"]
    assert user["token"] == issue_token(user["userId"], now=now_ms / 1000.0)

    # 记录形态：硬件类记录带完整曲线、已播音频与五音方案；边界记录不伪造曲线。
    records = [entry["record"] for entry in first.records]
    assert len(records) == 6
    by_mode: dict[str, list[dict]] = {}
    for record in records:
        by_mode.setdefault(record["dataMode"], []).append(record)
    assert set(by_mode) == {"simulated_device", "questionnaire", "preview"}
    for record in by_mode["simulated_device"]:
        assert len(record["heartRateTimeline"]) >= 250
        assert len(record["timeline"]) >= 4
        assert record["playedAudioHistory"] and record["playedAudioHistory"][0]["audioId"]
        assert record["fiveTonePlan"]["trackId"] in TONE_NAMES
        assert record["sessionId"]
        assert (tmp_path / "run1" / "sessions" / f"{record['sessionId']}.jsonl").is_file()
        assert record["durationSeconds"] >= 250
        assert record["mock"] is True
    for record in by_mode["questionnaire"]:
        assert record["heartRateTimeline"] == []
        assert record["timeline"]
        assert record["fiveTonePlan"]["trackId"] in TONE_NAMES
    for record in by_mode["preview"]:
        assert record["fiveTonePlan"] is None
        assert record["heartRateTimeline"] == [] and record["timeline"] == []
        assert record["sessionId"] is None

    # 每个用户的 JSON 副本与 dataset.json 均存在，且 dataset 可被重新加载。
    assert (tmp_path / "run1" / "records" / "demo.json").is_file()
    loaded = md.load_mock_manifest(tmp_path / "run1")
    assert loaded["seed"] == 20260101 and loaded["nowMs"] == now_ms
    assert json.loads((tmp_path / "run1" / "records.json").read_text(encoding="utf-8"))["items"] == first.records


def test_generate_reports_and_reset(tmp_path, mock_env):
    from app import mock_data as md

    out = tmp_path / "mock"
    dataset = md.generate_mock_dataset(
        out_dir=out,
        seed=7,
        now_ms=int(time.time() * 1000),
        users_count=2,
        records_per_user=1,
        write_reports=True,
    )
    reports = sorted((out / "reports").glob("*.pdf"))
    assert len(reports) == 2
    for report in reports:
        content = report.read_bytes()
        assert content[:4] == b"%PDF" and len(content) > 5000
    assert dataset.manifest["reportFiles"] == ["demo-latest.pdf", "tester-latest.pdf"]
    assert (out / "dataset.json").is_file() and (out / "records.json").is_file()

    # 重置默认拒绝非 mock 命名目录，且不误删文件。
    ordinary = tmp_path / "ordinary"
    ordinary.mkdir()
    (ordinary / "keep.txt").write_text("keep", encoding="utf-8")
    with pytest.raises(ValueError):
        md.reset_mock_storage(out_dir=ordinary)
    assert (ordinary / "keep.txt").is_file()

    removed = md.reset_mock_storage(out_dir=out)
    assert removed
    assert not (out / "mock.sqlite3").exists()
    assert not (out / "dataset.json").exists()
    assert not (out / "sessions").exists()
    assert not (out / "reports").exists()
    assert not (out / "records").exists()

    again = md.generate_mock_dataset(
        out_dir=out,
        seed=7,
        now_ms=int(time.time() * 1000),
        users_count=2,
        records_per_user=1,
        write_reports=False,
    )
    assert again.manifest["counts"]["records"] == 2


def test_mock_app_full_api_chain(tmp_path, mock_env):
    from fastapi.testclient import TestClient

    from app import mock_data as md
    from app.mock_service import create_mock_app

    now_ms = int(time.time() * 1000)
    app = create_mock_app(
        out_dir=tmp_path / "mock",
        seed=md.DEFAULT_SEED,
        now_ms=now_ms,
        hydrate=True,
        audio_fallback=True,
        users_count=1,
        records_per_user=1,
    )
    manifest = app.state.mock_manifest
    client = TestClient(app)
    checks = md.smoke_test_client(
        client,
        token=manifest["users"][0]["token"],
        manifest=manifest,
        audio_fallback=True,
    )
    failed = [check for check in checks if not check.ok]
    assert failed == [], "API 冒烟失败: " + "\n".join(f"{c.name} :: {c.detail}" for c in failed)
    assert len(checks) >= 58

    # /api/mock/info 提供账号、当前有效 token、预置会话
    info = client.get("/api/mock/info").json()
    assert info["mock"] is True and info["seed"] == md.DEFAULT_SEED
    assert info["audioFallback"] is True
    assert len(info["users"]) == 1
    assert all(user["token"] and user["recordCount"] >= 1 for user in info["users"])
    assert len(info["sessions"]) >= len(md.ALL_FLOWS)
    assert all(session["state"] == "ended" for session in info["sessions"])
    # info 中重新签发的 token 可直接访问预置记录
    headers = {"Authorization": f"Bearer {info['users'][0]['token']}"}
    records = client.get("/api/records", headers=headers).json()["items"]
    assert len(records) == info["users"][0]["recordCount"]

    # 种子会话在内存中可查（hydrate），日志/追溯走持久化文件
    seeded_run = next(run for run in manifest["runs"] if run["source"] == "record")
    seeded = next(session for session in info["sessions"] if session["id"] == seeded_run["sessionId"])
    view = client.get(f"/api/sessions/{seeded['id']}").json()
    assert view["state"] == "ended" and view["scenario"] == seeded_run["flowKey"]
    assert view["outcomeVerdict"] in ("improved", "no_clear_change")
    log = client.get(f"/api/sessions/{seeded['id']}/log").json()
    assert log["count"] > 10
    trace = client.get(f"/api/sessions/{seeded['id']}/trace").json()
    assert (trace.get("userDecision") or {}).get("action") == "intervention_accepted"
    assert len(view["heartRateTimeline"]) >= 250 and len(view["tensionTimeline"]) >= 4

    # 同时存在 demo 模式的固定场景种子会话（例如 high 场景）：用于快速查看语义断言结果
    canonical = next(
        session
        for session in info["sessions"]
        if session["scenario"] == "heart_rate_high" and session["state"] == "ended"
        and session["id"] in {
            run["sessionId"] for run in manifest["runs"] if run["source"] == "flow"
        }
    )
    canonical_view = client.get(f"/api/sessions/{canonical['id']}").json()
    assert canonical_view["scenario"] == "heart_rate_high"
    assert canonical_view["emotionLabel"] == "agitated"
    assert canonical_view["outcomeVerdict"] == "no_clear_change"

    # 只有模拟包驱动的 PPG 流程会进入 followUp（conclusive=True）边界列表
    follow_up = client.get(
        "/api/outcomes", params={"verdict": "no_clear_change", "followUp": "true"}
    ).json()
    assert any(
        item["sourceMode"] == "ppg"
        and item["outcome"]["conclusive"] is True
        and item["outcome"]["needsFollowUp"] is True
        for item in follow_up["items"]
    )

    # WebSocket 推送与 SessionView 契约
    with TestClient(app) as ws_client:
        with ws_client.websocket_connect(f"/ws/sessions/{seeded['id']}") as websocket:
            payload = websocket.receive_json()
    assert payload["id"] == seeded["id"]
    assert payload["state"] == "ended"
    for field in ("emotionLabel", "recommendedAudioId", "outcomeVerdict", "heartRateTimeline"):
        assert field in payload


def test_http_adapter_drives_all_flows_through_routes(tmp_path, mock_env):
    from fastapi.testclient import TestClient

    from app import mock_data as md
    from app.mock_service import create_mock_app

    app = create_mock_app(
        out_dir=tmp_path / "mock",
        seed=md.DEFAULT_SEED,
        now_ms=int(time.time() * 1000),
        hydrate=False,
        audio_fallback=False,
        users_count=1,
        records_per_user=0,
    )
    client = TestClient(app)
    adapter = md.HttpAdapter(client)
    outcomes = md.drive_all_flows(adapter, seed=md.FLOW_SEED)
    failed = {outcome.key: outcome.failed for outcome in outcomes if not outcome.passed}
    assert failed == {}, f"HTTP 驱动失败的流程: {failed}"
    assert [outcome.key for outcome in outcomes] == list(md.ALL_FLOWS)
    # 通过真实路由跑完后会话可在 /api/sessions 中查到
    listed = client.get("/api/sessions").json()["items"]
    assert len(listed) >= len(md.ALL_FLOWS)
    assert {item["id"] for item in listed} >= {outcome.session_id for outcome in outcomes}


def test_audio_fallback_only_when_real_assets_missing(tmp_path, mock_env):
    from fastapi.testclient import TestClient

    from app import mock_data as md
    from app.emotion import load_catalog
    from app.mock_service import create_mock_app, synth_wav

    # 合成 WAV 本身确定性、合法 RIFF
    first = synth_wav(432.0, 0.5)
    assert first == synth_wav(432.0, 0.5)
    assert first[:4] == b"RIFF" and b"WAVE" in first[:16]

    catalog = load_catalog()
    root = Path(catalog.audio_root)
    missing = next(
        (item for item in catalog.items.values() if not (root / item.folder / item.file).is_file()),
        None,
    )
    if missing is None:
        pytest.skip("本机存在完整真实音频库，跳过缺素材回退断言")

    out = tmp_path / "mock"
    now_ms = int(time.time() * 1000)
    app = create_mock_app(
        out_dir=out,
        seed=7,
        now_ms=now_ms,
        hydrate=False,
        audio_fallback=True,
        users_count=1,
        records_per_user=0,
    )
    client = TestClient(app)
    file_response = client.get(f"/api/audio/{missing.id}/file")
    mobile_response = client.get(f"/api/audio/{missing.id}/mobile")
    assert file_response.status_code == 200
    assert file_response.headers.get("x-mock-fallback") == "audio"
    assert file_response.content[:4] == b"RIFF"
    assert mobile_response.status_code == 200 and mobile_response.content == file_response.content
    # 音频目录本身不受回退影响，仍返回真实 catalog 元数据
    catalog_response = client.get("/api/audio/catalog", params={"limit": 3}).json()
    assert catalog_response["total"] == len(catalog.items)
    assert catalog_response["items"][0]["fileUrl"] == f"/api/audio/{catalog_response['items'][0]['id']}/file"
    # 背景声缺失时返回占位目录与合成文件
    companion = client.get("/api/companion/nature").json()
    assert companion.get("fallback") is True and len(companion["items"]) == 2
    companion_file = client.get(companion["items"][0]["fileUrl"])
    assert companion_file.status_code == 200 and companion_file.content[:4] == b"RIFF"

    # 关闭回退后，缺失素材恢复真实接口的 404
    app_without = create_mock_app(
        out_dir=out, ensure_dataset=False, hydrate=False, audio_fallback=False
    )
    plain_client = TestClient(app_without)
    assert plain_client.get(f"/api/audio/{missing.id}/file").status_code == 404
    assert plain_client.get("/api/companion/nature").json()["items"] == []
    # 未知音频/背景类型仍为 404
    assert plain_client.get("/api/audio/NOT-A-REAL-ID/file").status_code == 404
    assert plain_client.get("/api/companion/unknown").status_code == 404


def test_mock_cli_commands_run(tmp_path, mock_env):
    """以子进程方式验证 CLI：list / generate / info / drive / reset。"""
    env = dict(**__import__("os").environ)
    env["PYTHONIOENCODING"] = "utf-8"
    out = tmp_path / "mock-cli"

    def run_cli(*args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, "-m", "scripts.mock_data", *args],
            cwd=str(BACKEND_ROOT),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
        )

    listed = run_cli("list")
    assert listed.returncode == 0, listed.stderr
    assert "steady" in listed.stdout and "ppg_real_device_flow" in listed.stdout
    assert "共 15 个" in listed.stdout

    generated = run_cli(
        "generate",
        "--out",
        str(out),
        "--seed",
        "42",
        "--now",
        "2026-12-28T12:00:00+08:00",
        "--users",
        "1",
        "--records-per-user",
        "2",
        "--no-reports",
    )
    assert generated.returncode == 0, generated.stderr
    assert "MOCK 数据集生成完成" in generated.stdout
    assert "token=" in generated.stdout
    dataset = json.loads((out / "dataset.json").read_text(encoding="utf-8"))
    assert dataset["seed"] == 42
    assert dataset["counts"]["users"] == 1 and dataset["counts"]["records"] == 2
    assert dataset["nowMs"] == int(
        __import__("datetime").datetime.fromisoformat("2026-12-28T12:00:00+08:00").timestamp() * 1000
    )

    info = run_cli("info", "--out", str(out), "--json")
    assert info.returncode == 0, info.stderr
    info_payload = json.loads(info.stdout)
    assert info_payload["seed"] == 42
    assert len(info_payload["users"]) == 1 and info_payload["users"][0]["token"]
    assert len(info_payload["recordIndex"]) == 2

    driven = run_cli("drive", "--scenario", "steady,pause_resume_stop")
    assert driven.returncode == 0, driven.stdout + driven.stderr
    assert "[PASS] steady" in driven.stdout and "[PASS] pause_resume_stop" in driven.stdout
    assert "合计：2/2" in driven.stdout

    unknown = run_cli("drive", "--scenario", "not-a-flow")
    assert unknown.returncode != 0

    reset = run_cli("reset", "--out", str(out))
    assert reset.returncode == 0, reset.stderr
    assert not (out / "mock.sqlite3").exists() and not (out / "dataset.json").exists()
