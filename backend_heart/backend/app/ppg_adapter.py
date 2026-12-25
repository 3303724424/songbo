"""将交接材料的 PPG 输出接入现有会话；只接受新鲜数据，不补造指标。"""
import time
from pydantic import BaseModel, ConfigDict
from .schemas import VitalFrame, SourceMode, DeviceStatus


class Values(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)


class HRV(Values):
    rmssd: float | None = None
    window_sec: float = 0
    beats: int = 0


class Signal(Values):
    quality: float = 0


class Device(Values):
    hr: float | None = None
    spo2: float | None = None


class PPGPacket(Values):
    ts: float
    state: str
    hr: float | None = None
    hrv: HRV | None = None
    signal: Signal | None = None
    device: Device | None = None


def to_frame(packet: PPGPacket, now: float | None = None) -> VitalFrame:
    now = time.time() if now is None else now
    if not -2 <= now - packet.ts <= 3:
        raise ValueError("PPG 数据已过期或时间戳超前，请检查采集端时钟")
    valid = packet.state == "ok"
    quality = packet.signal.quality if valid and packet.signal else 0
    hrv = packet.hrv
    rmssd = hrv.rmssd if valid and hrv and hrv.window_sec >= 30 and hrv.beats >= 20 else None
    device_hr = packet.device.hr if valid and packet.device else None
    return VitalFrame(timestamp=round(packet.ts * 1000), sourceMode=SourceMode.PPG,
        heartRateBpm=packet.hr if valid else None, hrvRmssd=rmssd,
        deviceHeartRateBpm=device_hr,
        spo2=packet.device.spo2 if valid and packet.device else None,
        signalQuality=quality,
        deviceStatus=DeviceStatus.CONNECTED if valid else DeviceStatus.RECONNECTING,
        fieldSources={"heartRateBpm": "ppg" if valid else "missing",
                      "deviceHeartRateBpm": "ppg" if device_hr is not None else "missing",
                      "hrvRmssd": "ppg" if rmssd is not None else "missing",
                      "spo2": "ppg" if valid and packet.device and packet.device.spo2 is not None else "missing"})


def device_status(hub) -> dict:
    frame, received = hub.latest()
    fresh = bool(frame and received is not None and time.monotonic() - received <= 3
                 and -2 <= time.time() - frame.timestamp / 1000 <= 3)
    # 连接状态表示数据链路在线；信号质量和 HRV 就绪分别单独报告。
    connected = bool(fresh and frame.sourceMode is SourceMode.PPG
        and frame.deviceStatus is DeviceStatus.CONNECTED and frame.heartRateBpm is not None)
    signal_usable = bool(connected and frame.signalQuality >= 60)
    return {"connected": connected, "dataMode": "real_device", "sourceMode": "ppg",
        "signalUsable": signal_usable,
        "hrvReady": bool(signal_usable and frame.hrvRmssd is not None),
        "lastFrame": frame.model_dump(mode="json") if fresh else None,
        "message": ("手环已连接，信号质量偏低，请调整佩戴" if connected and not signal_usable
                    else "手环数据已接入" if signal_usable else "尚未收到有效手环心率，请检查采集服务与设备")}
