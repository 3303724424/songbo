"""生命体征报警的专项测试。

覆盖四类容易出错的地方：
1. 确认窗口——单帧尖峰不能报警；
2. 清除回差——回到阈值附近不能立刻解除；
3. 数据中断——不能把"没数据"当成"已恢复"；
4. 通道独立——拒绝播放的静音不能压掉报警。
"""

from __future__ import annotations

from app.alarm import ALARM_DISCLAIMER, AlarmMonitor, AlarmSeverity
from app.config import DEFAULT
from app.manager import SessionManager
from app.schemas import SessionCreateRequest, SessionState, VitalFrame


def _frame(hr: float | None, hrv: float | None, *, quality: float = 95.0) -> VitalFrame:
    return VitalFrame(
        timestamp=1_700_000_000_000,
        heartRateBpm=hr,
        hrvRmssd=hrv,
        motionLevel=0.05,
        signalQuality=quality,
    )


class _Feeder:
    def __init__(self) -> None:
        self.monitor = AlarmMonitor(DEFAULT)
        self.t = 0.0

    def feed(self, hr, hrv, seconds: int, *, valid: bool = True):
        events = []
        for _ in range(seconds):
            self.t += 1.0
            events += self.monitor.update(hr, hrv, valid, self.t, 1.0)
        return events


def test_critical_high_needs_three_consecutive_seconds():
    f = _Feeder()
    f.feed(155, 30, 2)
    assert f.monitor.snapshot().active is False, "两秒不该报警"

    events = f.feed(155, 30, 1)
    snap = f.monitor.snapshot()
    assert snap.active is True
    assert snap.severity is AlarmSeverity.CRITICAL
    assert snap.title == "心率过高"
    assert snap.count == 1
    assert [e.kind for e in events] == ["triggered"]
    assert "155" in snap.reasons[0]
    assert "已持续 3 秒" in snap.reasons[0]
    assert "胸痛" in snap.advice


def test_single_spike_does_not_alarm():
    f = _Feeder()
    f.feed(160, 25, 1)
    f.feed(78, 40, 30)
    assert f.monitor.snapshot().active is False


def test_warning_high_waits_ten_seconds():
    f = _Feeder()
    f.feed(125, 30, 9)
    assert f.monitor.snapshot().active is False
    f.feed(125, 30, 1)
    snap = f.monitor.snapshot()
    assert snap.active is True
    assert snap.severity is AlarmSeverity.WARNING
    assert snap.title == "心率偏高"


def test_critical_low_triggers():
    f = _Feeder()
    f.feed(38, 30, 3)
    snap = f.monitor.snapshot()
    assert snap.active is True
    assert snap.severity is AlarmSeverity.CRITICAL
    assert snap.title == "心率过低"
    assert "晕厥" in snap.advice


def test_hrv_low_reports_only_critical_not_duplicate_warning():
    """HRV 7 同时命中极低与偏低，但理由里只能出现一条。"""
    f = _Feeder()
    f.feed(75, 7, 12)
    snap = f.monitor.snapshot()
    assert snap.active is True
    assert snap.title == "HRV 极低"
    assert len(snap.reasons) == 1, f"出现了重复理由：{snap.reasons}"
    assert snap.active_rule_ids == ["hrv_critical_low"]


def test_hrv_high_is_flagged_as_artifact_not_relaxation():
    f = _Feeder()
    f.feed(75, 220, 10)
    snap = f.monitor.snapshot()
    assert snap.active is True
    assert snap.title == "HRV 异常偏高"
    assert "伪影" in snap.message
    assert "不能当作放松良好" in snap.message


def test_clear_needs_hysteresis_and_eight_seconds():
    f = _Feeder()
    f.feed(155, 30, 3)
    assert f.monitor.snapshot().active is True

    # 145 已低于 150，但仍在清除线 140 之上：报警应保持。
    f.feed(145, 30, 8)
    assert f.monitor.snapshot().active is True, "回到阈值附近不能立刻解除"

    # 135 低于 140，再稳定 8 秒才解除。
    f.feed(135, 30, 7)
    assert f.monitor.snapshot().active is True
    events = f.feed(135, 30, 1)
    assert f.monitor.snapshot().active is False
    assert [e.kind for e in events] == ["cleared"]


