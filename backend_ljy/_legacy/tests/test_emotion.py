"""放松程度判定 + 互补推荐的自动化验收（v3.0.0）。

三条口径：

1. **只用心率与 HRV**：relaxation = −(0.65·z_HRV + 0.35·z_HR)，
   z 是「不利方向为正」的稳健 z 分数。呼吸率与皮肤电导即使还在数据里，
   也不得参与任何计算。
2. **四档**：≤ −0.8 紧张 / (−0.8, −0.3] 偏紧 / (−0.3, 0.6] 平和 / > 0.6 放松。
3. **互补映射**：越紧张给越深的音频（D3），越放松给越轻的（D0）。

注意 z 的符号约定（旧版测试在这里写反过，等于把 bug 固化成断言）：
    hrvRmssd = +2  →  HRV 比基线**低** 2σ  →  更紧张  →  relaxation 变负
    hrvRmssd = −2  →  HRV 比基线**高** 2σ  →  更放松  →  relaxation 变正
"""

from __future__ import annotations

import pytest

from app.config import DEFAULT
from app.emotion import (
    effective_frequency_weight,
    frequency_fit,
    target_frequency_hz,
    frequency_fit,
    target_frequency_hz,
    RELAXATION_LEVEL_ORDER,
    analyse,
    find_forbidden_words,
    load_catalog,
    load_rules,
    recommend,
    validate_rules,
)
from app.schemas import SessionState


# ------------------------------------------------------------------ 工具 ----
def _zs(hr: float = 0.0, hrv: float = 0.0) -> dict[str, float]:
    return {"heartRateBpm": hr, "hrvRmssd": hrv}


def _relax(hr: float, hrv: float) -> float:
    """独立实现一遍公式，用来算期望值（不依赖被测代码）。"""
    return -(0.65 * hrv + 0.35 * hr)


def _expected_level(value: float) -> str:
    if value <= DEFAULT.relaxation_tense_max:
        return "tense"
    if value <= DEFAULT.relaxation_slight_max:
        return "slightly_tense"
    if value <= DEFAULT.relaxation_calm_min:
        return "balanced"
    return "relaxed"


# ------------------------------------------------------- 规则表与音频库 ----
def test_rules_and_catalog_are_self_consistent():
    problems = validate_rules(load_rules(), load_catalog())
    assert problems == [], f"规则表/音频库自检不通过：{problems}"


def test_four_levels_are_complete():
    rules = load_rules()
    ordered = [lb.level for lb in sorted(rules.labels.values(), key=lambda x: x.level)]
    assert ordered == [0, 1, 2, 3]
    for key in RELAXATION_LEVEL_ORDER:
        assert key in rules.labels


def test_suggest_only_for_tense_levels():
    """只有紧张与偏紧主动弹窗；平和与放松只给候选，不打扰。

    这是「放松程度」相对「情绪」最重要的行为差别：已经平和了还弹窗，
    等于为了演示效果打扰用户。
    """
    rules = load_rules()
    suggesting = {k for k, lb in rules.labels.items() if lb.suggest}
    assert suggesting == {"tense", "slightly_tense"}


def test_affinity_is_complementary():
    """互补映射：紧张偏好最深的音频，放松偏好最轻的。

    写反了整套推荐就会反过来——紧张的人听到最轻的音频、放松的人听到铜锣。
    """
    rules = load_rules()
    order = ["0", "1", "2", "3"]

    def best_of(key: str) -> int:
        row = rules.affinity[key]
        return order.index(max(row, key=lambda k: row[k]))

    assert best_of("tense") == 3, f"紧张应偏好 D3，实际 {rules.affinity['tense']}"
    assert best_of("relaxed") == 0, f"放松应偏好 D0，实际 {rules.affinity['relaxed']}"
    # 单调性：越紧张，最优档越深
    chain = [best_of(k) for k in ("tense", "slightly_tense", "balanced", "relaxed")]
    assert chain == sorted(chain, reverse=True), f"档位对应不单调：{chain}"


def test_every_audio_has_level_and_calmness():
    for item in load_catalog().items.values():
        assert item.level in (0, 1, 2, 3), f"{item.id} 档位非法"
        assert 0.0 <= item.calmness <= 1.0, f"{item.id} 镇静度越界"
        assert item.level_zh, f"{item.id} 缺少档位名"


