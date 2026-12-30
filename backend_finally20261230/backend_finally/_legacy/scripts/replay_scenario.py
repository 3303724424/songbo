"""场景回放脚本：不起服务器，直接把一个场景跑完并打印判定时间线。

用于：
- 每周三联调前自测状态机；
- 验收"10 个固定场景可复现"；
- 生成会话日志（data/sessions/<id>.jsonl）供 D 组做跑测记录。

用法（在 backend 目录下）::

    mamba run -n songbo-b python -m scripts.replay_scenario --scenario sustained_tension
    mamba run -n songbo-b python -m scripts.replay_scenario --list
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import resolve  # noqa: E402
from app.datasource import FrameHub  # noqa: E402
from app.scenarios import SCENARIOS, get as get_scenario, get_profile  # noqa: E402
from app.schemas import InterventionAction, SessionCreateRequest, SessionState, SourceMode  # noqa: E402
from app.session import Session  # noqa: E402
from app.store import SessionLogStore  # noqa: E402

_MARKERS = {
    SessionState.BASELINE_COLLECTING: "采集个人基线",
    SessionState.STEADY: "持续监测",
    SessionState.RELAXATION_SUGGESTED: "询问是否播放",
    SessionState.INTERVENTION_RUNNING: "播放中",
    SessionState.POST_SESSION: "复测",
    SessionState.DATA_UNAVAILABLE: "数据不足",
    SessionState.ENDED: "结束",
}


def main() -> int:
    parser = argparse.ArgumentParser(description="颂钵 B 组场景回放")
    parser.add_argument("--scenario", default="sustained_tension")
    parser.add_argument("--profile", default="S01")
    parser.add_argument("--mode", default="simulation", choices=[m.value for m in SourceMode])
    parser.add_argument("--max-seconds", type=float, default=900.0)
    parser.add_argument("--dt", type=float, default=1.0)
    parser.add_argument("--demo", action="store_true", help="压缩基线/判定/播放时长")
    parser.add_argument("--on-suggest", default="accept", choices=["accept", "decline", "ignore"])
    parser.add_argument("--stop-after", type=float, default=None, help="接受后第 N 秒模拟用户点停止")
    parser.add_argument("--list", action="store_true", help="列出全部场景")
    args = parser.parse_args()

    if args.list:
        for key, sc in SCENARIOS.items():
            print(f"{key:<22} {sc.title}  |  {sc.expected}")
        return 0

    settings = resolve(args.demo)
    store = SessionLogStore(Path(__file__).resolve().parent.parent / "data" / "sessions")
    session = Session(
        session_id=f"replay-{args.scenario}",
        settings=settings,
        scenario=get_scenario(args.scenario),
        profile=get_profile(args.profile),
        store=store,
        source_mode=SourceMode(args.mode),
        hub=FrameHub() if args.mode != SourceMode.SIMULATION.value else None,
        seed=1234,
    )

    print(f"场景：{session.scenario.title} — {session.scenario.description}")
    print(f"预期：{session.scenario.expected}")
    print("-" * 72)

    session.start()
    last_state = None
    handled = False
    accepted_at = None
    stopped = False
    t = 0.0
    while t < args.max_seconds:
        view = session.tick(args.dt)
        t += args.dt
        if view.state is not last_state:
            print(f"t={t:7.1f}s  {view.state.value:<22} {_MARKERS.get(view.state, '')}")
            if view.state is SessionState.RELAXATION_SUGGESTED and not handled:
                handled = True
                if args.on_suggest == "accept":
                    session.intervention(InterventionAction.ACCEPT)
                    accepted_at = t
                    print(f"t={t:7.1f}s  → 用户确认播放（声景 {session.intervention_seconds}s）")
                elif args.on_suggest == "decline":
                    session.intervention(InterventionAction.DECLINE, reason="用户选择暂不播放")
                    print(f"t={t:7.1f}s  → 用户拒绝播放")
            last_state = view.state

        if (
            args.stop_after is not None
            and accepted_at is not None
            and not stopped
            and t - accepted_at >= args.stop_after
            and view.state is SessionState.INTERVENTION_RUNNING
        ):
            session.intervention(InterventionAction.STOP, reason="用户主动停止")
            stopped = True

        if view.state is SessionState.POST_SESSION and view.trend is not None:
            print(f"t={t:7.1f}s  复测结果：{view.trend.value}（样本 {len(session.retest_scores)}）")
            break

    print("-" * 72)
    print(f"日志：{store.path(session.id)}")
    print(f"事件数：{session.events_count}  建议次数：{session.suggestion_count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
