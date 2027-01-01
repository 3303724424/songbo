"""多用户生理数据模拟器。

职责（对应文档 B 组第一、二条）：
- 生成不同用户（S01-S04）的 HR / RR / HRV / EDA / 呼吸 / 体动 / 低质量 / 断连数据；
- 按场景阶段推进，模拟三种数据来源模式下的字段来源标记。

模拟器只负责"造数据"，不做任何判断，判断全部在 state_machine 里，
这样真实雷达接入后可以直接换掉模拟器而不动算法。
"""

from __future__ import annotations

import math
import random
import zlib

from .scenarios import Phase, Scenario, UserProfile
from .schemas import DeviceStatus, SourceMode, VitalFrame

# 单帧噪声幅度（1 倍 noise_scale 时）。数值来自常见静息波动量级。
_NOISE = {
    "respBpm": 0.35,
    "heartRateBpm": 1.4,
    "hrvRmssd": 1.8,
    "edaUs": 0.12,
}

# 雷达模式能直接测到的字段；HRV / EDA 视为暂不稳定，由模拟补全。
_RADAR_FIELDS = ("respBpm", "heartRateBpm")
_SIM_ONLY_FIELDS = ("hrvRmssd", "edaUs")


class Simulator:
    """一个场景 + 一个用户画像 = 一条可复现的数据流。"""

    def __init__(
        self,
        profile: UserProfile,
        scenario: Scenario,
        source_mode: SourceMode = SourceMode.SIMULATION,
        seed: int | None = None,
        start_timestamp_ms: int = 1_730_000_000_000,
    ) -> None:
        self.profile = profile
        self.scenario = scenario
        self.source_mode = source_mode
        self.start_timestamp_ms = start_timestamp_ms
        self._rng = random.Random(seed if seed is not None else _derive_seed(profile.id, scenario.key))
        self._index = 0
        self._phase_elapsed = 0.0
        self.clock = 0.0

    # ---------------------------------------------------------------- 阶段 ----
    @property
    def phase(self) -> Phase:
        return self.scenario.phases[self._index]

    @property
    def phase_name(self) -> str:
        return self.phase.name

    def advance(self, dt: float, visited_states: set[str], advance_phases: bool = True) -> None:
        """推进阶段。

        ``advance_phases=False`` 时只走时钟（基线采集期间场景时间轴停在第一阶段，
        因为文档要求"基线之后"才是场景的开始）。
        """
        self.clock += dt
        if not advance_phases:
            return
        self._phase_elapsed += dt
        if self._index + 1 >= len(self.scenario.phases):
            return
        nxt = self.scenario.phases[self._index + 1]
        if self._phase_elapsed < self.phase.duration:
            return
        if nxt.enter_when_state is not None and nxt.enter_when_state not in visited_states:
            return
        self._index += 1
        self._phase_elapsed = 0.0

    # ---------------------------------------------------------------- 数据 ----
    def frame(self) -> VitalFrame:
        """按当前阶段生成一帧数据。"""
        phase = self.phase
        ts = self.start_timestamp_ms + int(self.clock * 1000)
        noise = phase.noise_scale

        values: dict[str, float | None] = {
            "respBpm": self._value(
                self.profile.resp_bpm * phase.resp_mult, _NOISE["respBpm"] * noise, 0.13
            ),
            "heartRateBpm": self._value(
                self.profile.heart_rate_bpm * phase.hr_mult, _NOISE["heartRateBpm"] * noise, 0.21
            ),
            "hrvRmssd": max(
                1.0,
                self._value(self.profile.hrv_rmssd * phase.hrv_mult, _NOISE["hrvRmssd"] * noise, 0.17),
            ),
            "edaUs": max(
                0.05,
                self._value(self.profile.eda_us * phase.eda_mult, _NOISE["edaUs"] * noise, 0.29),
            ),
        }

        sources: dict[str, str] = {}
        for name in ("respBpm", "heartRateBpm", "hrvRmssd", "edaUs"):
            sources[name] = self._origin(name)

        # 雷达模式下雷达测不到的字段不下发，避免把模拟值当成实测值。
        for name in _SIM_ONLY_FIELDS:
            if self.source_mode is SourceMode.RADAR:
                values[name] = None
                sources[name] = "missing"

        for name in phase.drop_fields:
            values[name] = None
            sources[name] = "missing"

        status = phase.device_status
        if status is not DeviceStatus.CONNECTED:
            # 断连时没有可用生理数据，只保留设备状态，让上层判定"数据不足"。
            for name in values:
                values[name] = None
                sources[name] = "missing"

        # 偶发丢包：真实雷达会出现 1-2 帧字段缺失，用于验证不误触发。
        if status is DeviceStatus.CONNECTED and self._rng.random() < 0.01:
            victim = self._rng.choice(("respBpm", "heartRateBpm"))
            values[victim] = None
            sources[victim] = "missing"

        return VitalFrame(
            timestamp=ts,
            sourceMode=self.source_mode,
            respBpm=values["respBpm"],
            heartRateBpm=values["heartRateBpm"],
            hrvRmssd=values["hrvRmssd"],
            edaUs=values["edaUs"],
            motionLevel=round(phase.motion_level + self._rng.uniform(-0.01, 0.01), 3),
            signalQuality=round(
                max(0.0, min(100.0, phase.signal_quality + self._rng.uniform(-1.5, 1.5))), 1
            ),
            deviceStatus=status,
            fieldSources=sources,  # type: ignore[arg-type]
            scenario=self.scenario.key,
        )

    # ------------------------------------------------------------- 内部实现 ----
    def _origin(self, field: str) -> str:
        if self.source_mode is SourceMode.SIMULATION:
            return "simulation"
        if self.source_mode is SourceMode.RADAR:
            return "radar" if field in _RADAR_FIELDS else "missing"
        # radar_plus_simulation：雷达自身测到的标 radar，其余标 simulation。
        return "radar" if field in _RADAR_FIELDS else "simulation"

    def _value(self, base: float, noise: float, drift: float) -> float:
        # 慢漂移 + 高频噪声，避免曲线过于完美而不像真实信号。
        wander = math.sin(self.clock * drift) * noise * 0.6
        return round(base + wander + self._rng.gauss(0.0, noise), 2)


def _derive_seed(profile_id: str, scenario_key: str) -> int:
    # 用 crc32 而不是内置 hash：内置 hash 受 PYTHONHASHSEED 影响，跨进程不可复现。
    return zlib.crc32(f"{profile_id}:{scenario_key}".encode("utf-8"))