# ------------------------------------------------------- 只用两个指标 ----
def test_only_hr_and_hrv_participate():
    """呼吸率与皮肤电导即使给了，也不得影响放松度。

    这是"只保留两个指标"的硬约束。它们曾经会通过 comfort 的
    "其余指标均值"那一路偷偷参与，等于没真删。
    """
    base = analyse(_zs(hr=1.0, hrv=1.0), DEFAULT)
    with_extra = analyse(
        {"heartRateBpm": 1.0, "hrvRmssd": 1.0, "respBpm": 5.0, "edaUs": 5.0}, DEFAULT
    )
    assert with_extra.relaxation == base.relaxation, "停用指标不该影响放松度"
    assert with_extra.level == base.level


def test_hrv_drop_lowers_relaxation():
    """HRV 下降（z 为正）必须让放松度变负。"""
    dropped = analyse(_zs(hrv=3.0), DEFAULT)
    raised = analyse(_zs(hrv=-3.0), DEFAULT)
    assert dropped.relaxation < 0, "HRV 下降必须降低放松度"
    assert raised.relaxation > 0, "HRV 上升必须提高放松度"
    assert raised.relaxation > dropped.relaxation


def test_hr_rise_lowers_relaxation():
    """心率升高同样降低放松度（两个指标方向一致）。"""
    fast = analyse(_zs(hr=2.5), DEFAULT)
    slow = analyse(_zs(hr=-2.5), DEFAULT)
    assert fast.relaxation < slow.relaxation


def test_metric_weights_match_formula():
    """验证 0.65 / 0.35 的权重：同样的 z，HRV 的影响应大于心率。"""
    by_hrv = analyse(_zs(hrv=1.0), DEFAULT).relaxation
    by_hr = analyse(_zs(hr=1.0), DEFAULT).relaxation
    assert by_hrv < by_hr < 0, "HRV 权重应大于心率"
    assert by_hrv == pytest.approx(_relax(0, 1.0), abs=1e-6)
    assert by_hr == pytest.approx(_relax(1.0, 0), abs=1e-6)


# ------------------------------------------------------------ 四档边界 ----
@pytest.mark.parametrize(
    "hr,hrv",
    [
        (3.0, 3.0),        # 明显紧张
        (0.8, 0.8),        # 刚好压线
        (0.5, 0.5),        # 偏紧
        (0.0, 0.0),        # 基线附近
        (-0.4, -0.4),      # 平和偏放松
        (-1.5, -2.2),      # 明显放松
        (-3.0, -3.0),      # 很放松
    ],
)
def test_level_matches_expected_threshold(hr, hrv):
    result = analyse(_zs(hr=hr, hrv=hrv), DEFAULT)
    assert result.relaxation == pytest.approx(_relax(hr, hrv), abs=1e-6)
    assert result.label == _expected_level(result.relaxation)


def test_quiet_baseline_is_balanced():
    """全零偏离 = 基线附近，必须落在平和档，且不主动弹窗。"""
    result = analyse(_zs(), DEFAULT)
    assert result.label == "balanced"
    assert result.suggest is False


def test_very_relaxed_is_relaxed_level():
    result = analyse(_zs(hr=-2.0, hrv=-3.0), DEFAULT)
    assert result.label == "relaxed"
    assert result.level == 3
    assert result.suggest is False


def test_very_tense_is_tense_level():
    result = analyse(_zs(hr=3.0, hrv=3.0), DEFAULT)
    assert result.label == "tense"
    assert result.level == 0
    assert result.suggest is True


# ------------------------------------------------------- 目标镇静度连续 ----
def test_target_calmness_varies_within_one_level():
    """同一档内，越紧张目标镇静度越高（否则三段音频永远一样）。"""
    # 偏紧要落在 (−0.8, −0.3]，hr=hrv=0.4 时 relaxation = −0.4
    mild = analyse(_zs(hr=0.4, hrv=0.4), DEFAULT)
    severe = analyse(_zs(hr=3.0, hrv=3.0), DEFAULT)
    assert mild.label == "slightly_tense"
    assert severe.label == "tense"
    assert severe.target_calmness > mild.target_calmness

    # 同为紧张档，深紧张要比"刚过线"要更深的音频
    edge = analyse(_zs(hr=1.0, hrv=0.9), DEFAULT)
    deep = analyse(_zs(hr=3.5, hrv=3.5), DEFAULT)
    assert edge.label == deep.label == "tense"
    assert deep.target_calmness > edge.target_calmness


