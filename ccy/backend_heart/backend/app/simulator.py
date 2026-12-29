"""仅心率场景模拟器。"""

from __future__ import annotations

import math
import random
import zlib

from .scenarios import Phase, Scenario
from .schemas import DeviceStatus, SourceMode, VitalFrame

_HEART_RATE_NOISE = 1.4


class Simulator:
    """一个场景直接生成一条可复现的心率数据流。"""

    def __init__(self, scenario: Scenario,
                 source_mode: SourceMode = SourceMode.SIMULATION,
                 seed: int | None = None,
                 start_timestamp_ms: int = 1_730_000_000_000) -> None:
        self.scenario = scenario
        self.source_mode = source_mode
        self.start_timestamp_ms = start_timestamp_ms
        self._rng = random.Random(seed if seed is not None else _derive_seed(scenario.key))
        self._index = 0
        self._phase_elapsed = 0.0
        self.clock = 0.0

    @property
    def phase(self) -> Phase:
        return self.scenario.phases[self._index]

    @property
    def phase_name(self) -> str:
        return self.phase.name

    def advance(self, dt: float, visited_states: set[str], advance_phases: bool = True) -> None:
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

    def frame(self) -> VitalFrame:
        phase = self.phase
        ts = self.start_timestamp_ms + int(self.clock * 1000)
        center = phase.heart_rate_bpm
        if center is None:
            center = self.scenario.baseline_heart_rate_bpm * phase.hr_mult
        heart_rate = self._value(center, _HEART_RATE_NOISE * phase.noise_scale)
        if phase.name == "sustained_high":
            heart_rate = max(120.1, heart_rate)
        elif phase.name == "sustained_low":
            heart_rate = min(59.9, heart_rate)

        status = phase.device_status
        if phase.drop_heart_rate or status is not DeviceStatus.CONNECTED:
            heart_rate = None
        source = "simulation" if self.source_mode is SourceMode.SIMULATION else "radar"
        if heart_rate is None:
            source = "missing"

        return VitalFrame(
            timestamp=ts,
            sourceMode=self.source_mode,
            heartRateBpm=heart_rate,
            motionLevel=round(phase.motion_level + self._rng.uniform(-0.01, 0.01), 3),
            signalQuality=round(max(0.0, min(100.0, phase.signal_quality + self._rng.uniform(-1.5, 1.5))), 1),
            deviceStatus=status,
            fieldSources={"heartRateBpm": source},
            scenario=self.scenario.key,
        )

    def _value(self, base: float, noise: float) -> float:
        wander = math.sin(self.clock * 0.21) * noise * 0.6
        return round(base + wander + self._rng.gauss(0.0, noise), 2)


def _derive_seed(scenario_key: str) -> int:
    return zlib.crc32(scenario_key.encode("utf-8"))
