"""8 个仅心率场景的验收测试。"""

from __future__ import annotations

from app.scenarios import SCENARIOS, get as get_scenario
from app.schemas import InterventionAction, SessionState, SourceMode
from app.simulator import Simulator


EXPECTED_KEYS = (
    "steady",
    "heart_rate_high",
    "heart_rate_low",
    "high_recover_after_playback",
    "low_recover_after_playback",
    "motion_artifact",
    "low_quality",
    "disconnect",
)


def _states(timeline):
    return [state for _, state in timeline]


def test_exactly_eight_heart_rate_scenarios():
    assert tuple(SCENARIOS) == EXPECTED_KEYS
    assert len(SCENARIOS) == 8


def test_scenario_owns_its_baseline_heart_rate():
    assert get_scenario("steady").baseline_heart_rate_bpm == 70.0


def test_simulator_frame_only_has_heart_rate_physiology():
    sim = Simulator(get_scenario("steady"), seed=7)
    frame = sim.frame().model_dump()
    assert "heartRateBpm" in frame
    physiological_fields = [key for key in frame if key.endswith("Bpm") or key.endswith("Us")]
    assert physiological_fields == ["heartRateBpm"]
    assert frame["fieldSources"] == {"heartRateBpm": "simulation"}


def test_steady_never_suggests(run_scenario):
    session, timeline = run_scenario("steady", seconds=180)
    assert SessionState.RELAXATION_SUGGESTED not in _states(timeline)
    assert session.suggestion_count == 0


def test_sustained_high_is_always_above_120_and_suggests(run_scenario):
    session, timeline = run_scenario("heart_rate_high", seconds=180)
    assert SessionState.RELAXATION_SUGGESTED in _states(timeline)
    assert session.emotion is not None and session.emotion.label == "agitated"
    samples = []
    sim = Simulator(get_scenario("heart_rate_high"), seed=7)
    sim._index = 1
    for _ in range(100):
        samples.append(sim.frame().heartRateBpm)
        sim.advance(1.0, set())
    assert all(value is not None and value > 120 for value in samples)


def test_sustained_low_is_always_below_60_and_suggests(run_scenario):
    session, timeline = run_scenario("heart_rate_low", seconds=180)
    assert SessionState.RELAXATION_SUGGESTED in _states(timeline)
    assert session.emotion is not None and session.emotion.label == "low"
    samples = []
    sim = Simulator(get_scenario("heart_rate_low"), seed=7)
    sim._index = 1
    for _ in range(100):
        samples.append(sim.frame().heartRateBpm)
        sim.advance(1.0, set())
    assert all(value is not None and value < 60 for value in samples)


def test_sustained_high_and_low_play_until_user_stops(run_scenario):
    for key in ("heart_rate_high", "heart_rate_low"):
        session, _ = run_scenario(key, seconds=180)
        assert session.scenario.continuous_playback_until_stopped is True
        session.intervention(InterventionAction.ACCEPT)
        # 按当前配置进入周期复测；复测时前端保持音频播放。
        for _ in range(int(session.settings.continuous_playback_retest_interval_seconds) - 1):
            session.tick(1.0)
        assert session.state is SessionState.INTERVENTION_RUNNING
        session.tick(1.0)
        assert session.state is SessionState.INTERVENTION_RETESTING
        assert session.continuous_retest_cycle == 1

        # 本场景持续保持异常，复测完成后应恢复播放，而不是结束本次干预。
        for _ in range(int(session.settings.post_session_retest_seconds)):
            session.tick(1.0)
        assert session.state is SessionState.INTERVENTION_RUNNING

        # 用户主动停止则退出周期复测循环，转入原有的最终复测流程。
        session.intervention(InterventionAction.STOP)
        assert session.state is SessionState.POST_SESSION


def test_voice_guide_does_not_consume_singing_bowl_time(run_scenario):
    session, _ = run_scenario("high_recover_after_playback", seconds=180)
    session.intervention(InterventionAction.ACCEPT, with_voice_guide=True)
    assert session.state is SessionState.INTERVENTION_GUIDING

    for _ in range(45):
        session.tick(1.0)
    assert session.state is SessionState.INTERVENTION_GUIDING
    assert session.intervention_elapsed == 0.0

    session.intervention(InterventionAction.RESUME)
    assert session.state is SessionState.INTERVENTION_RUNNING
    session.tick(1.0)
    assert session.intervention_elapsed == 1.0


def test_high_recovery_scene_uses_high_audio_and_returns_to_calm(run_scenario):
    session, timeline = run_scenario("high_recover_after_playback", seconds=160)
    assert SessionState.RELAXATION_SUGGESTED in _states(timeline)
    assert session.emotion is not None and session.emotion.label == "agitated"
    assert session.recommendations is not None
    assert session.recommendations.top is not None
    assert session.recommendations.top.folder == "13-30Hz拍频"
    session.intervention(InterventionAction.ACCEPT)
    for _ in range(70):
        session.tick(1.0)
    assert session.last_frame is not None
    assert 60 <= session.last_frame.heartRateBpm <= 100


def test_low_recovery_scene_uses_down_audio_and_returns_to_calm(run_scenario):
    session, timeline = run_scenario("low_recover_after_playback", seconds=160)
    assert SessionState.RELAXATION_SUGGESTED in _states(timeline)
    assert session.emotion is not None and session.emotion.label == "low"
    assert session.recommendations is not None
    assert session.recommendations.top is not None
    assert session.recommendations.top.folder == "0.5-4Hz拍频"
    session.intervention(InterventionAction.ACCEPT)
    for _ in range(70):
        session.tick(1.0)
    assert session.last_frame is not None
    assert 60 <= session.last_frame.heartRateBpm <= 100


def test_motion_scene_is_unavailable(run_scenario):
    session, timeline = run_scenario("motion_artifact", seconds=120)
    assert SessionState.DATA_UNAVAILABLE in _states(timeline)
    assert session.view().qualityGate.value == "motion_artifact"


def test_low_quality_returns_required_unjudgeable_text(run_scenario):
    session, timeline = run_scenario("low_quality", seconds=120)
    assert SessionState.DATA_UNAVAILABLE in _states(timeline)
    view = session.view()
    assert view.judgementName == "不可判定场景"
    assert view.qualityGateTitle == "不可判定场景"
    assert view.ratingMessage == "本次评级未生成：输入信号不足"
    assert view.qualityReason == "本次评级未生成：输入信号不足"


def test_disconnect_returns_required_unjudgeable_text(run_scenario):
    session, timeline = run_scenario("disconnect", seconds=120)
    assert SessionState.DATA_UNAVAILABLE in _states(timeline)
    view = session.view()
    assert view.judgementName == "不可判定场景"
    assert view.qualityGateTitle == "不可判定场景"
    assert view.ratingMessage == "本次评级未生成：数据没取全"
    assert view.qualityReason == "本次评级未生成：数据没取全"


def test_radar_source_marks_only_heart_rate():
    sim = Simulator(get_scenario("steady"), source_mode=SourceMode.RADAR, seed=7)
    assert sim.frame().fieldSources == {"heartRateBpm": "radar"}
