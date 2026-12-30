"""pytest 夹具：所有测试都在临时目录里跑，不污染 data/。"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.manager import SessionManager  # noqa: E402
from app.schemas import SessionCreateRequest, SessionState  # noqa: E402


@pytest.fixture()
def manager(tmp_path: Path) -> SessionManager:
    return SessionManager(log_dir=tmp_path / "sessions")


@pytest.fixture()
def run_scenario(manager: SessionManager):
    """跑一个场景到指定时长，返回 (session, 状态时间线)。"""

    def _run(
        scenario: str,
        *,
        demo: bool = True,
        profile: str = "S01",
        mode: str = "simulation",
        seconds: float = 600.0,
        dt: float = 1.0,
    ):
        req = SessionCreateRequest(
            scenario=scenario, demoMode=demo, profileId=profile, sourceMode=mode, seed=7
        )
        session = manager.create(req)
        session.start()
        timeline: list[tuple[float, SessionState]] = []
        t = 0.0
        while t < seconds:
            view = session.tick(dt)
            t += dt
            if not timeline or timeline[-1][1] is not view.state:
                timeline.append((round(t, 1), view.state))
            if view.state is SessionState.ENDED:
                break
        return session, timeline

    return _run
