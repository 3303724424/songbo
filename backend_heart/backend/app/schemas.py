"""对外数据契约。

心率单指标输入接口：

    { "timestamp": 1730000000000, "sourceMode": "radar_plus_simulation",
      "heartRateBpm": 78,
      "motionLevel": 0.1, "signalQuality": 92, "deviceStatus": "connected" }

B 组在此之上追加 ``fieldSources``（字段来源标记），用于满足
"禁止把模拟值当作真实雷达测得的数据展示"这条硬约束。
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

# 参与基线/状态判断的指标。key 与 A 组契约字段名保持一致。
# 判定链路与数据契约只保留心率。
METRIC_FIELDS: tuple[str, ...] = ("heartRateBpm", "hrvRmssd")

# +1 表示"数值升高是不利方向"，-1 表示"数值降低是不利方向"。
METRIC_DIRECTION: dict[str, int] = {
    "heartRateBpm": +1,
    "hrvRmssd": -1,
}


class SourceMode(str, Enum):
    PPG = "ppg"
    """数据来源模式（A 组负责实现，B 组负责消费）。"""

    RADAR = "radar"
    SIMULATION = "simulation"
    RADAR_PLUS_SIMULATION = "radar_plus_simulation"


class DeviceStatus(str, Enum):
    CONNECTED = "connected"
    RECONNECTING = "reconnecting"
    DISCONNECTED = "disconnected"
    ERROR = "error"


FieldOrigin = Literal["radar", "simulation", "ppg", "missing"]


class VitalFrame(BaseModel):
    """A 组统一数据流的一帧。"""

    model_config = ConfigDict(extra="forbid")

    timestamp: int = Field(description="毫秒时间戳（epoch ms）")
    sourceMode: SourceMode = SourceMode.SIMULATION
    heartRateBpm: float | None = Field(default=None, description="心率 次/分")
    deviceHeartRateBpm: float | None = Field(default=None, description="设备上报的心率，次/分，用于体验记录")
    hrvRmssd: float | None = Field(default=None, description="有效窗口内 RMSSD，毫秒")
    spo2: float | None = Field(default=None, description="设备血氧读数，仅记录，不参与紧绷评分")
    motionLevel: float = Field(default=0.0, description="体动强度 0-1")
    signalQuality: float = Field(default=100.0, description="信号质量 0-100")
    deviceStatus: DeviceStatus = DeviceStatus.CONNECTED
    fieldSources: dict[str, FieldOrigin] = Field(
        default_factory=dict, description="每个字段的来源：radar / simulation / missing"
    )
    scenario: str | None = Field(default=None, description="模拟场景标记，真实数据为 None")


class SessionState(str, Enum):
    """会话状态。

    前 5 个来自文档的状态机；``baseline_collecting`` 是 ``steady`` 之前的
    采集子阶段（文档要求"会话开始后先采集 3-5 分钟"），``ended`` 为终态。
    """

    IDLE = "idle"
    BASELINE_COLLECTING = "baseline_collecting"
    STEADY = "steady"
    RELAXATION_SUGGESTED = "relaxation_suggested"
    INTERVENTION_GUIDING = "intervention_guiding"
    INTERVENTION_RUNNING = "intervention_running"
    INTERVENTION_RETESTING = "intervention_retesting"
    POST_SESSION = "post_session"
    DATA_UNAVAILABLE = "data_unavailable"
    ENDED = "ended"


class QualityGate(str, Enum):
    """数据质量门禁的判定结果，用于会话日志里"为什么不做判断"。

    体动 / 低质量 / 断连 / 基线不可用是四种不同的失败原因，
    必须各自可辨——否则现场看面板只会得到一句笼统的"数据不足"。
    """

    OK = "ok"
    DEVICE_NOT_CONNECTED = "device_not_connected"
    LOW_SIGNAL_QUALITY = "low_signal_quality"
    MOTION_ARTIFACT = "motion_artifact"
    FIELD_MISSING = "field_missing"
    FRAME_STALE = "frame_stale"
    NO_SOURCE = "no_source"
    BASELINE_UNAVAILABLE = "baseline_unavailable"


class TrendResult(str, Enum):
    """结果页允许出现的三种表述，禁止诊断性结论。"""

    STEADIER = "趋势更平稳"
    NO_CLEAR_CHANGE = "未观察到明显变化"
    INSUFFICIENT_DATA = "数据不足"


# ---------------------------------------------------------------- API DTO ----


class SessionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sourceMode: SourceMode = SourceMode.SIMULATION
    scenario: str = Field(default="steady", description="8 个固定心率场景之一")
    demoMode: bool = Field(default=False, description="演示模式：压缩基线/触发/播放时长")
    interventionSeconds: float | None = Field(default=None, description="声景时长，默认 180s")
    soundscapeId: str | None = Field(default=None, description="D 组声景版本标识")
    soundscapeVersion: str | None = None
    operator: str | None = Field(default=None, description="操作人，用于内部跑测追溯")
    seed: int | None = Field(default=None, description="随机种子，保证场景可复现")
    # 产品层数据来源：无手环时只依赖问卷；选择手环时当前使用模拟生理数据。
    dataMode: Literal["questionnaire", "simulated_device", "real_device"] = "simulated_device"
    questionnaire: dict[str, Any] = Field(default_factory=dict)
    backgroundKind: Literal["nature", "story", "mixed", "random"] = "nature"
    backgroundVolume: float = Field(default=0.22, ge=0.0, le=1.0)
    totalSeconds: float | None = Field(default=None, ge=60, le=3600)


class SessionView(BaseModel):
    tensionTimeline: list[dict] = Field(default_factory=list)
    heartRateTimeline: list[dict] = Field(default_factory=list)
    liveHeartRateTimeline: list[dict] = Field(default_factory=list, description="播放页最近一分钟的心率预览")
    totalSeconds: float | None = None
    id: str
    state: SessionState
    sourceMode: SourceMode
    scenario: str
    scenarioTitle: str
    judgementName: str | None = Field(
        default=None, description="低质量或断连时统一返回：不可判定场景"
    )
    ratingMessage: str | None = Field(
        default=None, description="未生成评级的具体原因"
    )
    clock: float
    baselineProgress: float
    baselineReady: bool
    baselineSamples: int
    qualityGate: QualityGate
    qualityReason: str | None = None
    qualityGateTitle: str | None = Field(
        default=None, description="门禁短标题（设备断连/体动过强/基线不可用…），供 C 组做标题"
    )
    tensionSeconds: float
    adverseMetrics: list[str] = Field(default_factory=list)
    stressScore: float = 0.0
    interventionElapsed: float | None = None
    interventionSeconds: float | None = None
    continuousPlaybackUntilStopped: bool = Field(
        default=False, description="True 时不自动结束，必须由用户手动停止播放"
    )
    continuousRetestElapsed: float | None = None
    continuousRetestSeconds: float | None = None
    continuousRetestSamples: int = 0
    continuousRetestMeanHeartRate: float | None = None
    suggestedAt: float | None = None
    suggestionCount: int = 0
    trend: TrendResult | None = None
    algorithmVersion: str
    soundscapeVersion: str | None = None
    events: int = 0
    # --- 情绪层（B 组自研算法，C 组只读展示）---
    emotionLabel: str | None = Field(
        default=None,
        description="agitated / calm / low",
    )
    emotionDisplay: str | None = Field(
        default=None, description="给人看的状态名：躁动/平静/低缓"
    )
    emotionSummary: str | None = Field(default=None, description="可解释的一句话依据")
    arousal: float = Field(default=0.0, description="唤醒度，相对自身基线，正为更激活")
    comfort: float = Field(default=0.0, description="舒适度，相对自身基线，正为更舒适")
    emotionIntensity: float = Field(default=0.0, ge=0.0, le=1.0)
    emotionConfidence: float = Field(default=0.0, ge=0.0, le=1.0)
    emotionDrivers: list[dict] = Field(default_factory=list, description="主导指标及解释")
    # --- 连续状态向量（情绪/压力/推荐同源，C 组可直接画三维图）---
    stressScoreFromVector: float = Field(
        default=0.0, description="与 stressScore 同值，标明它来自同一个 StateVector"
    )
    emotionVad: list[float] | None = Field(
        default=None, description="当前 [V, A, D]，V/D 为 -1..1、A 为 0..1，随强度连续变化"
    )
    goalVad: list[float] | None = Field(default=None, description="推荐所朝的目标 [V, A, D]")
    emotionAgreement: float = Field(default=0.0, ge=0.0, le=1.0, description="指标方向一致度")
    emotionStability: float = Field(default=0.0, ge=0.0, le=1.0, description="窗口内波动稳定性")
    # v2.0.0：平静不播放音声。面板据 emotionPlaySound 显示"当前平静，无需音声"，
    # 据 emotionSustainedSeconds / emotionSuggestAfterSeconds 显示还差多久提示。
    emotionPlaySound: bool = Field(default=False, description="当前情绪是否需要播放音声")
    emotionSustainedSeconds: float = Field(
        default=0.0, ge=0.0, description="当前情绪已持续的秒数（情绪一变即清零）"
    )
    emotionSuggestAfterSeconds: float = Field(
        default=60.0, description="非平静情绪需持续多久才提示播放"
    )
    suggestReason: str | None = Field(
        default=None, description="最近一次提示的原因，形如「检测到持续「躁动」62 秒」"
    )
    # --- 推荐（B 组规则表输出）---
    recommendedAudioId: str | None = Field(default=None, description="当前 Top-1 音频编号")
    recommendedAudioVersion: str | None = None
    recommendations: list[dict] = Field(default_factory=list, description="Top-N 候选与理由")
    recommendationRulesVersion: str | None = None
    audioCatalogVersion: str | None = None
    recommendationFallback: bool = Field(default=False, description="规则未覆盖，走了兜底")
    emotionDisclaimer: str | None = Field(default=None, description="固定免责表述，原文展示")
    # --- 给观测面板用的实时数据（不参与判断） ---
    latestFrame: VitalFrame | None = Field(default=None, description="最新一帧生理数据")
    baselineCenter: dict[str, float] | None = Field(
        default=None, description="个人基线中位数，用于展示与自身基线的对比"
    )
    scenarioPhase: str | None = Field(default=None, description="模拟场景当前阶段名")
    # --- 信息标识：说清"现在看到的是什么、为什么会这样" ---
    dataIsSimulated: bool = Field(
        default=True, description="当前是否是模拟/补全数据（面板必须显著标注）"
    )
    scenarioExpectedEmotions: list[str] = Field(
        default_factory=list, description="本场景预期出现的情绪标签，用于对照"
    )
    scenarioDataNote: str | None = Field(
        default=None, description="本场景的数据行为说明（例如是否有恢复阶段）"
    )
    playbackCoupledToData: bool = Field(
        default=False,
        description="播放是否会影响后续生理数据。False 时复测不改善属预期，不是算法失效",
    )
    medicalAlertText: str | None = Field(
        default=None, description="本场景配置的就医提示文案（只有持续偏高/持续偏低场景才有）"
    )
    medicalAlertSeconds: float | None = Field(
        default=None, description="从确认播放起多少秒后弹出就医提示"
    )
    medicalAlertElapsed: float | None = Field(
        default=None, description="从确认播放起已过去的秒数，未确认播放时为 None"
    )
    medicalAlertActive: bool = Field(
        default=False, description="是否已到时间，界面应弹出就医提示"
    )
    trendNote: str | None = Field(
        default=None, description="复测结论的人话解释，避免把场景设定当成疗效结论"
    )
    retestRealtime: dict | None = Field(
        default=None,
        description="后端按当前复测数据持续计算的均值、判定线和说明；前端只展示",
    )
    zscoresClipped: list[str] = Field(
        default_factory=list,
        description="撞到 z 截断上限的指标。非空说明偏离已超出量程，数值不再线性可比",
    )
    # --- 会话结果评估（这次播放有没有观察到改善，以及能否据此评价该用户）---
    outcomeVerdict: str | None = Field(
        default=None,
        description="not_attempted / insufficient_data / improved / no_clear_change",
    )
    outcomeVerdictText: str | None = Field(default=None, description="结果的中文表述")
    outcomeConclusive: bool | None = Field(
        default=None,
        description="能否据此评价该用户。模拟/补全数据一律 False，只作流程记录",
    )
    outcomeReasons: list[str] = Field(default_factory=list, description="为什么是这个结论")
    needsFollowUp: bool = Field(
        default=False, description="播放过、能下结论、且未观察到改善——值得人工看一眼"
    )
    # --- 自主评价（只作会前/会后对照，不参与实时心率判断）---
    baselineSelfReport: dict | None = Field(
        default=None, description="播放前主观紧张度、舒适度；不参与实时判定"
    )
    postSelfReport: dict | None = Field(
        default=None, description="播放后主观评价；不参与实时判定"
    )
    selfReportComparison: dict | None = Field(
        default=None, description="后端生成的前后自评对照；不能替代心率趋势"
    )
    realtimeAssessmentMethod: str = Field(
        default="实时判定：心率 100%，自主评价 0%",
        description="防止前端或使用者误把自评当作实时判定输入",
    )
    dataMode: str = "simulated_device"
    questionnaire: dict[str, Any] = Field(default_factory=dict)
    backgroundKind: str = "nature"
    backgroundVolume: float = 0.22


class FrameAccepted(BaseModel):
    """``POST /api/frames`` 的应答：A 组据此判断要不要重发。"""

    accepted: bool
    duplicate: bool = False
    reason: str | None = None
    serverTime: float = Field(description="服务端单调时钟，秒")
    source: dict = Field(default_factory=dict)


class SelfReportRequest(BaseModel):
    tension: int | None = Field(default=None, ge=0, le=10, description="紧张度 0-10")
    comfort: int | None = Field(default=None, ge=0, le=10, description="舒适度 0-10")
    willingness: int | None = Field(default=None, ge=0, le=10, description="再次使用意愿 0-10")
    discomfort: str | None = Field(default=None, description="不适情况（自由文本）")


class BaselineSelfReportRequest(BaseModel):
    """播放前的主观感受记录。

    它只用于会后与播放后自评并列展示，绝不进入心率三分类、唤醒度、
    舒适度或推荐算法。这使连续监测仍完全由后端心率链路负责。
    """

    tension: int | None = Field(default=None, ge=0, le=10, description="当前紧张度 0-10")
    comfort: int | None = Field(default=None, ge=0, le=10, description="当前舒适度 0-10")


class InterventionAction(str, Enum):
    ACCEPT = "accept"
    BASELINE_COMPLETE = "baseline_complete"
    DECLINE = "decline"
    PAUSE = "pause"
    RESUME = "resume"
    STOP = "stop"
    FINISH = "finish"


class InterventionRequest(BaseModel):
    action: InterventionAction
    reason: str | None = Field(default=None, description="停止/拒绝原因，写入日志")
    elapsedSeconds: float | None = Field(default=None, description="C 组播放器上报的实际播放进度")
    withVoiceGuide: bool = Field(
        default=False,
        description="确认播放后先进入人声引导；引导结束前不累计颂钵播放时长",
    )


class TickRequest(BaseModel):
    dt: float = Field(default=1.0, gt=0, le=600, description="推进的秒数（回放/联调用）")
