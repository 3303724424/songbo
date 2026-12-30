"""API 请求模型。"""

from __future__ import annotations

from pydantic import BaseModel, Field, ConfigDict
from typing import Literal


class CreateSessionIn(BaseModel):
    userName: str = Field(default="体验者", max_length=40)
    demoMode: bool = False
    userId: str | None = Field(default=None, min_length=1, max_length=128)
    rememberBaseline: bool = False


class BindDeviceIn(BaseModel):
    deviceId: str = Field(min_length=1, max_length=64)
    source: str = "band"


class BleConnectIn(BaseModel):
    fs: float | None = Field(default=125.0, ge=10, le=1000, allow_inf_nan=False)
    hrvUnit: Literal["ms", "s", "unknown"] = "ms"
    characteristic: str | None = Field(default="0000fff2-0000-1000-8000-00805f9b34fb", max_length=64)
    framing: Literal["packet", "line"] = "line"


class QuestionnaireIn(BaseModel):
    answers: dict[str, str]
    moodBefore: dict | None = None
    age: int | None = Field(default=None, ge=18, le=120)
    historicalBaseline: dict[str, float] | None = None
    timezoneOffsetMinutes: int | None = Field(default=None, ge=-840, le=840)


class FrameIn(BaseModel):
    hr: float | None = None
    rmssd: float | None = None
    br: float | None = None
    spo2: float | None = None
    motion: float | None = None
    stillnessPct: float | None = None
    rr: list[float] | None = None
    src: str | None = None
    quality: float | None = None
    hrvValidPct: float | None = Field(default=None, ge=0, le=100)
    timestamp: float | None = Field(default=None, gt=0, allow_inf_nan=False)


class PpgIn(BaseModel):
    """PPG 原始数据入口：采样点数组或设备一行 ADC,HR,HRV。"""

    samples: list[float] | None = None
    fs: float = Field(default=125.0, ge=10, le=1000)
    spo2: float | None = None
    line: str | None = None


class PpgReplayIn(BaseModel):
    """回放：合成一段指定心率/HRV 的波形走完整链路（无手环时验收用）。"""

    seconds: float = 20.0
    hr: float = 74.0
    rmssd: float = 32.0
    fs: float = Field(default=125.0, ge=10, le=1000)
    stepSeconds: float = 10.0
    seed: int = 7


class MoodAfterIn(BaseModel):
    mood: dict


class FeedbackIn(BaseModel):
    """听后 1 秒微反馈。"""

    level: str = Field(min_length=1, max_length=20,
                       description="relaxed 明显放松 / calm 一般平静 / mismatch 不太贴合")


class AudioPatchIn(BaseModel):
    trackTier: str | None = None
    enabled: bool | None = None
    title: str | None = None
    tone: str | None = None
    timbre: str | None = None
    scene: str | None = None
    stage: str | None = None
    text: str | None = None
    setNo: int | None = None
    # 表 1 资产接收位
    category: str | None = None
    scenes: list[str] | None = None
    material: str | None = None
    applicableState: str | None = None
    matchRule: str | None = None
    timbreNote: str | None = None
    pitchHz: float | None = None
    lufs: float | None = None
    wuxingElement: str | None = None
    referenceNote: str | None = None
    strikeCount: int | None = None
    relPath: str | None = None


class ImportDirIn(BaseModel):
    """本地素材目录导入（引导词表 + 同目录音频）。"""

    dir: str = Field(min_length=1, description="素材目录绝对路径")
    table: str | None = Field(default=None, description="表格文件名（.csv/.xlsx），不填则只列文件")
    defaultRole: str = "voice"
    dryRun: bool = False


class ActivityIn(BaseModel):
    timestamp: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    acceleration: list[tuple[float, float, float]] | None = None
    counts: list[float] | None = None
    fs: float = Field(default=50, ge=5, le=2000, allow_inf_nan=False)
    epochSeconds: float = Field(default=1, ge=0.5, le=60, allow_inf_nan=False)
    threshold: float = Field(default=0.02, ge=0, allow_inf_nan=False)


class OpenResponse(BaseModel):
    model_config = ConfigDict(extra="allow")


class ActivityOut(OpenResponse):
    usable: bool
    motion: float | None = None
    stillnessPct: float | None = None
    reason: str
    method: str


class VitalsOut(OpenResponse):
    state: str
    vitals: dict | None = None
    activity: dict | None = None
    phyBaseline: dict | None = None
    tension: dict | None = None
    tensionLive: dict | None = None
    frames: dict[str, int]


class ScoreDetailOut(OpenResponse):
    mode: str
    scores: dict[str, float]
    ranked: list[str]
    effectiveWeights: dict[str, float]
    perTone: dict[str, dict]
    safetyFlags: list[str]
    provisional: bool


class RecommendationScoreOut(OpenResponse):
    primaryTone: str
    backupTone: str | None = None
    scores: dict[str, float]
    scoringDetail: ScoreDetailOut | None = None


class SessionOut(OpenResponse):
    id: str
    state: str
    wuyin: RecommendationScoreOut | None = None


class DeviceDataIn(BaseModel):
    """Normalized adapter envelope. Device-specific BLE clients supply this payload."""
    deviceId: str = Field(min_length=1, max_length=64)
    timestamp: float = Field(gt=0, allow_inf_nan=False)
    hr: float | None = None
    rmssd: float | None = None
    rmssdUnit: Literal["ms", "s"] = "ms"
    br: float | None = None
    brUnit: Literal["breaths/min", "Hz"] = "breaths/min"
    spo2: float | None = None
    motion: float | None = Field(default=None, ge=0, le=1)
    stillnessPct: float | None = Field(default=None, ge=0, le=100)
    quality: float | None = Field(default=None, ge=0, le=100)
    hrvValidPct: float | None = Field(default=None, ge=0, le=100)
    rr: list[float] | None = None
    rrUnit: Literal["ms", "s"] = "ms"
