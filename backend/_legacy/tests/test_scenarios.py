"""10 个固定场景 + 文档第一阶段验收项的自动化校验。

对应文档第 4 节"验收"与第 9 节"第一阶段验收"里属于 B 组的部分：
- 10 个固定场景均可复现；
- 单次短时波动、体动或低质量数据不能触发播放；
- 持续紧张场景能稳定触发播放建议；
- 可追溯"数据来源 → 判断原因 → 播放内容 → 复测结果"。
"""

from __future__ import annotations

import time

import pytest

import app.outcome as oc
import app.scenarios as scal
from app.config import DEFAULT
from app.scenarios import get as get_scenario
from app.scenarios import get_profile
from app.schemas import (
    InterventionAction,
    SelfReportRequest,
    SessionCreateRequest,
    SessionState,
    SourceMode,
    TrendResult,
)
from app.simulator import Simulator


def _states(timeline):
    return [s for _, s in timeline]


def _first_time(timeline, state: SessionState):
    for t, s in timeline:
        if s is state:
            return t
    return None


# --------------------------------------------------------------- 平稳 / 波动 ----


def test_steady_never_suggests(run_scenario):
    session, timeline = run_scenario("steady", seconds=600)
    assert SessionState.RELAXATION_SUGGESTED not in _states(timeline)
    assert session.suggestion_count == 0
    assert SessionState.STEADY in _states(timeline)


def test_brief_fluctuation_does_not_trigger(run_scenario):
    """40 秒单次波动在 3 分钟判定窗口下不允许触发。"""
    session, timeline = run_scenario("brief_fluctuation", demo=False, seconds=600)
    assert SessionState.RELAXATION_SUGGESTED not in _states(timeline)
    assert session.suggestion_count == 0


def test_sustained_tension_triggers_once_demo(run_scenario):
    session, timeline = run_scenario("sustained_tension", seconds=300)
    assert SessionState.RELAXATION_SUGGESTED in _states(timeline)
    assert session.suggestion_count == 1
    # 只建议一次，不会连环打扰
    assert _states(timeline).count(SessionState.RELAXATION_SUGGESTED) == 1


def test_sustained_tension_waits_for_emotion_to_hold(run_scenario):
    """非演示参数下，要等非平静情绪**持续够久**才提示，不是一两帧就弹窗。

    v2.0.0 起触发条件从"压力分越线并持续 120 秒"改成"情绪成立并持续
    emotion_suggest_seconds（默认 60 秒）"，所以这里断言的是新参数，
    不再写死 115。实际还会多出约 40 秒，那是 15 秒平滑窗口填满 +
    情绪需要稳定跨过阈值的时间——这个额外延迟是正常的，不该被压掉。
    """
    session, timeline = run_scenario("sustained_tension", demo=False, seconds=600)
    suggest_at = _first_time(timeline, SessionState.RELAXATION_SUGGESTED)
    assert suggest_at is not None
    baseline_end = _first_time(timeline, SessionState.STEADY)
    assert baseline_end is not None
    need = session.settings.emotion_suggest_seconds
    assert suggest_at - baseline_end >= need - 5  # 允许 5s 采样误差


# --------------------------------------------------------------- 数据不可用 ----


@pytest.mark.parametrize("scenario", ["motion_artifact", "low_quality"])
def test_quality_failures_never_trigger(run_scenario, scenario):
    session, timeline = run_scenario(scenario, seconds=420)
    assert SessionState.DATA_UNAVAILABLE in _states(timeline)
    assert SessionState.RELAXATION_SUGGESTED not in _states(timeline)
    assert session.suggestion_count == 0


def test_disconnect_recovers(run_scenario):
    session, timeline = run_scenario("disconnect", seconds=300)
    states = _states(timeline)
    assert SessionState.DATA_UNAVAILABLE in states
    # 断连恢复后必须回到 steady
    assert states[-1] is SessionState.STEADY
    assert SessionState.RELAXATION_SUGGESTED not in states


def test_insufficient_baseline_blocks_all_judgement(run_scenario):
    session, timeline = run_scenario("insufficient_baseline", demo=False, seconds=400)
    states = _states(timeline)
    assert SessionState.DATA_UNAVAILABLE in states
    assert SessionState.STEADY not in states
    assert session.baseline is None
    assert session.suggestion_count == 0