def test_invalid_data_freezes_alarm_and_marks_stale():
    f = _Feeder()
    f.feed(155, 30, 3)
    assert f.monitor.snapshot().active is True

    f.feed(None, None, 12, valid=False)
    snap = f.monitor.snapshot()
    assert snap.active is True, "数据中断不能自动解除报警"
    assert snap.data_stale is True

    # 有效数据回来后先从 135 稳定 8 秒才解除
    f.feed(135, 30, 8)
    assert f.monitor.snapshot().active is False


def test_acknowledge_only_silences_not_clears():
    f = _Feeder()
    f.feed(155, 30, 3)
    event = f.monitor.acknowledge(f.t)
    assert event is not None and event.kind == "acknowledged"
    snap = f.monitor.snapshot()
    assert snap.acknowledged is True
    assert snap.active is True, "确认不能解除报警"

    # 再次确认不重复产生事件
    assert f.monitor.acknowledge(f.t) is None


def test_escalation_requires_reacknowledge():
    f = _Feeder()
    f.feed(125, 30, 10)  # 警戒
    f.monitor.acknowledge(f.t)
    assert f.monitor.snapshot().acknowledged is True

    events = f.feed(155, 30, 3)  # 升到危急
    snap = f.monitor.snapshot()
    assert snap.severity is AlarmSeverity.CRITICAL
    assert snap.acknowledged is False, "升级后必须重新确认"
    assert any(e.kind == "escalated" for e in events)
    assert snap.count == 1, "升级属于同一次报警，不重复计数"


def test_disclaimer_is_exposed():
    snap = _Feeder().monitor.snapshot()
    assert snap.disclaimer == ALARM_DISCLAIMER
    assert "不构成诊断" in snap.disclaimer


# ------------------------------------------------------------ 会话集成 ----


def _new_session(manager: SessionManager):
    session = manager.create(
        SessionCreateRequest(scenario="steady", demoMode=True, profileId="S01", seed=7)
    )
    session.start()
    return session


def test_session_surfaces_alarm_during_baseline(manager: SessionManager):
    """基线期也要报警：危险不会等基线建完才发生。"""
    session = _new_session(manager)
    holder = {"frame": _frame(160, 30)}
    session._acquire_frame = lambda: holder["frame"]  # type: ignore[method-assign]

    view = None
    for _ in range(4):
        view = session.tick(1.0)
    assert view is not None
    assert view.state is SessionState.BASELINE_COLLECTING
    assert view.alarmActive is True
    assert view.alarmSeverity == "critical"
    assert view.alarmTitle == "心率过高"
    assert view.alarmReasons
    assert view.alarmRulesVersion == "alarm-rules-1.0.0"
    assert view.alarmDisclaimer

    acked = session.acknowledge_alarm()
    assert acked.alarmAcknowledged is True
    assert acked.alarmActive is True

    holder["frame"] = _frame(100, 30)
    for _ in range(9):
        view = session.tick(1.0)
    assert view.alarmActive is False


def test_alarm_bypasses_decline_silence(manager: SessionManager):
    """用户拒绝的是播放建议，不是"别告诉我心率 160"。"""
    session = _new_session(manager)
    session.engine.silenced = True
    session.engine.decline_count = 1
    session._acquire_frame = lambda: _frame(160, 30)  # type: ignore[method-assign]

    view = None
    for _ in range(4):
        view = session.tick(1.0)
    assert view.alarmActive is True
    assert view.alarmSeverity == "critical"


def test_critical_alarm_pauses_playback(manager: SessionManager):
    session = _new_session(manager)
    session.state = SessionState.INTERVENTION_RUNNING
    session._acquire_frame = lambda: _frame(160, 30)  # type: ignore[method-assign]

    for _ in range(4):
        session.tick(1.0)
    assert session.intervention_paused is True

    events = manager.store.read(session.id)
    assert any(e["type"] == "intervention_paused_by_alarm" for e in events)
