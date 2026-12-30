"""通过 HTTP 跑完一次完整会话，打印状态时间线与追溯链路。

服务需先启动：
    cd D:\\大三项目组\\颂钵\\backend
    mamba run -n songbo-b uvicorn app.main:app --host 127.0.0.1 --port 8005 --reload

用法：
    mamba run -n songbo-b python -m scripts.demo_session
    mamba run -n songbo-b python -m scripts.demo_session --scenario steady
    mamba run -n songbo-b python -m scripts.demo_session --scenario motion_artifact
    mamba run -n songbo-b python -m scripts.demo_session --scenario sustained_tension --on-suggest decline
    mamba run -n songbo-b python -m scripts.demo_session --scenario recover_after_playback --stop-after 10
    mamba run -n songbo-b python -m scripts.demo_session --real-time --pace --port 8005
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import httpx

# 让 Windows 控制台尽量正确显示中文（cmd 建议先 chcp 65001）。
for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):  # pragma: no cover - 非 TTY 或已被重定向
        pass


def _show(value, fallback: str = "—") -> str:
    return fallback if value in (None, "") else str(value)


def run(args: argparse.Namespace) -> int:
    with httpx.Client(base_url=args.base_url, timeout=30.0) as client:
        # 0) 确认服务活着
        try:
            health = client.get("/api/health").json()
        except httpx.HTTPError:
            print(f"连不上 {args.base_url}，请先启动服务：", file=sys.stderr)
            print("  cd D:\\大三项目组\\颂钵\\backend", file=sys.stderr)
            print(
                "  mamba run -n songbo-b uvicorn app.main:app --host 127.0.0.1 "
                f"--port {args.port} --reload",
                file=sys.stderr,
            )
            return 1
        print(f"服务正常：{health['algorithmVersion']}  活动会话={health['live']}")

        # 1) 建会话
        session = client.post(
            "/api/sessions",
            json={
                "scenario": args.scenario,
                "profileId": args.profile,
                "demoMode": not args.real_time,
                "sourceMode": args.mode,
                "soundscapeVersion": args.soundscape_version,
                "operator": args.operator,
            },
        )
        if session.status_code >= 400:
            print(f"建会话失败：{session.status_code} {session.text}", file=sys.stderr)
            return 1
        session = session.json()
        sid = session["id"]
        print()
        print(
            f"会话 {sid}  场景={session['scenarioTitle']}  "
            f"画像={args.profile}  演示压缩={not args.real_time}"
        )
        print("-" * 78)

        # 2) 开始采集基线
        client.post(f"/api/sessions/{sid}/start")

        # 3) 推进会话
        last_state = ""
        accepted = False
        accepted_at: float | None = None
        steady_at: float | None = None
        stopped = False
        reason_shown = False
        unavailable_ticks = 0
        observe_for = args.observe or (180.0 if args.real_time else 60.0)
        max_ticks = 1200 if args.real_time else 400
        outcome = ""

        for _ in range(max_ticks):
            view = client.post(f"/api/sessions/{sid}/tick", json={"dt": 1.0}).json()
            t = view["clock"]
            if args.pace:
                time.sleep(1.0)

            if view["state"] != last_state:
                print(f"t={t:6.1f}s  {view['state']}")
                if (
                    view["state"] == "data_unavailable"
                    and view.get("qualityReason")
                    and not reason_shown
                ):
                    print(f"          原因：{view['qualityReason']}")
                    reason_shown = True
                if view["state"] == "steady" and steady_at is None:
                    steady_at = t
                last_state = view["state"]

            if view["state"] == "relaxation_suggested" and not accepted:
                accepted = True
                if args.on_suggest == "accept":
                    client.post(f"/api/sessions/{sid}/intervention", json={"action": "accept"})
                    accepted_at = t
                    print(f"          -> 用户点【播放】(声景 {view['interventionSeconds']}s)")
                elif args.on_suggest == "decline":
                    client.post(
                        f"/api/sessions/{sid}/intervention",
                        json={"action": "decline", "reason": "用户选择暂不播放"},
                    )
                    print("          -> 用户点【暂不播放】")
                else:
                    print("          -> 界面未响应（保持等待）")

            if (
                args.stop_after > 0
                and accepted_at is not None
                and not stopped
                and t - accepted_at >= args.stop_after
                and view["state"] == "intervention_running"
            ):
                client.post(
                    f"/api/sessions/{sid}/intervention",
                    json={"action": "stop", "reason": "用户主动停止"},
                )
                stopped = True
                print("          -> 用户点【停止】")

            if view.get("trend"):
                print(f"t={t:6.1f}s  复测结果：{view['trend']}")
                outcome = "retested"
                break

            unavailable_ticks = unavailable_ticks + 1 if view["state"] == "data_unavailable" else 0

            if unavailable_ticks >= 60 and not accepted:
                print("数据持续不可用，结束观察（预期：不触发播放）")
                outcome = "unavailable"
                break

            if view["state"] == "steady" and steady_at is not None and not accepted:
                if t - steady_at >= observe_for:
                    print(f"观察 {int(observe_for)}s 未出现播放建议（符合此类场景预期）")
                    outcome = "no-suggestion"
                    break

        if not outcome:
            print("已达本次观察上限，未得出结论")

        # 4) 追溯链路
        print("-" * 78)
        trace = client.get(f"/api/sessions/{sid}/trace").json()
        data_source = trace["dataSource"]
        print(
            f"数据来源 : {_show(data_source.get('sourceMode'))} / "
            f"场景={_show(data_source.get('scenario'))} / "
            f"算法={_show(data_source.get('algorithmVersion'))}"
        )
        print(f"触发原因 : {_show(trace['trigger'].get('reason'), '（本次未触发播放建议）')}")
        print(f"用户决定 : {_show(trace['userDecision'].get('action'))}")
        playback = trace.get("playback") or {}
        if playback.get("type"):
            payload = playback.get("payload") or {}
            print(
                f"播放记录 : {playback['type']}  进度={_show(payload.get('elapsedSeconds'))}s / "
                f"计划={_show(payload.get('plannedSeconds'))}s  "
                f"声景={_show(payload.get('soundscapeVersion'))}"
            )
        print(f"复测结果 : {_show(trace['retest'].get('trend'), '（本次未进入复测）')}")
        timeline = " -> ".join(item["to"] for item in trace["stateTimeline"])
        print(f"状态链路 : {timeline}")
        print()
        print(f"原始日志 : {args.base_url}/api/sessions/{sid}/export")
        print(f"追溯接口 : {args.base_url}/api/sessions/{sid}/trace")
        print(f"日志文件 : {Path('data') / 'sessions' / (sid + '.jsonl')}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="颂钵 B 组：走 HTTP 跑完一次完整会话")
    parser.add_argument("--port", type=int, default=8005)
    parser.add_argument("--base-url", default=None, help="默认 http://127.0.0.1:<port>")
    parser.add_argument("--scenario", default="recover_after_playback")
    parser.add_argument("--profile", default="S01")
    parser.add_argument("--mode", default="simulation", choices=["simulation", "radar", "radar_plus_simulation"])
    parser.add_argument("--on-suggest", default="accept", choices=["accept", "decline", "ignore"])
    parser.add_argument("--stop-after", type=float, default=0.0, help="接受后第 N 秒模拟用户点停止")
    parser.add_argument("--observe", type=float, default=0.0, help="稳态后再观察多少秒无建议就收工")
    parser.add_argument("--real-time", action="store_true", help="用真实时长（3 分钟基线等）")
    parser.add_argument("--pace", action="store_true", help="按 1 秒真实节奏推进")
    parser.add_argument("--soundscape-version", default="short-calm-v3")
    parser.add_argument("--operator", default="demo-session")
    args = parser.parse_args()
    if not args.base_url:
        args.base_url = f"http://127.0.0.1:{args.port}"
    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())