# --------------------------------------------------------------- 用户操作分支 ----


def test_decline_returns_to_steady_and_cools_down(run_scenario):
    session, timeline = run_scenario("user_declines", seconds=420)
    assert SessionState.RELAXATION_SUGGESTED in _states(timeline)
    view = session.intervention(InterventionAction.DECLINE, reason="用户选择暂不播放")
    assert view.state is SessionState.STEADY
    # 冷却期内不再建议
    for _ in range(30):
        view = session.tick(1.0)
    assert view.state is SessionState.STEADY
    assert session.suggestion_count == 1


def test_decline_then_no_more_prompts_in_session(run_scenario):
    """用户明确拒绝后，本次会话不应再弹出播放询问。

    v0.2.0 拒绝只走普通冷却（演示 60s），持续紧张场景下会出现
    "刚点了不要、一分钟后又问一次"。现在一次拒绝即本会话静音。
    """
    session, _ = run_scenario("user_declines", seconds=200)
    assert session.suggestion_count == 1
    session.intervention(InterventionAction.DECLINE, reason="用户选择暂不播放")
    assert session.engine.silenced is True

    for _ in range(600):
        view = session.tick(1.0)
    assert session.suggestion_count == 1, "拒绝后又弹了建议"
    assert view.state is not SessionState.RELAXATION_SUGGESTED


# ------------------------------------------------------------ 数据不足可辨 ----


def test_four_unavailable_reasons_are_distinguishable(manager):
    """体动 / 低质量 / 断连 / 基线不可用必须各自可辨。

    四者都进 data_unavailable，但原因、门禁码、面板标题都要不同——
    否则现场看面板只会得到一句笼统的"数据不足"，没法判断该修什么。
    注意断连场景 20s 后会自己恢复，所以按"运行期间出现过哪些门禁"来判定。
    """
    expected = {
        "motion_artifact": "motion_artifact",
        "low_quality": "low_signal_quality",
        "disconnect": "device_not_connected",
        "insufficient_baseline": "baseline_unavailable",
    }
    seen_gate: dict[str, str] = {}
    seen_title: dict[str, str] = {}
    seen_reason: dict[str, str] = {}
    for scenario, gate in expected.items():
        session = manager.create(
            SessionCreateRequest(scenario=scenario, demoMode=True, seed=7)
        )
        session.start()
        gates: set[str] = set()
        titles: dict[str, str] = {}
        reasons: dict[str, str] = {}
        for _ in range(200):
            view = session.tick(1.0)
            gates.add(view.qualityGate.value)
            titles[view.qualityGate.value] = view.qualityGateTitle
            reasons[view.qualityGate.value] = view.qualityReason
        assert gate in gates, f"{scenario} 期间没出现过门禁 {gate}，实际 {sorted(gates)}"
        seen_gate[scenario] = gate
        seen_title[scenario] = titles[gate]
        seen_reason[scenario] = reasons[gate]
        assert "数据不足" not in titles[gate], f"{scenario} 还是笼统的「数据不足」"

    assert len(set(seen_gate.values())) == 4
    assert len(set(seen_title.values())) == 4, f"四类场景的标题有重复：{seen_title}"
    assert len(set(seen_reason.values())) == 4, f"四类场景的原因有重复：{seen_reason}"


def test_baseline_unavailable_says_so_not_signal_quality(run_scenario):
    """基线采不到时，报"基线不可用"，不能借逐帧的信号质量原因糊弄过去。"""
    session, _ = run_scenario("insufficient_baseline", demo=False, seconds=260)
    view = session.view()
    assert session.baseline is None
    assert view.qualityGate.value == "baseline_unavailable"
    assert "基线" in view.qualityReason


def test_post_session_stress_tracks_recovery(run_scenario):
    """复测期间的压力分必须跟着数据走，不能冻在触发值上。

    v0.2.0 的 ``_tick_post_session`` 没有回写 ``last_assessment``，
    于是整个复测期面板显示的都是触发那一刻的 4.66，
    趋势曲线是一条平线——"复测中压力分都是满的"就是这么来的。
    """
    session, _ = run_scenario("recover_after_playback", seconds=120)
    assert session.suggestion_count == 1
    trigger_score = session.last_assessment.stress_score
    assert trigger_score > 2.0

    session.intervention(InterventionAction.ACCEPT)
    scores: list[float] = []
    for _ in range(int(session.intervention_seconds * session.settings.session_rounds) + 40):
        view = session.tick(1.0)
        scores.append(view.stressScore)

    assert session.state in (SessionState.POST_SESSION, SessionState.ENDED)
    # 必须出现明显回落，而不是一直等于触发值
    assert min(scores) < trigger_score * 0.5, (
        f"复测期压力分没有回落：触发 {trigger_score}，最低 {min(scores)}"
    )
    assert len(set(scores)) > 1, "压力分是一条平线，说明没有按帧更新"


