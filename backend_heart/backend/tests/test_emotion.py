"""仅心率三分类与推荐链路验收。"""

from __future__ import annotations

from app.config import DEFAULT
from app.emotion import (
    EMOTION_LABEL_ORDER,
    analyse,
    find_forbidden_words,
    load_catalog,
    load_rules,
    recommend,
    validate_rules,
)
from app.schemas import METRIC_FIELDS


def _analyse(bpm: float, hr_z: float = 0.0, **kwargs):
    return analyse(
        {"heartRateBpm": hr_z},
        DEFAULT,
        heart_rate_bpm=bpm,
        **kwargs,
    )


def test_rules_and_catalog_are_self_consistent():
    assert validate_rules(load_rules(), load_catalog()) == []


def test_only_heart_rate_participates_in_assessment():
    assert DEFAULT.required_metrics == ("heartRateBpm",)
    assert "hrvRmssd" in METRIC_FIELDS  # 硬件分支新增，旧模拟分支仍仅使用心率。
    baseline = analyse(
        {"heartRateBpm": 0.0},
        DEFAULT,
        heart_rate_bpm=80.0,
    )
    assert baseline.label == "calm"
    assert all(driver["metric"] == "heartRateBpm" for driver in baseline.drivers)


def test_label_set_is_exactly_three_states():
    assert EMOTION_LABEL_ORDER == ("agitated", "calm", "low")
    rules = load_rules()
    assert set(rules.labels) == set(EMOTION_LABEL_ORDER)
    assert {label.display for label in rules.labels.values()} == {"躁动", "平静", "低缓"}


def test_absolute_bpm_boundaries():
    assert _analyse(59.9).label == "low"
    assert _analyse(60.0).label == "calm"
    assert _analyse(80.0).label == "calm"
    assert _analyse(95.0).label == "calm"
    assert _analyse(100.0).label == "agitated"
    assert _analyse(100.1).label == "agitated"


def test_relative_personal_baseline_does_not_override_bpm_classification():
    assert _analyse(80.0, 5.0).label == "calm"
    assert _analyse(80.0, -5.0).label == "calm"


def test_state_vector_contains_only_heart_rate_contribution():
    calm = _analyse(80.0)
    assert set(calm.vector.zscores) == {"heartRateBpm"}


def test_hysteresis_prevents_boundary_flicker():
    assert _analyse(99.0, previous_label="agitated").label == "agitated"
    assert _analyse(61.0, previous_label="low").label == "low"
    assert _analyse(98.0, previous_label="calm").label == "calm"
    assert _analyse(101.0, previous_label="calm").label == "agitated"


def test_only_calm_does_not_play():
    assert _analyse(80.0).play_sound is False
    assert _analyse(105.0).play_sound is True
    assert _analyse(55.0).play_sound is True
    assert recommend(_analyse(80.0), DEFAULT).items == []


def test_agitated_and_low_have_recommendations():
    agitated = recommend(_analyse(105.0), DEFAULT, limit=3)
    low = recommend(_analyse(55.0), DEFAULT, limit=3)
    assert len(agitated.items) == 3
    assert len(low.items) == 3
    assert {item.emotion for item in agitated.items} == {"high"}
    assert {item.emotion for item in low.items} == {"down"}
    for item in agitated.items + low.items:
        assert item.playback["loop"] is False
        assert item.playback["autoContinueSameType"] is True
        assert item.folder in {"0.5-4Hz拍频", "4-8Hz拍频", "8-13Hz拍频", "13-30Hz拍频"}


def test_recommendation_strength_changes_with_heart_rate_distance():
    mild_high = recommend(_analyse(101.0), DEFAULT, limit=1).top
    severe_high = recommend(_analyse(130.0), DEFAULT, limit=1).top
    mild_low = recommend(_analyse(59.0), DEFAULT, limit=1).top
    severe_low = recommend(_analyse(45.0), DEFAULT, limit=1).top

    assert mild_high is not None and severe_high is not None
    assert mild_low is not None and severe_low is not None
    assert mild_high.audio_id != severe_high.audio_id
    assert mild_low.audio_id != severe_low.audio_id
    assert mild_high.state_severity < severe_high.state_severity
    assert mild_low.state_severity < severe_low.state_severity
    assert mild_high.heart_rate_bpm == 101.0
    assert severe_low.heart_rate_bpm == 45.0


def test_preferred_audio_bonus_stabilizes_adjacent_frames():
    first = recommend(_analyse(105.0), DEFAULT, limit=1).top
    assert first is not None
    next_frame = recommend(
        _analyse(105.5),
        DEFAULT,
        limit=1,
        preferred_audio_id=first.audio_id,
    ).top
    assert next_frame is not None
    assert next_frame.audio_id == first.audio_id
    assert any("避免频繁切换" in reason for reason in next_frame.rationale)


def test_explanation_mentions_only_heart_rate_evidence():
    result = _analyse(105.0, 1.5)
    assert "心率" in result.rule


def test_empty_input_is_unavailable_safe_fallback():
    result = analyse({}, DEFAULT)
    assert result.label == "calm"
    assert result.confidence == 0.0
    assert result.play_sound is False


def test_copy_and_recommendations_avoid_forbidden_words():
    for emotion in (_analyse(55.0), _analyse(80.0), _analyse(105.0)):
        result = recommend(emotion, DEFAULT)
        texts = [emotion.summary, emotion.rule]
        texts += [item.title for item in result.items]
        texts += [reason for item in result.items for reason in item.rationale]
        assert find_forbidden_words(texts) == []