def test_target_calmness_is_clamped():
    extreme = analyse(_zs(hr=10.0, hrv=10.0), DEFAULT)
    assert (
        DEFAULT.relaxation_target_min
        <= extreme.target_calmness
        <= DEFAULT.relaxation_target_max
    )


# --------------------------------------------------------------- 推荐 ----
def test_tense_gets_deepest_audio():
    emotion = analyse(_zs(hr=3.0, hrv=3.0), DEFAULT)
    result = recommend(emotion, DEFAULT, limit=3)
    assert result.items, "紧张时必须有候选"
    assert all(i.level == 3 for i in result.items), (
        f"紧张应给 D3，实际 {[i.level for i in result.items]}"
    )
    assert result.items[0].calmness > 0.5, "首选应是较高镇静度的音频"


def test_relaxed_gets_lightest_audio():
    emotion = analyse(_zs(hr=-2.0, hrv=-3.0), DEFAULT)
    result = recommend(emotion, DEFAULT, limit=3)
    assert result.items, "放松时也应有候选（只是不主动提示）"
    assert all(i.level == 0 for i in result.items), (
        f"放松应给 D0，实际 {[i.level for i in result.items]}"
    )
    assert result.items[0].calmness < 0.3, "首选应是低镇静度的音频"


def test_within_level_sorted_by_combined_fit():
    """同一档内按「镇静度 + 基频」两项加权排序，不再是单看镇静度。

    v3.2.0 起基频占 15%：同档内镇静度略差、但基频更接近目标的音频
    可以排到前面——这正是"频率与放松程度相关"要表达的东西。
    """
    emotion = analyse(_zs(hr=3.0, hrv=3.0), DEFAULT)
    # 只看 Top-3：这是实际展示给用户的长度，必须守住"紧张给 D3"。
    # limit 拉到 5 时第 4、5 名可能补进 D2——那是候选填充，不是首选。
    result = recommend(emotion, DEFAULT, limit=3)
    assert all(i.level == 3 for i in result.items)
    # 每项都要带基频贴合与目标基频，否则 C 组无法解释排序
    for item in result.items:
        assert 0.0 <= item.frequency_fit <= 1.0
        assert item.target_frequency_hz == emotion.target_frequency_hz
        assert any("基频" in line for line in item.rationale)
    # 得分仍必须严格递减
    scores = [i.score for i in result.items]
    assert scores == sorted(scores, reverse=True)


def test_recommendation_scores_are_sorted():
    emotion = analyse(_zs(hr=2.0, hrv=2.0), DEFAULT)
    result = recommend(emotion, DEFAULT, limit=3)
    scores = [i.score for i in result.items]
    assert scores == sorted(scores, reverse=True)
    assert result.items[0].rank == 1


def test_recommendation_carries_playback_params():
    emotion = analyse(_zs(hr=2.0, hrv=2.0), DEFAULT)
    top = recommend(emotion, DEFAULT, limit=1).items[0]
    assert top.playback["durationSeconds"] > 0
    assert top.playback["volume"] > 0
    assert top.playback["fadeOutSeconds"] <= 1.0
    assert top.playback["sourceDurationSeconds"] >= 0


def test_short_audio_is_marked_for_looping():
    """短于播放时长的素材必须带 loop，否则播到一半没声。"""
    emotion = analyse(_zs(hr=3.0, hrv=3.0), DEFAULT)
    result = recommend(emotion, DEFAULT, limit=200)
    short = [i for i in result.items if i.duration_seconds < i.playback["durationSeconds"]]
    if not short:
        # 换成故事/自然声后最短一条也有 4 分钟，全部长于单次播放时长，
        # 循环分支在当前素材上无法被触发；保留断言逻辑，素材变短时自动生效。
        pytest.skip("当前素材均长于单次播放时长，无可验证的循环素材")
    for item in short:
        assert item.playback["loop"] is True
        assert item.playback["sourceDurationSeconds"] == item.duration_seconds


def test_recently_played_audio_is_penalised():
    emotion = analyse(_zs(hr=3.0, hrv=3.0), DEFAULT)
    fresh = recommend(emotion, DEFAULT, limit=20)
    top_id = fresh.items[0].audio_id
    again = recommend(emotion, DEFAULT, limit=20, recently_played=frozenset({top_id}))
    assert again.top.audio_id != top_id, "刚放过的音频不该还是首选"


def test_recommendation_fade_out_meets_stop_requirement():
    for item in load_catalog().items.values():
        assert item.fade_out_seconds <= 1.0, "按停止 1 秒内必须没声"