def test_intervention_keeps_assessing(run_scenario):
    """播放期间仍要按帧评估，否则趋势窗口停更、复测第一秒会跳变。"""
    session, _ = run_scenario("recover_after_playback", seconds=120)
    session.intervention(InterventionAction.ACCEPT)
    before = session.last_assessment
    for _ in range(10):
        session.tick(1.0)
    after = session.last_assessment
    assert after is not None and after is not before
    assert session.engine.smoothed_zscores(), "播放期间平滑窗口不能是空的"


def test_sustained_tension_zscores_do_not_saturate(run_scenario):
    """持续紧张时 z 不能全部撞上量程上限。

    尺度下限若按"传感器分辨力"给（呼吸 0.5、EDA 0.15），这个场景里
    四个指标会有三个顶到 z_clip=5.0，强度恒为 1.0、标签恒为同一个，
    面板看上去就是"所有数据都异常、怎么都不变"。
    """
    session, _ = run_scenario("sustained_tension", demo=False, seconds=520)
    view = session.view()
    assert view.zscoresClipped == [], f"这些指标撞到了量程上限：{view.zscoresClipped}"
    assert view.relaxationLevel <= 1, f"持续紧张却判成 {view.relaxationLabel}"
    assert view.relaxation < DEFAULT.relaxation_tense_max, "持续紧张应显著低于紧张线"


def test_scenario_declares_expected_emotions_and_coupling():
    """场景必须自带"预期档位 + 播放是否影响数据"的元信息。

    这是审核要的"信息标识"：缺了它，看到「持续紧张却复测无改善」时
    分不清是场景设定还是算法失效。
    """
    tension = scal.get("sustained_tension")
    assert tension.expected_emotions == ("tense", "slightly_tense")
    assert tension.playback_coupled is False
    assert tension.has_recovery_phase is False
    assert tension.data_note

    recover = scal.get("recover_after_playback")
    assert recover.playback_coupled is True
    assert recover.has_recovery_phase is True
    assert "不代表颂钵真实疗效" in recover.data_note


def test_trend_note_explains_decoupled_scenario(run_scenario):
    """播放与数据解耦的场景，复测结论必须解释清楚"这是预期，不是算法失效"。"""
    session, _ = run_scenario("sustained_tension", seconds=200)
    session.intervention(InterventionAction.ACCEPT)
    for _ in range(int(session.intervention_seconds * session.settings.session_rounds) + 40):
        view = session.tick(1.0)
    assert session.trend is TrendResult.NO_CLEAR_CHANGE
    note = view.trendNote
    assert note, "复测结论必须带人话解释"
    assert "解耦" in note or "脚本" in note
    assert "不代表算法失效" in note


def test_recover_scenario_trend_note_quantifies(run_scenario):
    """有恢复阶段的场景，结论要给出数字，而不是只说一句"更平稳"。"""
    session, _ = run_scenario("recover_after_playback", seconds=200)
    session.intervention(InterventionAction.ACCEPT)
    for _ in range(int(session.intervention_seconds * session.settings.session_rounds) + 40):
        view = session.tick(1.0)
    assert session.trend is TrendResult.STEADIER
    assert "低于触发时" in view.trendNote


# ------------------------------------------------------------ 结果评估 ----


def test_outcome_not_attempted_when_not_played(run_scenario):
    """没接受播放就没有复测，只能记"未播放，无法评估"。"""
    session, _ = run_scenario("user_declines", seconds=200)
    session.intervention(InterventionAction.DECLINE, reason="用户选择暂不播放")
    session.close("测试结束")
    outcome = session.outcome
    assert outcome is not None
    assert outcome.verdict == oc.OutcomeVerdict.NOT_ATTEMPTED
    assert outcome.stress_after is None
    assert outcome.needs_follow_up is False


