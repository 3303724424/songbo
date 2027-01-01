"""10 个固定场景。

文档要求"10 个固定场景均可复现"。场景 = 有序阶段序列；每个阶段描述该
时段内生理参数相对个人基线的偏移、体动、信号质量和设备状态。

阶段推进规则（两条同时满足才推进到下一阶段）：
1. 当前阶段已持续满 ``duration`` 秒（最短停留时间）；
2. 若下一阶段声明了 ``enter_when_state``，则会话必须已经到过该状态。

第 2 条用于表达"用户接受播放后数据才开始回落""用户拒绝后继续紧张"这类
由用户操作决定走向的场景。阶段用尽后保持最后一个阶段参数，避免长会话
数据中断。所有随机性由 seed 控制，同一 seed 下完全可复现。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .schemas import DeviceStatus


@dataclass(frozen=True)
class UserProfile:
    """模拟用户画像。不同用户的基线水平不同，判断只与该用户自身比较。"""

    id: str
    title: str
    resp_bpm: float
    heart_rate_bpm: float
    hrv_rmssd: float
    eda_us: float


PROFILES: dict[str, UserProfile] = {
    "S01": UserProfile("S01", "S01 静息型（演示默认）", 15.0, 70.0, 42.0, 3.2),
    "S02": UserProfile("S02", "S02 偏高心率型", 18.0, 84.0, 28.0, 5.1),
    "S03": UserProfile("S03", "S03 高 HRV 型", 13.0, 62.0, 58.0, 2.4),
    "S04": UserProfile("S04", "S04 呼吸偏快型", 20.0, 76.0, 34.0, 4.0),
}


@dataclass(frozen=True)
class Phase:
    """一个场景阶段。``*_mult`` 为相对个人基线水平的倍率。"""

    name: str
    duration: float
    resp_mult: float = 1.0
    hr_mult: float = 1.0
    hrv_mult: float = 1.0
    eda_mult: float = 1.0
    motion_level: float = 0.05
    signal_quality: float = 95.0
    device_status: DeviceStatus = DeviceStatus.CONNECTED
    drop_fields: tuple[str, ...] = ()
    enter_when_state: str | None = None
    noise_scale: float = 1.0
    note: str = ""


@dataclass(frozen=True)
class Scenario:
    key: str
    title: str
    description: str
    expected: str
    phases: tuple[Phase, ...]
    tags: tuple[str, ...] = field(default_factory=tuple)
    # 本场景预期会出现的情绪标签。用于在面板上直接对照
    # 「现在显示的情绪是不是这个场景该有的」，避免把场景设计问题当成算法问题。
    expected_emotions: tuple[str, ...] = field(default_factory=tuple)
    # 给使用者看的数据行为说明：这个场景的数据会不会因播放而改变。
    data_note: str = ""

    @property
    def playback_coupled(self) -> bool:
        """恢复阶段是否由"用户接受播放"触发。

        只有这类场景，播放才会改变后续数据。其余场景里播放与生理数据完全解耦，
        复测不改善是**脚本设定**，不是颂钵没效果、也不是算法失效。
        """
        return any(p.enter_when_state == "intervention_running" for p in self.phases)

    @property
    def has_recovery_phase(self) -> bool:
        return any(p.name in ("recovering", "recovered") for p in self.phases)

    def info(self) -> dict:
        return {
            "key": self.key,
            "title": self.title,
            "expected": self.expected,
            "expectedEmotions": list(self.expected_emotions),
            "hasRecoveryPhase": self.has_recovery_phase,
            "playbackCoupled": self.playback_coupled,
            "dataNote": self.data_note,
        }


# 轻度偏离基线的"正常波动"：不应被判定为需要干预。
_MILD = dict(resp_mult=1.08, hr_mult=1.04, hrv_mult=0.96, eda_mult=1.05)
# 多项指标明显不利：持续够久应触发。
_TENSE = dict(resp_mult=1.30, hr_mult=1.16, hrv_mult=0.68, eda_mult=1.45)


SCENARIOS: dict[str, Scenario] = {
    "steady": Scenario(
        key="steady",
        title="平稳场景",
        description="基线后全程平稳，无体动、信号良好。",
        expected="不打扰、不播放，不出现 relaxation_suggested。",
        phases=(
            Phase("rest", duration=60.0, **_MILD),
            Phase("rest_continue", duration=900.0, **_MILD),
        ),
        tags=("演示脚本1", "验收"),
        expected_emotions=("balanced", "relaxed"),
        data_note="全程平稳；播放与生理数据完全解耦，播放不会产生任何数值变化。",
    ),
    "brief_fluctuation": Scenario(
        key="brief_fluctuation",
        title="短时波动场景",
        description="基线稳定后出现一次 40 秒的明显不利波动，随后回落。",
        expected="单次短时波动不触发播放建议。",
        phases=(
            Phase("rest", duration=30.0, **_MILD, note="基线后观察"),
            Phase("brief_spike", duration=40.0, **_TENSE, note="单次短时波动"),
            Phase("recover", duration=900.0, **_MILD),
        ),
        tags=("验收",),
        expected_emotions=("balanced", "slightly_tense"),
        data_note="波动 40 秒后自行回落，不需要播放也会恢复。",
    ),
    "sustained_tension": Scenario(
        key="sustained_tension",
        title="持续紧张场景",
        description="基线后多项指标持续不利变化，且剧本中不含恢复阶段。",
        expected="持续 2-3 分钟后稳定触发播放建议。",
        phases=(
            Phase("rest", duration=30.0, **_MILD),
            Phase("tension", duration=900.0, **_TENSE),
        ),
        tags=("演示脚本2", "验收"),
        expected_emotions=("tense", "slightly_tense"),
        data_note=(
            "只有 rest + tension 两个阶段，**没有恢复阶段**："
            "播放结束后数据仍按脚本维持在紧张水平，复测显示「未观察到明显变化」属预期，"
            "不代表算法失效。要演示「播放后回落」请用 recover_after_playback。"
        ),
    ),
    "recover_after_playback": Scenario(
        key="recover_after_playback",
        title="播放后恢复场景",
        description="持续紧张触发建议，用户接受并播完 3 分钟声景，复测数据回落。",
        expected="intervention_running → post_session，结果为「趋势更平稳」。",
        phases=(
            Phase("rest", duration=30.0, **_MILD),
            Phase("tension", duration=30.0, **_TENSE),
            Phase(
                "recovering",
                duration=20.0,
                resp_mult=1.05,
                hr_mult=1.0,
                hrv_mult=1.05,
                eda_mult=1.05,
                enter_when_state="intervention_running",
                note="播放开始后逐步回落",
            ),
            Phase(
                "recovered",
                duration=900.0,
                resp_mult=0.97,
                hr_mult=0.96,
                hrv_mult=1.18,
                eda_mult=0.90,
            ),
        ),
        tags=("演示脚本2",),
        expected_emotions=("tense", "balanced"),
        data_note=(
            "恢复阶段由「用户接受播放」触发，用于演示完整链路；"
            "回落幅度是脚本编排的，**不代表颂钵真实疗效**。"
        ),
    ),
    "motion_artifact": Scenario(
        key="motion_artifact",
        title="体动场景",
        description="基线后用户明显移动，体动强度持续偏高。",
        expected="显示数据不足，不触发播放。",
        phases=(
            Phase("rest", duration=30.0, **_MILD),
            Phase(
                "moving",
                duration=900.0,
                motion_level=0.85,
                signal_quality=70.0,
                noise_scale=2.0,
                **_TENSE,
            ),
        ),
        tags=("演示脚本3", "验收"),
        expected_emotions=(),
        data_note="体动 0.85 超过门禁 0.6，全程不做判断。",
    ),
    "low_quality": Scenario(
        key="low_quality",
        title="低质量信号场景",
        description="雷达仍连接，但信号质量掉到 45。",
        expected="显示数据不足，不触发播放。",
        phases=(
            Phase("rest", duration=30.0, **_MILD),
            Phase("weak_signal", duration=900.0, signal_quality=45.0, noise_scale=2.5, **_TENSE),
        ),
        tags=("演示脚本3", "验收"),
        expected_emotions=(),
        data_note="信号质量 45 低于门禁 60，全程不做判断。",
    ),
    "disconnect": Scenario(
        key="disconnect",
        title="断连场景",
        description="雷达断连 20 秒后自动恢复。",
        expected="断连期间数据不足且不触发；恢复后回到 steady 继续判断。",
        phases=(
            Phase("rest", duration=30.0, **_MILD),
            Phase("dropped", duration=20.0, device_status=DeviceStatus.DISCONNECTED),
            Phase("restored", duration=900.0, **_MILD),
        ),
        tags=("演示脚本3", "验收"),
        expected_emotions=(),
        data_note="断连 20 秒后自动恢复，恢复后重新开始判断。",
    ),
    "user_declines": Scenario(
        key="user_declines",
        title="拒绝播放场景",
        description="持续紧张触发建议，用户选择不播放。",
        expected="回到 steady，本次会话不再询问，日志记录拒绝原因。",
        phases=(
            Phase("rest", duration=30.0, **_MILD),
            Phase("tension", duration=900.0, **_TENSE),
        ),
        tags=("验收",),
        expected_emotions=("tense", "slightly_tense"),
        data_note="与持续紧张同数据；拒绝后本次会话不再提示，数据仍维持紧张。",
    ),
    "user_stops": Scenario(
        key="user_stops",
        title="主动停止场景",
        description="用户接受播放后中途点停止，随即进入复测。",
        expected="进入 post_session，日志记录停止原因与播放进度。",
        phases=(
            Phase("rest", duration=30.0, **_MILD),
            Phase("tension", duration=30.0, **_TENSE),
            Phase(
                "partial_recovery",
                duration=900.0,
                resp_mult=1.10,
                hr_mult=1.05,
                hrv_mult=0.92,
                eda_mult=1.10,
                enter_when_state="intervention_running",
            ),
        ),
        tags=("验收",),
        expected_emotions=("tense", "slightly_tense"),
        data_note="停止后只部分回落（1.10/1.05/0.92/1.10 倍），复测通常判「未观察到明显变化」。",
    ),
    "insufficient_baseline": Scenario(
        key="insufficient_baseline",
        title="基线不可用场景",
        description="基线采集期间信号持续不合格，无法建立个人基线。",
        expected="不做任何判断、不触发播放，明确提示基线不可用。",
        phases=(
            Phase("bad_baseline", duration=900.0, signal_quality=30.0, noise_scale=2.0, **_TENSE),
        ),
        tags=("验收",),
        expected_emotions=(),
        data_note="信号质量 30，基线永远采不满，全程不做判断。",
    ),
}


def get(key: str) -> Scenario:
    try:
        return SCENARIOS[key]
    except KeyError:
        raise KeyError(f"未知场景：{key}，可选：{', '.join(SCENARIOS)}") from None


def listing() -> list[dict]:
    return [
        {
            **s.info(),
            "description": s.description,
            "tags": list(s.tags),
        }
        for s in SCENARIOS.values()
    ]


def get_profile(profile_id: str) -> UserProfile:
    try:
        return PROFILES[profile_id]
    except KeyError:
        raise KeyError(f"未知画像：{profile_id}，可选：{', '.join(PROFILES)}") from None
