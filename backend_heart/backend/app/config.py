"""全部阈值与时间参数。

原则：判断逻辑里不允许出现魔法数字，任何调节都通过 Settings 完成，
方便第 5 周调误触发/漏触发时只改配置。
"""

from __future__ import annotations

from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Settings:
    required_metrics: tuple[str, ...] = ("heartRateBpm",)
    # --- 基线 ---
    # 初始基线在“人声引导”期间同步采集，不再单独等待 3-5 分钟。
    # 180 秒只用于正式播放后的周期复测。
    baseline_seconds: float = 20.0
    baseline_min_valid_ratio: float = 0.6  # 有效帧占比低于此值 → 基线不可用
    baseline_min_samples: int = 10

    # --- 质量门禁 ---
    min_signal_quality: float = 60.0
    max_motion_level: float = 0.6
    frame_timeout_seconds: float = 3.0

    # --- 趋势判定 ---
    z_adverse: float = 1.5  # 单指标不利方向 z 分数阈值
    min_adverse_metrics: int = 1  # 仅使用心率，单项越线即可
    stress_score_threshold: float = 1.5  # 加权综合分阈值
    smoothing_seconds: float = 15.0  # 趋势平滑窗口
    tension_seconds_to_suggest: float = 120.0  # 文档：持续 2-3 分钟不利变化
    tension_decay_ratio: float = 0.5  # 不满条件时计数器衰减（不是立即归零）

    # --- 干预 ---
    intervention_seconds: float = 180.0  # 3 分钟短时安定
    suggest_cooldown_seconds: float = 300.0  # 触发/结束后多久内不再打扰
    # 用户明确拒绝后的冷却单独配置：拒绝比"没响应"更需要尊重，
    # 冷却期要比普通冷却长得多，否则会出现"刚说不要，一分钟后又问"。
    decline_cooldown_seconds: float = 900.0
    # 本次会话被拒绝达到此次数后彻底不再提示（不打扰优先于覆盖率）。
    # 取 1：用户已经明确说过"不用"，再问第二次就是打扰。
    # 若产品上希望"持续紧张时过很久再问一次"，把它调成 2 并配合
    # decline_cooldown_seconds 使用。
    max_declines_before_silence: int = 1
    post_session_retest_seconds: float = 30.0  # 播放结束后的复测窗口
    # 持续偏高/偏低场景：每播放此时长，自动暂停一次进行周期复测。
    continuous_playback_retest_interval_seconds: float = 180.0

    # --- 就医提示 ---
    # 持续偏高/持续偏低场景：从用户确认播放那一刻开始计时，到点弹出就医提示。
    # 只对 scenarios 里配置了 medical_alert 的场景生效，其他场景不会弹。
    medical_alert_seconds: float = 300.0

    # --- 基线统计鲁棒性 ---
    min_scale_relative: float = 0.03  # MAD 过小时的相对下限，避免 z 爆炸
    # 两份真实数据的中性/放松场景短时差值多数落在约 ±8 BPM 内。
    metric_scale_floor: tuple[tuple[str, float], ...] = (
        ("heartRateBpm", 8.0),  # 次/分
    )
    z_clip: float = 5.0  # z 分数上限，防止单点异常主导判定
    metric_weights: tuple[tuple[str, float], ...] = (
        ("heartRateBpm", 1.0),
    )

    # --- 仅心率三分类（单位：次/分）---
    # 两份真实数据合并后，第 5/95 百分位为 59.25/98.53 BPM；取整为 60/100。
    # 这是一套项目业务阈值，不作为临床诊断阈值。
    heart_rate_low_bpm: float = 60.0
    heart_rate_high_bpm: float = 95.0
    # 新拍频分段的高唤醒起点；保留 100 BPM 的三分类阈值用于安全提示。
    beat_band_high_bpm: float = 95.0
    # 切换标签时预留回差，避免 59/60 或 99/100 附近每秒来回跳。
    heart_rate_hysteresis_bpm: float = 3.0
    # 只在缺少原始 BPM 的离线分析入口中使用：相对个人基线偏离 1σ 即分高低。
    heart_rate_z_threshold: float = 1.0
    # 推荐强度的归一化跨度。高心率从 100→130、低心率从 60→45 时，
    # 推荐由温和逐步过渡到更强的镇静/唤醒音色；超过跨度后按 1.0 封顶。
    # 取值覆盖两份真实数据的主要异常区间（高端约 100~134，低端约 47~60）。
    heart_rate_high_severity_span_bpm: float = 30.0
    heart_rate_low_severity_span_bpm: float = 15.0

    # 状态向量仅由心率 z 分数生成。
    emotion_arousal_primary: str = "heartRateBpm"
    emotion_arousal_primary_weight: float = 1.0
    emotion_comfort_primary: str = "heartRateBpm"
    emotion_comfort_primary_weight: float = 1.0

    emotion_tense_arousal_min: float = 1.0  # 唤醒度 ≥ 此值算"高激活"
    emotion_driver_min_z: float = 0.8  # 解释里只列影响大于此值的指标
    # 强度 = arousal / (判定阈值 × 此倍率)，再截断到 0..1。
    # 取 2.5 是为了让"刚过阈值(0.4)"到"明显紧张(1.0)"之间留出可分辨的梯度；
    # 直接用 arousal/阈值 会让超过阈值的所有情况都顶到 1.0，强度信息丢失。
    emotion_intensity_ceiling_ratio: float = 2.5

    # --- 情绪->推荐 ---
    emotion_low_confidence: float = 0.55  # 低于此置信度时优先稳妥选项
    emotion_recommend_top_n: int = 3
    emotion_snapshot_every: float = 5.0  # 情绪快照落日志的间隔（秒）
    # 非平静情绪要**持续**这么久才提示播放（v2.0.0）。
    # 触发从"压力分越线"改为"情绪成立"，因为这个产品的动作是
    # 「先告知是哪种情绪，再从对应分类播放」——情绪本身就必须是触发条件。
    # 取 60 秒是为了滤掉一过性波动：人被吓一下、笑一下都会瞬间改变指标，
    # 但不该立刻弹窗。平静永远不触发（见规则的 playSound 字段）。
    emotion_suggest_seconds: float = 60.0

    # ===== VAD 连续量（v0.3.0）=====
    # VAD 不再抄规则表里的常量，而是由当前 StateVector 连续换算：
    #   V（效价）  = tanh(comfort / emotion_vad_valence_scale)          → -1..1
    #   A（唤醒）  = floor + (1-floor) * tanh(arousal / scale)          → 0..1
    #   D（掌控感）= -1 + 2*(w_stab*stability + w_agree*agreement + w_quality*quality)
    # 三个维度的输入互相独立：V 来自舒适度、A 来自唤醒度、
    # D 来自"波动大小/方向一致性/信号质量"，不依赖 V 或 A 的取值。
    emotion_vad_valence_scale: float = 2.0
    emotion_vad_arousal_scale: float = 2.0
    emotion_vad_arousal_floor: float = 0.30  # 静息（arousal=0）时 A 的取值
    emotion_dominance_stability_weight: float = 0.45
    emotion_dominance_agreement_weight: float = 0.30
    emotion_dominance_quality_weight: float = 0.25
    # 窗口内 z 的波动（各指标标准差均值）达到此值即认为"完全不稳定"，D 压到底。
    emotion_stability_volatility_scale: float = 2.0
    # 推荐打分里 VAD 目标匹配所占权重。high/down 已决定调节方向，VAD 只做类内微调。
    emotion_recommend_vad_weight: float = 0.16
    # 四项加权：VAD 匹配 + 状态×音频情绪适配 + 代表性 + 心率偏离强度。
    # 运行时会自动归一化，不要求人工保证权重之和恰好为 1。
    # 适配度是主项——它决定"是哪一类"，也就决定了播放哪一类音声。
    emotion_recommend_affinity_weight: float = 0.50
    emotion_recommend_representativeness_weight: float = 0.12
    # 心率偏离程度与音频调节强度的匹配权重：偏得越多，越偏向低频镇静
    # （躁动）或明亮唤醒（低缓）的音色，而不是所有异常心率都播同一首。
    emotion_recommend_severity_weight: float = 0.22
    # 同一状态连续刷新时保留上一首的轻微加分，防止相邻两帧频繁换 Top-1。
    emotion_recommend_stickiness_bonus: float = 0.06
    # 适配度低于此值的音频情绪直接不进候选池。
    # high/down 矩阵是一对一映射，所以这条线等价于只从对应调节目录中选。
    emotion_recommend_affinity_floor: float = 0.10
    # 多样性惩罚：同一情绪的音频每被选走一条，后续同情绪候选降权。
    emotion_diversity_penalty: float = 0.06
    # 同一情绪的音频在单次推荐里最多出现几条。
    # Top-3 应来自同一调节目录，但必须是三段不同的真实音频。
    emotion_max_same_per_list: int = 3
    # 各维度在匹配时的相对重要性（V 最重要，D 最难测所以最轻）。
    emotion_vad_match_weights: tuple[tuple[str, float], ...] = (
        ("valence", 0.50),
        ("arousal", 0.32),
        ("dominance", 0.18),
    )

    # --- 会话结果评估（"这次播放有没有观察到改善"）---
    # 播放后情绪仍处于负面标签的帧占比达到此值，记为"一直情绪紧张"（未缓解）。
    # 取 0.8 而不是 1.0：允许复测头几帧还在回落过程中。
    outcome_persistent_negative_ratio: float = 0.8

    # --- 接口 ---
    frame_max_bytes: int = 8192  # 单帧上限，防止误传大包拖垮服务

    def to_dict(self) -> dict:
        return {
            "baselineSeconds": self.baseline_seconds,
            "minSignalQuality": self.min_signal_quality,
            "maxMotionLevel": self.max_motion_level,
            "zAdverse": self.z_adverse,
            "minAdverseMetrics": self.min_adverse_metrics,
            "stressScoreThreshold": self.stress_score_threshold,
            "tensionSecondsToSuggest": self.tension_seconds_to_suggest,
            "interventionSeconds": self.intervention_seconds,
            "continuousPlaybackRetestIntervalSeconds": self.continuous_playback_retest_interval_seconds,
            "suggestCooldownSeconds": self.suggest_cooldown_seconds,
            "declineCooldownSeconds": self.decline_cooldown_seconds,
            "maxDeclinesBeforeSilence": self.max_declines_before_silence,
            "heartRateLowBpm": self.heart_rate_low_bpm,
            "heartRateHighBpm": self.heart_rate_high_bpm,
            "heartRateHysteresisBpm": self.heart_rate_hysteresis_bpm,
            "heartRateHighSeveritySpanBpm": self.heart_rate_high_severity_span_bpm,
            "heartRateLowSeveritySpanBpm": self.heart_rate_low_severity_span_bpm,
            "medicalAlertSeconds": self.medical_alert_seconds,
            "emotionTenseArousalMin": self.emotion_tense_arousal_min,
            "emotionLowConfidence": self.emotion_low_confidence,
            "emotionRecommendTopN": self.emotion_recommend_top_n,
            "emotionRecommendVadWeight": self.emotion_recommend_vad_weight,
            "emotionRecommendSeverityWeight": self.emotion_recommend_severity_weight,
            "emotionRecommendStickinessBonus": self.emotion_recommend_stickiness_bonus,
        }


DEFAULT = Settings()

# 演示模式：把 3 分钟基线 / 2 分钟持续判定 / 3 分钟播放压缩到十几秒，
# 保证周五演示「三条脚本」在几分钟内跑完。判定逻辑完全一致，只压时间轴。
DEMO = replace(
    DEFAULT,
    # 小程序现场演示使用更短节奏，避免用户在“建立基线”页长时间等待。
    baseline_seconds=12.0,
    baseline_min_samples=8,
    tension_seconds_to_suggest=5.0,
    # 演示里非平静情绪持续 15 秒就提示，否则一场演示要等一分钟才看到弹窗。
    # 这个值只影响演示节奏，不改变判定逻辑本身。
    emotion_suggest_seconds=5.0,
    intervention_seconds=30.0,
    suggest_cooldown_seconds=60.0,
    decline_cooldown_seconds=150.0,
    post_session_retest_seconds=10.0,
    # 演示时同样把 5 分钟压缩到 1 分钟，否则一场演示等不到就医提示。
    medical_alert_seconds=60.0,
)


def resolve(demo: bool) -> Settings:
    return DEMO if demo else DEFAULT