def test_recommendation_never_uses_forbidden_words():
    for key in RELAXATION_LEVEL_ORDER:
        emotion = analyse(_zs(hr=2.0, hrv=2.0), DEFAULT)
        emotion.label = key
        result = recommend(emotion, DEFAULT)
        texts = [item.title for item in result.items] + [
            reason for item in result.items for reason in item.rationale
        ]
        assert find_forbidden_words(texts) == []


def test_empty_rule_row_falls_back_explicitly():
    emotion = analyse(_zs(hr=1.0, hrv=1.0), DEFAULT)
    emotion.label = "no_such_level"
    result = recommend(emotion, DEFAULT)
    assert result.fallback is True
    assert result.items, "兜底也必须给出可播候选"
    assert "兜底" in result.note


# ------------------------------------------------------------ 兜底一致性 ----
def test_empty_zscores_returns_result_not_tuple():
    result = analyse({}, DEFAULT)
    assert result.confidence == 0.0
    assert "无法判断" in result.rule
    assert result.suggest is False, "没有数据时不得主动提示"


def test_stress_and_relaxation_move_opposite():
    """压力分与放松度同源同窗口，必须反向变化。"""
    tense = analyse(_zs(hr=3.0, hrv=3.0), DEFAULT)
    relaxed = analyse(_zs(hr=-3.0, hrv=-3.0), DEFAULT)
    assert tense.stress > relaxed.stress
    assert tense.relaxation < relaxed.relaxation


# ------------------------------------------------------------ 场景级验收 ----
def test_steady_scenario_is_not_tense(run_scenario):
    session, timeline = run_scenario("steady", demo=False, seconds=400)
    assert session.emotion is not None
    assert session.emotion.level >= 2, f"平稳场景判成了 {session.emotion.display}"
    assert SessionState.RELAXATION_SUGGESTED not in [s for _, s in timeline]


def test_sustained_tension_is_tense_level(run_scenario):
    session, timeline = run_scenario("sustained_tension", demo=False, seconds=520)
    assert SessionState.RELAXATION_SUGGESTED in [s for _, s in timeline]
    assert session.emotion is not None
    assert session.emotion.level <= 1, f"持续紧张判成了 {session.emotion.display}"


def test_triggers_only_for_tense_levels(run_scenario):
    """提示只在紧张/偏紧发生；平和/放松不弹窗。"""
    session, _ = run_scenario("sustained_tension", seconds=200)
    assert session.emotion is not None
    if session.state is SessionState.RELAXATION_SUGGESTED:
        assert session.emotion.suggest is True
        assert session.suggest_reason
        assert session.emotion.display in session.suggest_reason


def test_recommendation_matches_target_depth(run_scenario):
    """触发时给出的音频必须来自互补档（紧张 → 深档）。"""
    session, _ = run_scenario("sustained_tension", seconds=200)
    view = session.view()
    if view.relaxationLevel >= 2:
        pytest.skip("该场景未进入紧张档")
    levels = {item["level"] for item in view.recommendations}
    assert levels == {3}, f"紧张时应只给 D3，实际 {levels}"


def test_dominant_metric_explained(run_scenario):
    """判定要能说清是哪个指标主导的。"""
    session, _ = run_scenario("sustained_tension", seconds=300)
    assert session.emotion is not None
    assert session.emotion.drivers, "必须能解释为什么判成这个档位"
    assert any("心率" in d["text"] or "HRV" in d["text"] for d in session.emotion.drivers)


# ------------------------------------------------------------ 基频（v3.2.0）----
def test_target_frequency_drops_as_tension_rises():
    """越紧张，目标基频越低；越放松，目标基频越高。"""
    tense = analyse(_zs(hr=3.0, hrv=3.0), DEFAULT)
    mild = analyse(_zs(hr=1.0, hrv=1.0), DEFAULT)
    relaxed = analyse(_zs(hr=-2.0, hrv=-3.0), DEFAULT)
    assert tense.target_frequency_hz < mild.target_frequency_hz
    assert mild.target_frequency_hz < relaxed.target_frequency_hz


def test_frequency_fit_prefers_low_for_tense_high_for_relaxed():
    tense = analyse(_zs(hr=3.0, hrv=3.0), DEFAULT)
    relaxed = analyse(_zs(hr=-2.0, hrv=-3.0), DEFAULT)

    # 紧张：80 Hz 比 300 Hz 更贴目标
    assert frequency_fit(80, tense.target_frequency_hz, DEFAULT) > frequency_fit(
        300, tense.target_frequency_hz, DEFAULT
    )
    # 放松：440 Hz 比 100 Hz 更贴目标
    assert frequency_fit(440, relaxed.target_frequency_hz, DEFAULT) > frequency_fit(
        100, relaxed.target_frequency_hz, DEFAULT
    )


