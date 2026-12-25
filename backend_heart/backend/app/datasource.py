"""A 组统一数据流接入。

B 组不关心雷达型号和串口细节，只消费 A 组的统一 JSON。为了"直接读取"，
这一层顺带做三件防护（文档 A 组要求处理断连/丢包/重复包/异常值，
B 组这一侧只做最朴素的兜底，避免脏数据污染基线和误触发）：
- 裁剪越界值；
- 丢弃重复包（timestamp 不递增）；
- 断连/缺字段明显时直接标记，交由质量门禁判数据不足。
"""

from __future__ import annotations

import threading

from .schemas import DeviceStatus, SourceMode, VitalFrame

# 合理物理范围，用于裁剪异常值。
_BOUNDS: dict[str, tuple[float, float]] = {
    "respBpm": (4.0, 60.0),
    "heartRateBpm": (30.0, 220.0),
    "deviceHeartRateBpm": (30.0, 220.0),
    "hrvRmssd": (0.0, 300.0),
    "spo2": (50.0, 100.0),
    "edaUs": (0.0, 40.0),
    "motionLevel": (0.0, 1.0),
    "signalQuality": (0.0, 100.0),
}


def sanitize(frame: VitalFrame) -> VitalFrame:
    """裁剪到合理范围；超范围字段视为缺失而不是强行接受。"""
    data = frame.model_dump()
    for name, (low, high) in _BOUNDS.items():
        value = data.get(name)
        if value is None:
            continue
        if not isinstance(value, (int, float)) or value != value:  # NaN
            data[name] = None if name not in ("motionLevel", "signalQuality") else 1.0
            continue
        if name in ("motionLevel", "signalQuality"):
            data[name] = float(min(high, max(low, value)))
        elif not (low <= value <= high):
            data[name] = None
            data.setdefault("fieldSources", {})[name] = "missing"
    return VitalFrame(**data)


class FrameHub:
    """A 组推送的最新一帧（设备级）。

    A 组每帧 POST 到这里；任何会话都可以读最新帧。用锁保证多线程安全，
    时间戳不递增的重复包直接丢弃。
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._latest: VitalFrame | None = None
        self._received_at: float | None = None
        self.dropped_duplicates = 0
        self.received = 0

    def push(self, frame: VitalFrame, now: float) -> bool:
        frame = sanitize(frame)
        with self._lock:
            self.received += 1
            if self._latest is not None and frame.timestamp <= self._latest.timestamp:
                self.dropped_duplicates += 1
                return False
            self._latest = frame
            self._received_at = now
            return True

    def latest(self) -> tuple[VitalFrame | None, float | None]:
        with self._lock:
            return self._latest, self._received_at

    @property
    def source_mode(self) -> SourceMode | None:
        frame, _ = self.latest()
        return frame.sourceMode if frame else None

    def status(self) -> dict:
        frame, received_at = self.latest()
        return {
            "hasFrame": frame is not None,
            "lastReceivedAt": received_at,
            "received": self.received,
            "droppedDuplicates": self.dropped_duplicates,
            "sourceMode": frame.sourceMode.value if frame else None,
            "deviceStatus": frame.deviceStatus.value if frame else None,
            "lastFrame": frame.model_dump(mode="json") if frame else None,
        }


def disconnected_frame(previous: VitalFrame | None) -> VitalFrame:
    """A 组长时间没数据时，构造一帧"断连"占位，让判定走数据不足分支。"""
    base = previous.model_dump() if previous else {}
    base.update(
        {
            "hrvRmssd": None,
            "heartRateBpm": None,
            "deviceHeartRateBpm": None,
            "spo2": None,
            "deviceStatus": DeviceStatus.DISCONNECTED,
        }
    )
    base.setdefault("sourceMode", SourceMode.RADAR)
    base.setdefault("timestamp", 0)
    return VitalFrame(**base)
