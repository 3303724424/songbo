"""结果评估：双证据判定（压力分 + 放松度）与置信度。"""

from __future__ import annotations

from app.config import DEFAULT
from app.outcome import OutcomeVerdict, evaluate
from app.schemas import SourceMode, TrendResult


def _run(**overrides):
    base = dict(
        settings=DEFAULT,
        played=True,
        trend=TrendResult.STEADIER,
        trigger_score=3.0,
        stress_before=3.0,
        relaxation_before=-2.5,
        relaxation_after=0.2,
        retest_scores=[0.5, 0.6, 0.4, 0.5, 0.5],
        post_playback_labels=["balanced"] * 5,
        source_mode=SourceMode.SIMULATION,
        playback_coupled=True,
        has_recovery_phase=True,
    )
    base.update(overrides)
    return evaluate(**base)


def test_improved_requires_both_stress_and_relaxation():
    outcome = _run()
    assert outcome.verdict == OutcomeVerdict.IMPROVED
    assert outcome.relaxation_delta == 2.7
    assert outcome.confidence >= 0.6
    assert any("放松度由" in r for r in outcome.reasons)


def test_stress_passes_but_relaxation_flat_is_no_change():
    """压力分降到线以下、但放松度几乎没动，不能算改善。"""
    outcome = _run(relaxation_after=-2.45)  # Δ = 0.05 < 0.2
    assert outcome.verdict == OutcomeVerdict.NO_CLEAR_CHANGE
    assert outcome.relaxation_delta == 0.05
    assert any("未达到" in r and "放松度" in r for r in outcome.reasons)
    assert any("压力分已达标" in r for r in outcome.reasons)


def test_both_evidence_fail_is_no_change():
    outcome = _run(
        retest_scores=[2.5, 2.6, 2.4, 2.5, 2.5],
        relaxation_after=-2.6,
        post_playback_labels=["tense"] * 5,
    )
    assert outcome.verdict == OutcomeVerdict.NO_CLEAR_CHANGE
    assert any("未降到判定线" in r for r in outcome.reasons)
    assert any("未达到" in r for r in outcome.reasons)
    # 两路都说没改善，证据一致性高
    assert outcome.confidence >= 0.6


def test_without_relaxation_data_falls_back_to_stress_only():
    outcome = _run(relaxation_before=None, relaxation_after=None)
    assert outcome.verdict == OutcomeVerdict.IMPROVED
    assert outcome.relaxation_delta is None
    assert outcome.confidence < 0.7  # 只有单路证据，置信度更低


def test_not_played_is_not_attempted():
    outcome = _run(played=False)
    assert outcome.verdict == OutcomeVerdict.NOT_ATTEMPTED
    assert outcome.confidence == 0.0
    assert outcome.needs_follow_up is False


def test_insufficient_trend_is_not_evaluated():
    outcome = _run(trend=TrendResult.INSUFFICIENT_DATA, retest_scores=[0.5])
    assert outcome.verdict == OutcomeVerdict.INSUFFICIENT_DATA
    assert outcome.confidence == 0.0


def test_conclusive_only_for_radar():
    sim = _run()
    radar = _run(source_mode=SourceMode.RADAR)
    assert sim.conclusive is False
    assert radar.conclusive is True
    # 模拟数据的改善也只是流程记录
    assert sim.verdict == OutcomeVerdict.IMPROVED
    assert "模拟数据" in sim.note
