"""8 个仅心率固定场景。

场景只生成心率，同时保留体动、信号质量和设备连接状态作为数据门禁。
所有随机性由 seed 控制，同一场景可重复回放。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .schemas import DeviceStatus


@dataclass(frozen=True)
class Phase:
    name: str
    duration: float
    hr_mult: float = 1.0
    heart_rate_bpm: float | None = None
    motion_level: float = 0.05
    signal_quality: float = 95.0
    device_status: DeviceStatus = DeviceStatus.CONNECTED
    drop_heart_rate: bool = False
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
    expected_emotions: tuple[str, ...] = field(default_factory=tuple)
    data_note: str = ""
    judgement_name: str | None = None
    rating_message: str | None = None
    baseline_heart_rate_bpm: float = 70.0
    # True 时，后端不按预设时长自动结束；必须由用户显式停止播放。
    continuous_playback_until_stopped: bool = False
    # 确认播放后计时到点要弹出的就医提示文案。为空表示本场景不弹。
    medical_alert: str | None = None

    @property
    def playback_coupled(self) -> bool:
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
            "judgementName": self.judgement_name,
            "ratingMessage": self.rating_message,
            "baselineHeartRateBpm": self.baseline_heart_rate_bpm,
            "continuousPlaybackUntilStopped": self.continuous_playback_until_stopped,
            "medicalAlert": self.medical_alert,
        }


_REST = dict(hr_mult=1.0)


SCENARIOS: dict[str, Scenario] = {
    "steady": Scenario(
        key="steady", title="平稳场景",
        description="基线后心率保持在 60～100 次/分。",
        expected="判定为平静，不推荐音频。",
        phases=(Phase("rest", 60.0, **_REST), Phase("rest_continue", 900.0, **_REST)),
        expected_emotions=("calm",), data_note="全程只生成平稳心率。",
    ),
    "heart_rate_high": Scenario(
        key="heart_rate_high", title="心率持续偏高场景",
        description="心率持续大于 120 次/分。",
        expected="判定为躁动，持续达到门槛后推荐镇静类颂钵音频。",
        phases=(Phase("rest", 5.0, **_REST), Phase("sustained_high", 900.0, heart_rate_bpm=125.0)),
        expected_emotions=("agitated",), data_note="偏高阶段中心值 125 次/分，始终高于 120。",
        continuous_playback_until_stopped=True,
        medical_alert="心率偏高，请注意",
    ),
    "heart_rate_low": Scenario(
        key="heart_rate_low", title="心率持续偏低场景",
        description="心率持续小于 60 次/分。",
        expected="判定为低缓，持续达到门槛后推荐温和唤醒类颂钵音频。",
        phases=(Phase("rest", 30.0, **_REST), Phase("sustained_low", 900.0, heart_rate_bpm=52.0)),
        expected_emotions=("low",), data_note="偏低阶段中心值 52 次/分，始终低于 60。",
        continuous_playback_until_stopped=True,
        medical_alert="心率偏低，请注意",
    ),
    "high_recover_after_playback": Scenario(
        key="high_recover_after_playback", title="偏高播放后恢复场景",
        description="心率持续偏高触发推荐，播放后模拟心率回到平静区间。",
        expected="躁动 → 镇静类音频 → 平静，仅用于演示完整链路。",
        phases=(Phase("rest", 5.0, **_REST), Phase("sustained_high", 30.0, heart_rate_bpm=125.0), Phase("recovering", 20.0, heart_rate_bpm=92.0, enter_when_state="intervention_running"), Phase("recovered", 900.0, heart_rate_bpm=75.0)),
        expected_emotions=("agitated", "calm"), data_note="偏高恢复由演示脚本触发，不代表颂钵真实疗效。",
    ),
    "low_recover_after_playback": Scenario(
        key="low_recover_after_playback", title="偏低播放后恢复场景",
        description="心率持续偏低触发推荐，播放后模拟心率回到平静区间。",
        expected="低缓 → 温和唤醒类音频 → 平静，仅用于演示完整链路。",
        phases=(Phase("rest", 30.0, **_REST), Phase("sustained_low", 30.0, heart_rate_bpm=52.0), Phase("recovering", 20.0, heart_rate_bpm=65.0, enter_when_state="intervention_running"), Phase("recovered", 900.0, heart_rate_bpm=75.0)),
        expected_emotions=("low", "calm"), data_note="偏低恢复由演示脚本触发，不代表颂钵真实疗效。",
    ),
    "motion_artifact": Scenario(
        key="motion_artifact", title="体动场景",
        description="体动强度超过门禁，心率信号不参与判断。",
        expected="显示体动过强，不生成心率评级、不播放。",
        phases=(Phase("rest", 30.0, **_REST), Phase("moving", 900.0, heart_rate_bpm=125.0, motion_level=0.85, noise_scale=2.0)),
        data_note="体动强度 0.85，高于门禁 0.6。",
    ),
    "low_quality": Scenario(
        key="low_quality", title="低质量信号场景",
        description="信号质量低于门禁，不能生成心率评级。",
        expected="不可判定场景。",
        phases=(Phase("rest", 30.0, **_REST), Phase("weak_signal", 900.0, heart_rate_bpm=125.0, signal_quality=45.0)),
        judgement_name="不可判定场景", rating_message="本次评级未生成：输入信号不足",
        data_note="信号质量 45，低于门禁 60。",
    ),
    "disconnect": Scenario(
        key="disconnect", title="断连场景",
        description="设备断连，心率数据未完整取得。",
        expected="不可判定场景。",
        phases=(Phase("rest", 30.0, **_REST), Phase("disconnected", 900.0, device_status=DeviceStatus.DISCONNECTED)),
        judgement_name="不可判定场景", rating_message="本次评级未生成：数据没取全",
        data_note="断连后心率字段缺失，不做推断。",
    ),
}


def get(key: str) -> Scenario:
    try:
        return SCENARIOS[key]
    except KeyError:
        raise KeyError(f"未知场景：{key}，可选：{', '.join(SCENARIOS)}") from None


def listing() -> list[dict]:
    return [{**s.info(), "description": s.description, "tags": list(s.tags)} for s in SCENARIOS.values()]


