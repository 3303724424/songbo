"""个人基线。

文档要求：会话开始后先采集 3-5 分钟，所有判断只比较用户自身基线。
因此基线必须是稳健统计（中位数 + MAD）：MAD 不受个别异常帧影响，
比均值+标准差更适合"用户自己和自己比"。
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass, field

from .config import Settings
from .schemas import METRIC_FIELDS, METRIC_DIRECTION, QualityGate, VitalFrame


@dataclass
class BaselineModel:
    """某个会话的个人基线。"""

    seconds: float
    samples: int
    center: dict[str, float] = field(default_factory=dict)
    scale: dict[str, float] = field(default_factory=dict)
    z_clip: float = 5.0

    def zscores(self, frame: VitalFrame) -> dict[str, float]:
        """返回"不利方向为正"的 z 分数，仅包含有基线的指标。"""
        out: dict[str, float] = {}
        for name, center in self.center.items():
            value = getattr(frame, name)
            if value is None:
                continue
            scale = self.scale.get(name) or 1.0
            z = METRIC_DIRECTION[name] * (value - center) / scale
            out[name] = max(-self.z_clip, min(self.z_clip, z))
        return out

    def to_dict(self) -> dict:
        return {
            "seconds": round(self.seconds, 1),
            "samples": self.samples,
            "center": {k: round(v, 3) for k, v in self.center.items()},
            "scale": {k: round(v, 3) for k, v in self.scale.items()},
        }


class BaselineCollector:
    """采集基线窗口，窗口结束后给出 BaselineModel。"""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.elapsed = 0.0
        self.total_frames = 0
        self._valid: list[dict[str, float]] = []
        self._model: BaselineModel | None = None
        self.gate = QualityGate.OK

    # ------------------------------------------------------------------ 采集 ----
    def add(self, frame: VitalFrame, dt: float, gate: QualityGate) -> None:
        self.elapsed += dt
        self.total_frames += 1
        self.gate = gate
        if gate is not QualityGate.OK:
            return
        sample: dict[str, float] = {}
        for name in self.settings.required_metrics:
            value = getattr(frame, name)
            if value is not None:
                sample[name] = float(value)
        if sample:
            self._valid.append(sample)

    @property
    def finished(self) -> bool:
        return self.elapsed >= self.settings.baseline_seconds

    @property
    def progress(self) -> float:
        if self.settings.baseline_seconds <= 0:
            return 1.0
        return min(1.0, self.elapsed / self.settings.baseline_seconds)

    @property
    def valid_ratio(self) -> float:
        if self.total_frames == 0:
            return 0.0
        return len(self._valid) / self.total_frames

    @property
    def valid_samples(self) -> int:
        """通过质量门禁被纳入基线的帧数（日志用于解释"为什么基线不可用"）。"""
        return len(self._valid)

    def build(self) -> BaselineModel | None:
        """构建基线。有效数据不足时返回 None（对应"基线不可用"）。"""
        if self._model is not None:
            return self._model
        if len(self._valid) < self.settings.baseline_min_samples:
            return None
        if self.valid_ratio < self.settings.baseline_min_valid_ratio:
            return None

        center: dict[str, float] = {}
        scale: dict[str, float] = {}
        for name in self.settings.required_metrics:
            values = [s[name] for s in self._valid if name in s]
            # 有效样本太少的指标不建基线，该指标自动退出权重计算。
            if len(values) < max(5, len(self._valid) // 3):
                continue
            med = statistics.median(values)
            mad = statistics.median([abs(v - med) for v in values])
            robust_sigma = 1.4826 * mad
            # 三重下限：相对中位数（防 z 爆炸）+ 生理学绝对下限（防 MAD=0）
            relative = abs(med) * self.settings.min_scale_relative
            absolute = metric_floor(name, self.settings.metric_scale_floor)
            center[name] = med
            scale[name] = max(robust_sigma, relative, absolute, 1e-6)

        if any(name not in center for name in self.settings.required_metrics):
            # 当前算法只依靠心率；只要心率基线有效即可开始判断。
            return None
        self._model = BaselineModel(
            self.elapsed, len(self._valid), center, scale, self.settings.z_clip
        )
        return self._model


def metric_weight(name: str, weights: tuple[tuple[str, float], ...]) -> float:
    for key, weight in weights:
        if key == name:
            return weight
    return 0.0


def metric_floor(name: str, floors: tuple[tuple[str, float], ...]) -> float:
    """该指标的生理学绝对尺度下限（防 MAD=0 时 z 爆炸）。"""
    for key, value in floors:
        if key == name:
            return value
    return 0.0
