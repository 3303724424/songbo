"""颂钵后端 MOCK 数据 CLI：列场景 / 生成种子数据 / 重置 / 驱动场景 / 冒烟 / 启动本地 mock 服务。

在 ``backend_heart/backend`` 目录下运行::

    python -m scripts.mock_data list
    python -m scripts.mock_data generate --seed 20260101
    python -m scripts.mock_data drive --scenario all
    python -m scripts.mock_data smoke
    python -m scripts.mock_data serve --port 8005
    python -m scripts.mock_data serve --port 8005 --reset
    python -m scripts.mock_data info
    python -m scripts.mock_data reset

详见 ``MOCK_DATA.md``。
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from pathlib import Path

# 允许 `python scripts/mock_data.py` 与 `python -m scripts.mock_data` 两种方式。
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):  # pragma: no cover - 非 TTY/已重定向
        pass

from app import mock_data as md  # noqa: E402
from app import mock_service as ms  # noqa: E402


def _add_path_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--out",
        default=str(md.MOCK_ROOT),
        help="mock 输出目录（默认 backend/data/mock，已加入 .gitignore）",
    )
    parser.add_argument("--db", default=None, help="SQLite 路径（默认 <out>/mock.sqlite3）")
    parser.add_argument("--sessions-dir", default=None, help="会话日志目录（默认 <out>/sessions）")


def _print_accounts(manifest: dict, *, fresh: bool = True) -> None:
    users = ms.fresh_accounts(manifest) if fresh else manifest.get("users", [])
    print("\n预置账号（开发模式登录；小程序可先 wx.setStorageSync('songbo_device_id', deviceId)）：")
    for user in users:
        print(
            f"  - [{user['key']}] {user['nickname']}  deviceId={user['deviceId']}  "
            f"loginCode={user['loginCode']}  userId={user['userId']}  "
            f"records={len(user.get('recordIds') or [])}"
        )
        print(f"      token={user['token']}")


def _print_flows(manifest: dict, *, show_checks: bool = False) -> None:
    flows = manifest.get("flows", [])
    if not flows:
        return
    print(f"\n已驱动流程（{len(flows)} 个，全部通过）：")
    for flow in flows:
        status = "PASS" if flow.get("passed") else "FAIL"
        print(
            f"  [{status}] {flow.get('key'):<30} session={flow.get('sessionId')} "
            f"state={flow.get('state')} clock={flow.get('clock')} emotion={flow.get('emotion')} "
            f"outcome={flow.get('outcomeVerdict')} trend={flow.get('trend')}"
        )
        if show_checks or not flow.get("passed"):
            for item in flow.get("checks") or []:
                mark = "ok" if item.get("ok") else "FAIL"
                print(f"        ({mark}) {item.get('name')}" + (f" :: {item.get('detail')}" if item.get("detail") else ""))


# --------------------------------------------------------------------------- #
# 子命令
# --------------------------------------------------------------------------- #
def cmd_list(args: argparse.Namespace) -> int:
    items = md.list_mock_scenarios()
    if args.json:
        print(json.dumps(items, ensure_ascii=False, indent=2))
        return 0
    print(f"共 {len(items)} 个可驱动流程：固定场景 {len(md.SCENARIOS)} 个 + 边界流程 {len(md.EDGE_FLOWS)} 个\n")
    for item in items:
        print(f"- {item['key']}  [{item['kind']}]  {item['title']}")
        description = item.get("description", "")
        print(f"    {description}")
    return 0


def cmd_generate(args: argparse.Namespace) -> int:
    md.apply_mock_environment()
    now_ms = md.parse_now_ms(args.now) if args.now is not None else int(time.time() * 1000)
    dataset = md.generate_mock_dataset(
        out_dir=args.out,
        db_path=args.db,
        sessions_dir=args.sessions_dir,
        seed=args.seed,
        now_ms=now_ms,
        users_count=args.users,
        records_per_user=args.records_per_user,
        write_reports=not args.no_reports,
    )
    manifest = dataset.manifest
    paths = md.resolve_mock_paths(args.out, args.db, args.sessions_dir)
    if args.json:
        print(json.dumps(manifest, ensure_ascii=False, indent=2))
        return 0
    print("MOCK 数据集生成完成")
    print(f"  输出目录 : {paths['out']}")
    print(f"  数据集   : {paths['out'] / 'dataset.json'}")
    print(f"  记录 JSON: {paths['out'] / 'records.json'}（分用户副本在 records/）")
    print(f"  SQLite   : {paths['db']}")
    print(f"  会话日志 : {paths['sessions']}（{manifest['counts']['sessions']} 个会话）")
    print(
        f"  PDF 报告 : {paths['reports']}（{len(manifest.get('reportFiles') or [])} 份）"
        if not args.no_reports
        else "  PDF 报告 : 已跳过（--no-reports）"
    )
    print(
        f"  seed={manifest['seed']}  flowSeed={manifest['flowSeed']}  now={manifest['now']}  "
        f"users={manifest['counts']['users']}  records={manifest['counts']['records']}  flows={manifest['counts']['flows']}"
    )
    _print_accounts(manifest, fresh=False)
    _print_flows(manifest)
    print("\n下一步：")
    print("  python -m scripts.mock_data serve --port 8005      # 启动本地 mock 服务（复用本数据集）")
    print("  python -m scripts.mock_data smoke                  # 临时目录内做 API 冒烟（不污染本数据集）")
    return 0


def cmd_reset(args: argparse.Namespace) -> int:
    removed = md.reset_mock_storage(
        out_dir=args.out,
        db_path=args.db,
        sessions_dir=args.sessions_dir,
        force=args.force,
    )
    if removed:
        print(f"已清理 {len(removed)} 项：")
        for path in removed:
            print(f"  - {path}")
    else:
        print("没有需要清理的 mock 数据")
    return 0


def cmd_info(args: argparse.Namespace) -> int:
    md.apply_mock_environment()
    paths = md.resolve_mock_paths(args.out, args.db, args.sessions_dir)
    manifest = md.load_mock_manifest(paths["out"])
    repository = md.SQLiteRecordRepository(paths["db"])
    users = []
    for user in manifest.get("users", []):
        records = repository.list(user["userId"])
        users.append({**user, "token": md.issue_token(user["userId"]), "recordIds": [r.get("id") for r in records]})
    payload = {
        "seed": manifest.get("seed"),
        "flowSeed": manifest.get("flowSeed"),
        "nowMs": manifest.get("nowMs"),
        "now": manifest.get("now"),
        "paths": {key: str(value) for key, value in paths.items()},
        "counts": manifest.get("counts"),
        "users": users,
        "flows": manifest.get("flows", []),
        "recordIndex": manifest.get("recordIndex", []),
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0
    print(f"MOCK 数据集：{paths['out']}")
    print(f"  seed={payload['seed']}  now={payload['now']}  counts={payload['counts']}")
    _print_accounts({**manifest, "users": users}, fresh=False)
    _print_flows(manifest)
    return 0


def _selected_flows(raw: str) -> list[str]:
    text = (raw or "all").strip()
    if text.lower() in ("all", "*"):
        return list(md.ALL_FLOWS)
    keys = [part.strip() for part in text.split(",") if part.strip()]
    unknown = [key for key in keys if key not in md.ALL_FLOWS]
    if unknown:
        raise SystemExit(f"未知流程：{', '.join(unknown)}；可选：all, {', '.join(md.ALL_FLOWS)}")
    return keys


def cmd_drive(args: argparse.Namespace) -> int:
    keys = _selected_flows(args.scenario)
    outcomes: list[md.FlowOutcome] = []
    if args.mode == "http":
        import httpx

        with httpx.Client(base_url=args.base_url, timeout=60.0) as client:
            try:
                health = client.get("/api/health").json()
            except Exception as exc:  # noqa: BLE001
                print(f"连不上 {args.base_url}：{exc}", file=sys.stderr)
                return 1
            print(f"服务正常：{health.get('algorithmVersion')}  live={health.get('live')}")
            adapter = md.HttpAdapter(client)
            outcomes = md.drive_all_flows(adapter, seed=args.seed, run_keys=keys)
    else:
        with tempfile.TemporaryDirectory(prefix="songbo-mock-drive-") as tmp:
            manager = md.SessionManager(log_dir=Path(tmp) / "sessions")
            adapter = md.InProcessAdapter(manager)
            outcomes = md.drive_all_flows(adapter, seed=args.seed, run_keys=keys)
    passed = sum(1 for outcome in outcomes if outcome.passed)
    if args.json:
        print(
            json.dumps(
                {"passed": passed, "total": len(outcomes), "items": [o.summary() for o in outcomes]},
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        print(md.format_flow_outcomes(outcomes))
        print(f"\n合计：{passed}/{len(outcomes)} 个流程全部检查通过")
    return 0 if passed == len(outcomes) else 1


def cmd_smoke(args: argparse.Namespace) -> int:
    md.apply_mock_environment()
    checks: list[md.Check]
    if args.base_url:
        import httpx

        with httpx.Client(base_url=args.base_url, timeout=60.0) as client:
            info = None
            try:
                response = client.get("/api/mock/info")
                if response.status_code == 200:
                    info = response.json()
            except Exception as exc:  # noqa: BLE001
                print(f"连不上 {args.base_url}：{exc}", file=sys.stderr)
                return 1
            token = None
            manifest = None
            audio_fallback = False
            if info and info.get("mock"):
                manifest = info
                audio_fallback = bool(info.get("audioFallback"))
                users = info.get("users") or []
                chosen = next((u for u in users if u.get("key") == args.user), None) or (users[0] if users else None)
                token = chosen.get("token") if chosen else None
            if token is None:
                login = client.post(
                    "/api/auth/wechat",
                    json={"code": f"mock-code-{args.user}", "deviceId": f"mock-device-{args.user}"},
                ).json()
                token = login.get("token")
            checks = md.smoke_test_client(
                client,
                token=token,
                manifest=manifest,
                audio_fallback=audio_fallback,
                user_key=args.user,
            )
    else:
        from fastapi.testclient import TestClient

        with tempfile.TemporaryDirectory(prefix="songbo-mock-smoke-") as tmp:
            app = ms.create_mock_app(
                out_dir=Path(tmp) / "mock",
                seed=args.seed,
                now_ms=md.parse_now_ms(args.now) if args.now is not None else None,
                reset=True,
                hydrate=True,
                audio_fallback=True,
            )
            manifest = app.state.mock_manifest
            demo = next((u for u in manifest["users"] if u["key"] == args.user), manifest["users"][0])
            client = TestClient(app)
            checks = md.smoke_test_client(
                client,
                token=demo["token"],
                manifest=manifest,
                audio_fallback=True,
                user_key=args.user,
            )
    passed = sum(1 for check in checks if check.ok)
    if args.json:
        print(json.dumps({"passed": passed, "total": len(checks), "checks": [c.to_dict() for c in checks]}, ensure_ascii=False, indent=2))
    else:
        print(md.format_checks(checks))
        print(f"\n合计：{passed}/{len(checks)} 项 API 冒烟检查通过")
        print("提示：smoke 会向目标服务写入一条 smoke-* 测试记录；临时目录模式不会污染 data/mock。")
    return 0 if passed == len(checks) else 1


def cmd_serve(args: argparse.Namespace) -> int:
    md.apply_mock_environment(args.auth_secret)
    paths = md.resolve_mock_paths(args.out, args.db, args.sessions_dir)
    dataset_file = paths["out"] / "dataset.json"
    existing = None
    if dataset_file.is_file() and paths["db"].is_file():
        try:
            existing = md.load_mock_manifest(paths["out"])
        except md.MockDriveError:
            existing = None
    need_generate = args.reset or existing is None
    if existing is not None and not need_generate:
        if args.seed is not None and int(args.seed) != int(existing.get("seed", -1)):
            need_generate = True
        if args.now is not None and md.parse_now_ms(args.now) != int(existing.get("nowMs", -1)):
            need_generate = True
        if args.users is not None and int(args.users) != int(existing.get("usersCount", -1)):
            need_generate = True
        if args.records_per_user is not None and int(args.records_per_user) != int(existing.get("recordsPerUser", -1)):
            need_generate = True
    if need_generate:
        dataset = md.generate_mock_dataset(
            out_dir=paths["out"],
            db_path=paths["db"],
            sessions_dir=paths["sessions"],
            reports_dir=paths["reports"],
            seed=args.seed if args.seed is not None else md.DEFAULT_SEED,
            now_ms=md.parse_now_ms(args.now) if args.now is not None else int(time.time() * 1000),
            users_count=args.users if args.users is not None else 3,
            records_per_user=args.records_per_user if args.records_per_user is not None else 4,
            write_reports=not args.no_reports,
            fresh=True,
        )
        existing = dataset.manifest
    app = ms.create_mock_app(
        out_dir=paths["out"],
        db_path=paths["db"],
        sessions_dir=paths["sessions"],
        reports_dir=paths["reports"],
        auth_secret=args.auth_secret,
        ensure_dataset=False,
        reset=False,
        hydrate=not args.no_hydrate,
        audio_fallback=not args.no_audio_fallback,
        write_reports=not args.no_reports,
    )
    manifest = app.state.mock_manifest or existing
    print(
        ms.mock_banner(
            manifest,
            host=args.host,
            port=args.port,
            audio_fallback=not args.no_audio_fallback,
            hydrated=len(getattr(app.state, "mock_hydrated_sessions", []) or []),
        )
    )
    import uvicorn

    uvicorn.run(app, host=args.host, port=args.port, log_level=args.log_level)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m scripts.mock_data",
        description="颂钵后端 MOCK 数据 / 场景驱动 / 本地联调服务",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list", help="列出全部可驱动场景/边界流程")
    p_list.add_argument("--json", action="store_true")
    p_list.set_defaults(func=cmd_list)

    p_gen = sub.add_parser("generate", help="动态生成 mock 数据集（SQLite + JSON + 会话日志 + PDF）")
    _add_path_args(p_gen)
    p_gen.add_argument("--seed", type=int, default=md.DEFAULT_SEED, help="数据种子（默认 20260101）")
    p_gen.add_argument("--now", default=None, help="注入的当前时间（epoch 秒/毫秒或 ISO 8601，默认当前时刻）")
    p_gen.add_argument("--users", type=int, default=3, help="用户数量（默认 3）")
    p_gen.add_argument("--records-per-user", type=int, default=4, help="每用户记录数（默认 4）")
    p_gen.add_argument("--no-reports", action="store_true", help="不生成 PDF 报告")
    p_gen.add_argument("--json", action="store_true", help="输出 manifest JSON")
    p_gen.set_defaults(func=cmd_generate)

    p_reset = sub.add_parser("reset", help="清空 mock SQLite / 会话日志 / JSON / 报告")
    _add_path_args(p_reset)
    p_reset.add_argument("--force", action="store_true", help="目录名不含 mock 时也允许清理")
    p_reset.set_defaults(func=cmd_reset)

    p_info = sub.add_parser("info", help="查看已有 mock 数据集账号/令牌/会话摘要")
    _add_path_args(p_info)
    p_info.add_argument("--json", action="store_true")
    p_info.set_defaults(func=cmd_info)

    p_drive = sub.add_parser("drive", help="驱动场景并检查断言（进程内或真实 HTTP 服务）")
    p_drive.add_argument("--scenario", default="all", help="all 或逗号分隔的流程 key")
    p_drive.add_argument("--mode", choices=["in-process", "http"], default="in-process")
    p_drive.add_argument("--base-url", default="http://127.0.0.1:8005")
    p_drive.add_argument("--seed", type=int, default=md.FLOW_SEED)
    p_drive.add_argument("--json", action="store_true")
    p_drive.set_defaults(func=cmd_drive)

    p_smoke = sub.add_parser("smoke", help="跑关键 API 链路冒烟（默认临时目录内进程内）")
    p_smoke.add_argument("--base-url", default=None, help="对已启动的服务做冒烟（会写入一条 smoke-* 记录）")
    p_smoke.add_argument("--user", default="demo")
    p_smoke.add_argument("--seed", type=int, default=md.DEFAULT_SEED)
    p_smoke.add_argument("--now", default=None)
    p_smoke.add_argument("--json", action="store_true")
    p_smoke.set_defaults(func=cmd_smoke)

    p_serve = sub.add_parser("serve", help="启动本地 mock 服务（复用或生成 mock 数据集）")
    _add_path_args(p_serve)
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8005)
    p_serve.add_argument("--reset", action="store_true", help="启动前重置并重新生成 mock 数据集")
    p_serve.add_argument("--seed", type=int, default=None, help="显式指定种子（默认复用已有或 20260101）")
    p_serve.add_argument("--now", default=None, help="显式指定注入时间")
    p_serve.add_argument("--users", type=int, default=None)
    p_serve.add_argument("--records-per-user", type=int, default=None)
    p_serve.add_argument("--auth-secret", default=None, help="mock 令牌签名密钥（默认 SONGBO_AUTH_SECRET 或内置 mock 密钥）")
    p_serve.add_argument("--no-hydrate", action="store_true", help="启动时不回放种子会话到内存")
    p_serve.add_argument("--no-audio-fallback", action="store_true", help="关闭缺失音频的确定性 WAV 合成回退")
    p_serve.add_argument("--no-reports", action="store_true", help="生成数据集时不生成 PDF")
    p_serve.add_argument("--log-level", default="info")
    p_serve.set_defaults(func=cmd_serve)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args) or 0)


if __name__ == "__main__":
    raise SystemExit(main())
