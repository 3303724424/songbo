"""API 请求模型。"""

from __future__ import annotations

from pydantic import BaseModel, Field


class CreateSessionIn(BaseModel):
    userName: str = Field(default="体验者", max_length=40)
    demoMode: bool = False


class BindDeviceIn(BaseModel):
    deviceId: str = Field(min_length=1, max_length=64)
    source: str = "band"


class QuestionnaireIn(BaseModel):
    answers: dict[str, str]
    moodBefore: dict | None = None


class FrameIn(BaseModel):
    hr: float | None = None
    rmssd: float | None = None
    br: float | None = None
    spo2: float | None = None
    motion: float | None = None
    rr: list[float] | None = None
    src: str | None = None
    quality: float | None = None


class PpgIn(BaseModel):
    """PPG 原始数据入口：要么给采样点数组，要么给设备一行 ``ADC,HR,SPO2``。"""

    samples: list[float] | None = None
    fs: float = 125.0
    spo2: float | None = None
    line: str | None = None


class PpgReplayIn(BaseModel):
    """回放：合成一段指定心率/HRV 的波形走完整链路（无手环时验收用）。"""

    seconds: float = 20.0
    hr: float = 74.0
    rmssd: float = 32.0
    fs: float = 125.0
    stepSeconds: float = 10.0
    seed: int = 7


class MoodAfterIn(BaseModel):
    mood: dict


class FeedbackIn(BaseModel):
    """听后 1 秒微反馈。"""

    level: str = Field(min_length=1, max_length=20,
                       description="relaxed 明显放松 / calm 一般平静 / mismatch 不太贴合")


class AudioPatchIn(BaseModel):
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