def test_outcome_flags_persistent_tension(run_scenario):
    """播放后情绪一直挂在负面标签上 → 标注「未观察到改善」且 persistent_negative。"""
    session, _ = run_scenario("sustained_tension", seconds=200)
    session.intervention(InterventionAction.ACCEPT)
    for _ in range(int(session.intervention_seconds * session.settings.session_rounds) + 40):
        view = session.tick(1.0)
    outcome = session.outcome
    assert outcome is not None
    assert outcome.verdict == oc.OutcomeVerdict.NO_CLEAR_CHANGE
    assert outcome.persistent_negative is True
    assert outcome.negative_ratio >= 0.8
    assert any("紧张/偏紧" in r for r in outcome.reasons)
    assert view.outcomeVerdict == "no_clear_change"
    assert view.outcomeReasons


def test_simulation_outcome_is_never_conclusive(run_scenario):
    """模拟数据一律不可下结论——不能把脚本行为记成"这位用户没反应"。"""
    session, _ = run_scenario("sustained_tension", seconds=200)
    session.intervention(InterventionAction.ACCEPT)
    for _ in range(int(session.intervention_seconds * session.settings.session_rounds) + 40):
        session.tick(1.0)
    assert session.outcome.conclusive is False
    assert session.outcome.needs_follow_up is False, "模拟数据不该进待回看名单"
    assert "仅流程记录" in session.outcome.note or "不能用于评价用户" in session.outcome.note


def test_outcome_improved_for_recovery_scenario(run_scenario):
    session, _ = run_scenario("recover_after_playback", seconds=200)
    session.intervention(InterventionAction.ACCEPT)
    for _ in range(int(session.intervention_seconds * session.settings.session_rounds) + 40):
        session.tick(1.0)
    outcome = session.outcome
    assert outcome.verdict == oc.OutcomeVerdict.IMPROVED
    assert outcome.persistent_negative is False
    assert outcome.stress_after < outcome.stress_line


def test_outcome_logged_with_profile_and_scenario(run_scenario, manager):
    session, _ = run_scenario("sustained_tension", seconds=200)
    session.intervention(InterventionAction.ACCEPT)
    for _ in range(int(session.intervention_seconds * session.settings.session_rounds) + 40):
        session.tick(1.0)
    events = manager.store.read(session.id)
    logged = [e for e in events if e["type"] == "session_outcome"]
    assert len(logged) == 1, "结果只能落一次日志"
    payload = logged[0]["payload"]
    assert payload["profileId"] == "S01"
    assert payload["scenario"] == "sustained_tension"
    assert payload["conclusive"] is False
    assert "verdict" in payload


def test_accept_play_finish_and_stop_paths(run_scenario):
    session, timeline = run_scenario("recover_after_playback", seconds=300)
    view = session.intervention(InterventionAction.ACCEPT)
    assert view.state is SessionState.INTERVENTION_RUNNING
    # 播放满一整轮（单首 × 轮数）后自动进入复测
    for _ in range(int(session.intervention_seconds * session.settings.session_rounds) + 2):
        view = session.tick(1.0)
    assert view.state in (SessionState.POST_SESSION, SessionState.ENDED)

    for _ in range(20):
        view = session.tick(1.0)
    assert view.trend is TrendResult.STEADIER


def test_playback_advances_three_rounds(run_scenario):
    """一轮三首：每首到点换曲，第三首结束才进复测。

    换曲不能中断播放——中途任何一刻 state 都必须是 intervention_running，
    否则前端会收到"停止"信号把音频掐掉。
    """
    session, _ = run_scenario("sustained_tension", seconds=260)
    session.intervention(InterventionAction.ACCEPT)
    first = session.current_audio_id
    assert session.playback_round == 1
    assert first, "第一首必须锁定音频，否则前端没得播"

    per = int(session.intervention_seconds)

    for _ in range(per + 1):
        view = session.tick(1.0)
    assert view.state is SessionState.INTERVENTION_RUNNING, "换曲不该中断播放"
    assert view.playbackRound == 2
    second = session.current_audio_id
    assert second and second != first, "第二首应是另一条素材"

    for _ in range(per):
        view = session.tick(1.0)
    assert view.playbackRound == 3
    assert session.current_audio_id not in (first, second), "第三首不应重复前两首"

    for _ in range(per + 2):
        view = session.tick(1.0)
    assert view.state is SessionState.POST_SESSION
    assert len(view.roundLogs) == 3, "每首结束都要留一条节点评估"
    assert [r["round"] for r in view.roundLogs] == [1, 2, 3]