def test_frequency_fit_is_neutral_when_missing():
    """基频缺失/非法时给中性分，不因坏字段把候选踢掉。"""
    assert frequency_fit(0, 120, DEFAULT) == 0.5
    assert frequency_fit(-10, 120, DEFAULT) == 0.5


def test_target_frequency_is_bounded_by_config_endpoints():
    low = DEFAULT.emotion_frequency_low_hz
    high = DEFAULT.emotion_frequency_high_hz
    for calm in (0.0, 0.25, 0.5, 0.75, 1.0):
        value = target_frequency_hz(calm, DEFAULT)
        assert low <= value <= high


# ------------------------------------------------------------ 基频（v3.2.0）----
def test_target_frequency_drops_as_tension_rises():
    """越紧张，目标基频越低；越放松，目标基频越高。"""
    tense = analyse(_zs(hr=3.0, hrv=3.0), DEFAULT)
    mild = analyse(_zs(hr=1.0, hrv=1.0), DEFAULT)
    relaxed = analyse(_zs(hr=-2.0, hrv=-3.0), DEFAULT)
    assert tense.target_frequency_hz < mild.target_frequency_hz
    assert mild.target_frequency_hz < relaxed.target_frequency_hz


def test_frequency_fit_prefers_low_for_tense_high_for_relaxed():
    tense = analyse(_zs(hr=3.0, hrv=3.0), DEFAULT)
    relaxed = analyse(_zs(hr=-2.0, hrv=-3.0), DEFAULT)

    # 紧张：80 Hz 比 300 Hz 更贴目标
    assert frequency_fit(80, tense.target_frequency_hz, DEFAULT) > frequency_fit(
        300, tense.target_frequency_hz, DEFAULT
    )
    # 放松：440 Hz 比 100 Hz 更贴目标
    assert frequency_fit(440, relaxed.target_frequency_hz, DEFAULT) > frequency_fit(
        100, relaxed.target_frequency_hz, DEFAULT
    )


def test_frequency_fit_is_neutral_when_missing():
    """基频缺失/非法时给中性分，不因坏字段把候选踢掉。"""
    assert frequency_fit(0, 120, DEFAULT) == 0.5
    assert frequency_fit(-10, 120, DEFAULT) == 0.5


def test_target_frequency_is_bounded_by_config_endpoints():
    low = DEFAULT.emotion_frequency_low_hz
    high = DEFAULT.emotion_frequency_high_hz
    for calm in (0.0, 0.25, 0.5, 0.75, 1.0):
        value = target_frequency_hz(calm, DEFAULT)
        assert low <= value <= high


def test_frequency_weight_is_discounted_near_boundary():
    """边界状态（relaxation≈0）基频权重打折，状态明确时恢复满权重。"""
    boundary = effective_frequency_weight(0.0, DEFAULT)
    clear = effective_frequency_weight(2.0, DEFAULT)
    full = DEFAULT.emotion_recommend_frequency_weight
    assert boundary < clear
    assert clear == pytest.approx(full)
    assert boundary == pytest.approx(full * DEFAULT.emotion_frequency_adaptive_floor)


def test_f0_diversity_penalty_is_explained(monkeypatch):
    """同档内若出现基频接近的候选，理由里必须写清降权原因。

    直接拿真实素材跑不稳：D3 有 134 条，Top-3 的基频往往差得很远，
    降权分支根本不触发（换素材后这个测试就假通过了）。
    这里把同档所有候选的基频压成同一个值，强制走到该分支。
    """
    from dataclasses import replace as dc_replace

    from app.emotion import Catalog

    base = load_catalog()
    items = dict(base.items)
    for key, item in list(items.items()):
        if item.level == 3:
            items[key] = dc_replace(item, base_frequency_hz=200.0)
    forced = Catalog(
        catalog_version=base.catalog_version,
        items=items,
        cuts=base.cuts,
        audio_root=base.audio_root,
    )

    emotion = analyse(_zs(hr=3.0, hrv=3.0), DEFAULT)
    result = recommend(emotion, DEFAULT, catalog=forced, limit=3)
    lines = [line for item in result.items for line in item.rationale]
    assert any("基频接近" in line for line in lines)
