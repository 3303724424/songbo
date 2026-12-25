"""对外数据契约。

严格对齐《颂钵项目四组落地执行计划》第 3 节 A 组统一输出接口：

    { "timestamp": 1730000000000, "sourceMode": "radar_plus_simulation",
      "respBpm": 18, "heartRateBpm": 78, "hrvRmssd": 31, "edaUs": 4.2,
      "motionLevel": 0.1, "signalQuality": 92, "deviceStatus": "connected" }

B 组在此之上追加 ``fieldSources``（字段来源标记），用于满足
"禁止把模拟 HRV 当作真实雷达测得的数据展示"这条硬约束。
"""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field

# 参与基线/状态判断的指标。key 与 A 组契约字段名保持一致。
METRIC_FIELDS: tuple[str, ...] = ("respBpm", "heartRateBpm", "hrvRmssd", "edaUs")

# +1 表示"数值升高是不利方向"，-1 表示"数值降低是不利方向"。
METRIC_DIRECTION: dict[str, int] = {
    "respBpm": +1,
    "heartRateBpm": +1,
    "hrvRmssd": -1,
    "edaUs": +1,
}


class SourceMode(str, Enum):
    """数据来源模式（A 组负责实现，B 组负责消费）。"""

    RADAR = "radar"
    SIMULATION = "simulation"
    RADAR_PLUS_SIMULATION = "radar_plus_simulation"


class DeviceStatus(str, Enum):
    CONNECTED = "connected"
    RECONNECTING = "reconnecting"
    DISCONNECTED = "disconnected"
    ERROR = "error"


FieldOrigin = Literal["radar", "simulation", "missing"]


class VitalFrame(BaseModel):
    """A 组统一数据流的一帧。"""

    timestamp: int = Field(description="毫秒时间戳（epoch ms）")
    sourceMode: SourceMode = SourceMode.SIMULATION
    respBpm: float | None = Field(default=None, description="呼吸率 次/分")
    heartRateBpm: float | None = Field(default=None, description="心率 次/分")
    hrvRmssd: float | None = Field(default=None, description="HRV RMSSD，单位 ms")
    edaUs: float | None = Field(default=None, description="皮肤电导 μS")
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
    INTERVENTION_RUNNING = "intervention_running"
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
    sourceMode: SourceMode = SourceMode.SIMULATION
    scenario: str = Field(default="steady", description="10 个固定场景之一")
    profileId: str = Field(default="S01", description="模拟用户画像")
    demoMode: bool = Field(default=False, description="演示模式：压缩基线/触发/播放时长")
    interventionSeconds: float | None = Field(default=None, description="声景时长，默认 180s")
    soundscapeId: str | None = Field(default=None, description="D 组声景版本标识")
    soundscapeVersion: str | None = None
    operator: str | None = Field(default=None, description="操作人，用于内部跑测追溯")
    seed: int | None = Field(default=None, description="随机种子，保证场景可复现")