def test_round_logs_capture_level_and_stress(run_scenario):
    """节点评估要能回答"这一首期间是什么档位、压力多少"。"""
    session, _ = run_scenario("recover_after_playback", seconds=260)
    session.intervention(InterventionAction.ACCEPT)
    per = int(session.intervention_seconds)
    for _ in range(per + 1):
        session.tick(1.0)

    entry = session.round_logs[0]
    assert entry["round"] == 1
    assert entry["levelZh"] in ("紧张", "偏紧", "平和", "放松")
    assert 0.0 <= entry["stress"] <= 5.0
    assert entry["audioId"], "节点评估要记下这一首放的是哪条"
    assert entry["atSeconds"] >= per


def test_user_stop_leads_to_post_session(run_scenario):
    session, timeline = run_scenario("user_stops", seconds=200)
    session.intervention(InterventionAction.ACCEPT)
    for _ in range(5):
        session.tick(1.0)
    view = session.intervention(InterventionAction.STOP, reason="用户主动停止")
    assert view.state is SessionState.POST_SESSION
    assert session.stop_reason == "用户主动停止"


def test_pause_freezes_intervention_timer(run_scenario):
    session, _ = run_scenario("recover_after_playback", seconds=200)
    session.intervention(InterventionAction.ACCEPT)
    session.intervention(InterventionAction.PAUSE)
    before = session.intervention_elapsed
    for _ in range(10):
        session.tick(1.0)
    assert session.intervention_elapsed == before
    session.intervention(InterventionAction.RESUME)
    session.tick(1.0)
    assert session.intervention_elapsed > before


# --------------------------------------------------------------------- 日志 ----


def test_log_and_trace_are_traceable(run_scenario, manager):
    session, _ = run_scenario("recover_after_playback", seconds=400)
    session.intervention(InterventionAction.ACCEPT)
    for _ in range(int(session.intervention_seconds * session.settings.session_rounds) + 5):
        session.tick(1.0)
    for _ in range(20):
        session.tick(1.0)
    session.submit_self_report(SelfReportRequest(tension=3, comfort=8, willingness=9))

    events = manager.store.read(session.id)
    types = [e["type"] for e in events]
    for required in (
        "session_started",
        "baseline_completed",
        "intervention_suggested",
        "intervention_accepted",
        "playback_finished",
        "retest_completed",
        "self_report",
        "session_ended",
    ):
        assert required in types, f"日志缺少事件：{required}"

    trace = manager.trace(session.id)
    assert trace["dataSource"]["scenario"] == "recover_after_playback"
    assert trace["dataSource"]["algorithmVersion"]
    assert trace["trigger"]["reason"]
    assert trace["userDecision"]["action"] == "intervention_accepted"
    assert trace["playback"]["type"] == "playback_finished"
    assert trace["retest"]["trend"]
    assert trace["selfReport"]["comfort"] == 8


def test_result_wording_is_limited_to_three_phrases(run_scenario):
    """结果页只允许三种表述，禁止诊断性结论。"""
    allowed = {t.value for t in TrendResult}
    assert allowed == {"趋势更平稳", "未观察到明显变化", "数据不足"}


def test_field_source_marking_never_lies(manager):
    """混合模式下逐字段标来源：雷达测到的标 radar，模拟补的必须标 simulation。"""
    import time

    from app.scenarios import get as get_scenario, get_profile
    from app.schemas import SessionCreateRequest, SourceMode
    from app.simulator import Simulator

    session = manager.create(
        SessionCreateRequest(
            scenario="steady", demoMode=True, sourceMode="radar_plus_simulation", seed=7
        )
    )
    radar = Simulator(
        get_profile("S01"),
        get_scenario("steady"),
        source_mode=SourceMode.RADAR_PLUS_SIMULATION,
        seed=11,
    )
    session.start()
    for _ in range(40):
        radar.advance(1.0, set())
        manager.hub.push(radar.frame(), time.monotonic())
        session.tick(1.0)

    events = [e for e in manager.store.read(session.id) if e["type"] == "frame"]
    assert events
    checked = 0
    for event in events:
        sources = event["payload"].get("fieldSources")
        if not sources:
            continue
        checked += 1
        assert sources["respBpm"] == "radar"
        assert sources["hrvRmssd"] in ("simulation", "missing")
        assert sources["edaUs"] in ("simulation", "missing")
    assert checked > 0


def test_scenarios_listing_has_ten(run_scenario):
    from app.scenarios import SCENARIOS

    assert len(SCENARIOS) == 10


# =============================================== 情绪驱动播放（v2.0.0）====
def test_calm_never_triggers_playback(run_scenario):
    """平和档不主动提示：平稳场景跑满 10 分钟也不该出现弹窗。

    这是需求里最硬的一条——平静是"没事"，不是"轻度异常"，
    不能走兜底逻辑弹窗，也不能给出候选音频。
    """
    session, timeline = run_scenario("steady", demo=False, seconds=600)
    assert SessionState.RELAXATION_SUGGESTED not in _states(timeline)
    assert session.suggestion_count == 0
    assert session.emotion is not None
    assert session.emotion.level >= 2, f"平稳场景判成了 {session.emotion.display}"
    # 平和档仍可播放（给候选），但不应主动弹窗
    assert session.emotion.suggest is False
    assert session.recommendations is not None
    # 平和档仍给候选（用户可手动播），只是不主动弹窗打扰
    assert session.recommendations.items, "平和档应给出候选，供手动播放"
    assert all(i.level == 1 for i in session.recommendations.items), (
        f"平和档应给 D1，实际 {[i.level for i in session.recommendations.items]}"
    )


def test_suggest_reason_names_emotion_before_audio(run_scenario):
    """提示语必须**先说情绪**，再说要不要播。

    「程序要先告知是哪种情绪，再从对应情绪分类中播放」——顺序是需求的一部分，
    写成"建议播放某某音频"而不说为什么，等于跳过了用户最关心的信息。
    """
    session, timeline = run_scenario("sustained_tension", seconds=200)
    assert SessionState.RELAXATION_SUGGESTED in _states(timeline)
    reason = session.suggest_reason
    assert reason, "触发时必须留下可读的提示语"
    assert "检测到持续" in reason
    assert session.emotion is not None
    assert session.emotion.display in reason, f"提示语里没有情绪名：{reason}"


def test_triggered_recommendation_matches_detected_emotion(run_scenario):
    """触发时给出的音频必须来自判定情绪的同一分类。

    「先告知情绪，再从对应分类播放」的端到端断言：
    判成什么，候选就必须全是那一类，一条都不能串。
    """
    session, timeline = run_scenario("sustained_tension", seconds=200)
    assert SessionState.RELAXATION_SUGGESTED in _states(timeline)
    view = session.view()
    assert view.recommendedAudioId, "触发时必须有可播音频"
    levels = {item["level"] for item in view.recommendations}
    assert levels == {3}, f"紧张时应只给 D3（最深），实际 {levels}"


def test_emotion_sustain_timer_resets_on_label_change(run_scenario):
    """情绪一变就重新计时，避免两次短促波动被累加成一次触发。"""
    session, _ = run_scenario("sustained_tension", seconds=200)
    assert session.emotion is not None and session.emotion.play_sound

    # 若已进入"等待用户决定"，监测逻辑会提前 return（不重复建议），
    # 先退出该状态，才能验证计时逻辑本身。
    if session.state is SessionState.RELAXATION_SUGGESTED:
        session.intervention(InterventionAction.DECLINE, reason="测试：退出等待态")

    # 制造"某情绪已持续 100 秒"的假象，再把标签改成别的 → 计时必须归零
    session.emotion_run_label = "no_such_level"
    session.emotion_run_start = session.clock - 100.0
    session.tick(1.0)
    assert session.emotion_run_label == session.emotion.label, "档位应被刷新为当前档"
    assert session.view().relaxationSustainedSeconds < 5.0, "档位切换后计时必须重来"


def test_view_exposes_play_sound_and_countdown(run_scenario):
    """面板要能区分「平静无需音声」和「还差几秒才提示」。"""
    session, _ = run_scenario("steady", demo=False, seconds=200)
    view = session.view()
    assert view.relaxationSuggest is False
    assert view.relaxationSuggestAfterSeconds > 0
    # 平静下计时必须归零，否则面板会显示"已持续 N 秒"却什么都不做
    assert view.relaxationSustainedSeconds == 0.0