class SessionView(BaseModel):
    id: str
    state: SessionState
    sourceMode: SourceMode
    scenario: str
    scenarioTitle: str
    profileId: str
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
    interventionSeconds: float | None = Field(
        default=None, description="单首时长，默认 300s；一轮共 sessionRounds 首"
    )
    # --- 换曲（一轮多首，每首 5 分钟）---
    playbackRound: int = Field(default=0, description="当前第几首，1 起；0 表示未开始")
    playbackRoundTotal: int = Field(default=3, description="一轮共几首")
    roundSecondsRemaining: float | None = Field(
        default=None, description="距下一首还有多少秒，前端据此提示与预加载"
    )
    currentAudio: dict | None = Field(
        default=None, description="本轮锁定的音频（推荐逐帧重算，播放曲目不跟着漂移）"
    )
    roundLogs: list[dict] = Field(
        default_factory=list, description="每首结束时的节点评估：档位、镇静度、压力分"
    )
    suggestedAt: float | None = None
    suggestionCount: int = 0
    trend: TrendResult | None = None
    algorithmVersion: str
    soundscapeVersion: str | None = None
    events: int = 0
    # --- 放松程度（v3.0.0：不再判情绪，只有一维放松度 + 四档）---
    relaxationLevel: int = Field(
        default=2, ge=0, le=3, description="放松档位：0 紧张 / 1 偏紧 / 2 平和 / 3 放松"
    )
    relaxationLabel: str | None = Field(
        default=None, description="档位中文名：紧张 / 偏紧 / 平和 / 放松"
    )
    relaxationKey: str | None = Field(
        default=None, description="tense / slightly_tense / balanced / relaxed"
    )
    relaxation: float = Field(
        default=0.0,
        description="放松度 = −(0.65·z_HRV + 0.35·z_HR)，正值比基线更放松",
    )
    relaxationSummary: str | None = Field(default=None, description="可解释的一句话依据")
    relaxationRule: str | None = Field(default=None, description="判定原句，含本次实测值")
    emotionConfidence: float = Field(default=0.0, ge=0.0, le=1.0, description="判定置信度")
    emotionDrivers: list[dict] = Field(default_factory=list, description="主导指标及解释")
    # --- 连续状态向量（压力/推荐同源）---
    stressScoreFromVector: float = Field(
        default=0.0, description="与 stressScore 同值，标明它来自同一个 StateVector"
    )
    emotionAgreement: float = Field(default=0.0, ge=0.0, le=1.0, description="指标方向一致度")
    emotionStability: float = Field(default=0.0, ge=0.0, le=1.0, description="窗口内波动稳定性")
    # 目标镇静度随紧张程度连续变化，推荐按"离它多近"排类内顺序
    targetCalmness: float = Field(default=0.5, ge=0.0, le=1.0)
    targetFrequencyHz: float | None = Field(
        default=None, description="本帧期望的音频基频；紧张时更低、放松时更高"
    )
    # 平和与放松只给候选、不主动弹窗，用 suggest 区分
    relaxationSuggest: bool = Field(
        default=False, description="该档位是否需要主动提示播放（紧张/偏紧为真）"
    )
    relaxationSustainedSeconds: float = Field(
        default=0.0, ge=0.0, description="当前档位已持续的秒数（档位一变即清零）"
    )
    relaxationSuggestAfterSeconds: float = Field(
        default=60.0, description="需持续多久才提示播放"
    )
    suggestReason: str | None = Field(
        default=None, description="最近一次提示的原因，形如「检测到持续「紧张」62 秒」"
    )
    # --- 生命体征报警（v3.1.0）---
    # 独立于放松提示：绝对危险阈值、不受冷却与拒绝静音影响。
    alarmActive: bool = Field(default=False, description="当前是否有活动报警")
    alarmSeverity: str | None = Field(
        default=None, description="critical / warning；无报警时为 null"
    )
    alarmTitle: str | None = Field(default=None, description="报警标题，如「心率过高」")
    alarmMessage: str | None = Field(default=None, description="报警事实描述")
    alarmAdvice: str | None = Field(default=None, description="处置建议")
    alarmReasons: list[str] = Field(
        default_factory=list, description="逐条触发依据（指标、实测值、阈值、持续时长）"
    )
    alarmTriggeredAt: float | None = Field(default=None, description="本次报警首次触发的会话时钟")
    alarmAcknowledged: bool = Field(
        default=False, description="用户是否已确认；确认只关闭声音，不解除报警"
    )
    alarmDataStale: bool = Field(
        default=False, description="数据中断，无法确认报警是否解除（报警仍保持）"
    )
    alarmCount: int = Field(default=0, ge=0, description="本次会话累计报警次数")
    alarmRulesVersion: str | None = Field(default=None, description="报警规则版本")
    alarmDisclaimer: str | None = Field(default=None, description="固定免责句，原文展示")
    # --- 受试者自评（v3.3.0：由受试者本人填写，操作者不能代选）---
    selfReportPath: str | None = Field(
        default=None, description="受试者专属自评页的相对路径；操作台据此生成链接"
    )
    selfReportSubmitted: bool = Field(default=False, description="受试者是否已提交自评")
    selfReportValues: dict | None = Field(
        default=None, description="已提交的自评内容，只读；未提交时为 null"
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
    trendNote: str | None = Field(
        default=None, description="复测结论的人话解释，避免把场景设定当成疗效结论"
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
    outcomeRelaxationDelta: float | None = Field(
        default=None, description="播放前→复测的放松度变化；未播放/数据不足时为 null"
    )
    outcomeConfidence: float = Field(
        default=0.0, ge=0.0, le=1.0, description="证据充分度，不是概率"
    )
    needsFollowUp: bool = Field(
        default=False, description="播放过、能下结论、且未观察到改善——值得人工看一眼"
    )


class FrameAccepted(BaseModel):
    """``POST /api/frames`` 的应答：A 组据此判断要不要重发。"""

    accepted: bool
    duplicate: bool = False
    reason: str | None = None
    serverTime: float = Field(description="服务端单调时钟，秒")
    source: dict = Field(default_factory=dict)


class SelfReportRequest(BaseModel):
    """自评内容。保留旧模型名，字段含义不变。"""

    tension: int = Field(ge=0, le=10, description="紧张度 0-10")
    comfort: int = Field(ge=0, le=10, description="舒适度 0-10")
    willingness: int = Field(ge=0, le=10, description="再次使用意愿 0-10")
    discomfort: str | None = Field(default=None, description="不适情况（自由文本）")


# 受试者端与操作端用同一个请求体；三项必填，防止空提交。
SubjectSelfReportRequest = SelfReportRequest


class InterventionAction(str, Enum):
    ACCEPT = "accept"
    DECLINE = "decline"
    PAUSE = "pause"
    RESUME = "resume"
    STOP = "stop"
    FINISH = "finish"


class InterventionRequest(BaseModel):
    action: InterventionAction
    reason: str | None = Field(default=None, description="停止/拒绝原因，写入日志")
    elapsedSeconds: float | None = Field(default=None, description="C 组播放器上报的实际播放进度")


class TickRequest(BaseModel):
    dt: float = Field(default=1.0, gt=0, le=600, description="推进的秒数（回放/联调用）")
