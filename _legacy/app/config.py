"""全部阈值与时间参数。

原则：判断逻辑里不允许出现魔法数字，任何调节都通过 Settings 完成，
方便第 5 周调误触发/漏触发时只改配置。
"""

from __future__ import annotations

from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Settings:
    # --- 基线 ---
    baseline_seconds: float = 180.0  # 文档：会话开始先采集 3-5 分钟
    baseline_min_valid_ratio: float = 0.6  # 有效帧占比低于此值 → 基线不可用
    baseline_min_samples: int = 30

    # --- 质量门禁 ---
    min_signal_quality: float = 60.0
    max_motion_level: float = 0.6
    frame_timeout_seconds: float = 3.0

    # --- 趋势判定 ---
    z_adverse: float = 1.5  # 单指标不利方向 z 分数阈值
    min_adverse_metrics: int = 2  # 至少多项指标同时不利
    stress_score_threshold: float = 1.5  # 加权综合分阈值
    smoothing_seconds: float = 15.0  # 趋势平滑窗口
    tension_seconds_to_suggest: float = 120.0  # 文档：持续 2-3 分钟不利变化
    tension_decay_ratio: float = 0.5  # 不满条件时计数器衰减（不是立即归零）

    # --- 干预 ---
    # 单首颂钵 5 分钟，一轮三首（15 分钟）。换曲不打断播放：
    # 背景音整轮不变，颂钵在曲间交叉淡化，听感上只是"音色变了"。
    intervention_seconds: float = 300.0
    session_rounds: int = 3
    # 每首结束时用最近这段窗口的数据做一次节点评估（不暂停、不空窗）。
    round_retest_seconds: float = 60.0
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

    # ===== 生命体征报警（v3.1.0）=====
    # 报警看的是**绝对危险值**，不是相对基线的放松程度。两个人基线不同，
    # 但心率 150 对谁都不是静息值。阈值是安全筛查线，不是诊断标准。
    #
    # 为什么不用放松度的分档来报警：分档是"比平时紧张多少"，
    # 一个基线心率 50 的人升到 90 已经很紧张，但离危险还远；
    # 反过来，基线 100 的人静息就是 100，分档正常却不该被忽略。
    alarm_hr_warning_high: float = 120.0  # 次/分，心动过速警戒线
    alarm_hr_critical_high: float = 150.0  # 次/分，需立即处置
    alarm_hr_warning_low: float = 50.0  # 次/分，心动过缓警戒线
    alarm_hr_critical_low: float = 40.0  # 次/分，需立即处置
    alarm_hrv_warning_low: float = 15.0  # ms，RMSSD 过低
    alarm_hrv_critical_low: float = 8.0  # ms，极低
    # HRV 异常偏高多半是漏拍/体动伪影或心律不齐，不当成"更放松"。
    alarm_hrv_warning_high: float = 200.0  # ms
    # 确认窗口：临界值要连续满足这么久才报警，避免单帧尖峰误报。
    # 危急项给得短（安全优先），警戒项给得长（降噪优先）。
    alarm_confirm_critical_seconds: float = 3.0
    alarm_confirm_warning_seconds: float = 10.0
    alarm_confirm_hrv_seconds: float = 12.0
    # 清除回差：回到安全侧并稳定这么久才解除，避免在阈值上反复触发。
    alarm_clear_seconds: float = 8.0
    alarm_hr_clear_margin: float = 10.0  # 次/分
    alarm_hrv_clear_margin: float = 3.0  # ms
    alarm_hrv_high_clear_margin: float = 20.0  # ms
    # 数据中断超过这么久，活动报警标记为"无法确认是否解除"，但不自动清除。
    alarm_stale_seconds: float = 10.0

    # ===== 指标范围（v3.0.0）=====
    # 只保留心率与 HRV。这两个都是心血管自主神经指标，方向一致
    # （心率升、HRV 降 = 更紧张），可以直接合成一维放松度。
    # 呼吸率与皮肤电导停用：即使数据流里仍有这两列，也不参与任何计算，
    # 否则"只留两个指标"就只是句口号——它们仍会通过 comfort 的
    # "其余指标均值"那一路影响判定。
    active_metrics: tuple[str, ...] = ("heartRateBpm", "hrvRmssd")

    # --- 基线统计鲁棒性 ---
    min_scale_relative: float = 0.03  # MAD 过小时的相对下限，避免 z 爆炸
    # 绝对下限：**按生理自然变异给，不按测量分辨力给**。
    # v0.3.0 之前这四个值给的是"传感器分辨力"量级（呼吸 0.5、EDA 0.15），
    # 结果模拟场景里呼吸率只升 3 次/分就算出 z=6.6、EDA 升 1.28μS 算出 z=8.5，
    # 全部撞上 z_clip=5.0 —— 四个指标三个顶格，强度恒为 1.0、标签恒为同一个，
    # 面板上看起来就是"所有数据都异常、怎么都不变"。
    # 静息状态下一个人的真实短时波动大致是：呼吸 ±1~2 次/分、心率 ±3~5 次/分、
    # RMSSD ±5ms 上下、EDA 有 0.3~0.5μS 的慢漂移。下限取这个量级，
    # z 才真正表示"偏离自身基线几个有意义的单位"。
    metric_scale_floor: tuple[tuple[str, float], ...] = (
        ("respBpm", 1.5),  # 次/分
        ("heartRateBpm", 3.0),  # 次/分
        ("hrvRmssd", 5.0),  # ms
        ("edaUs", 0.5),  # μS
    )
    z_clip: float = 5.0  # z 分数上限，防止单点异常主导判定
    metric_weights: tuple[tuple[str, float], ...] = (
        ("respBpm", 0.25),
        ("heartRateBpm", 0.25),
        ("hrvRmssd", 0.30),
        ("edaUs", 0.20),
    )

    # ===== 情绪轴合成口径（v0.2.0）=====
    # 每个轴 = 主力指标 × primary_weight + 与轴同向的其余指标均值 × (1-primary_weight)。
    # 为什么不用状态机那种 Σ(w·z)/Σw：带符号平均会让"心率升 + HRV 降"互相抵消成 0，
    # 生理上两者都代表压力。情绪层只用"与轴同方向"的分量，反向偏移不参与抵消。
    # 缺某项时自动降级：主力指标缺失就用其余均值兜底。
    emotion_arousal_primary: str = "heartRateBpm"
    emotion_arousal_primary_weight: float = 0.6
    emotion_comfort_primary: str = "hrvRmssd"
    emotion_comfort_primary_weight: float = 0.65

    emotion_tense_arousal_min: float = 1.0  # 唤醒度 ≥ 此值算"高激活"
    emotion_calm_arousal_max: float = 0.5  # 唤醒度 < 此值算"未激活"
    emotion_low_mood_comfort_max: float = -0.4  # 舒适度低于此值算"恢复不足"
    emotion_calm_comfort_min: float = -0.2  # 未激活且舒适度不低于此值，才判平静
    # comfort 高于此值即视为"恢复良好"：高唤醒时判喜悦，低唤醒时判平静。
    # （平稳场景里 comfort 常在 0.5 附近，卡太严会让界面每秒翻一次。）
    emotion_comfort_good: float = 0.6

    # ===== 愤怒 vs 恐惧（v2.0.0）=====
    # 这两个情绪的 V、A 几乎相同（高唤醒 + 强负效价），四指标下
    # **唯一的区分依据是支配感**：
    #   稳定度高 = 高支配 = 愤怒（有明确指向、指标方向一致）
    #   稳定度低 = 低支配 = 恐惧（失控、指标互相打架）
    # 这是 VAD 模型里最经典的一组区分，也是当前唯一站得住的依据。
    emotion_anger_fear_stability_split: float = 0.6
    # 判愤怒/恐惧还要求"确实难受"。只看稳定度的话，rest→tension 的阶跃
    # 会让滑窗里混进突变、稳定度短暂掉到 0.3，出现几秒假恐惧。
    emotion_negative_comfort_max: float = -1.5

    # ===== 厌恶（v2.0.0）=====
    # 厌恶的自主神经模式是「心率下降 + 皮肤电导升高」，这两个指标的方向
    # 组合是它独有的（Levenson 1992）。只看"高唤醒 + 低舒适"会把厌恶
    # 和愤怒混在一起，所以必须单独判一条。
    # 注意 z 已按"不利方向为正"翻过：心率降 = z 为负。
    emotion_disgust_hr_z: float = -0.5
    emotion_disgust_eda_z: float = 0.5
    emotion_disgust_comfort_max: float = 0.3

    emotion_hysteresis_margin: float = 0.15  # 阈值附近 ±此宽度内保持上一标签，防抖
    emotion_driver_min_z: float = 0.8  # 解释里只列影响大于此值的指标

    # ===== 放松档位（v3.0.0）=====
    # 只保留心率与 HRV 两个指标后，两者方向一致（心率升、HRV 降 = 更紧张），
    # 可以直接合成一维放松度。四条分界线把连续量切成四档：
    #   ≤ −0.8        紧张     明显偏离基线
    #   (−0.8, −0.3]  偏紧     轻度偏离
    #   (−0.3, 0.6]   平和     基线附近
    #   > 0.6         放松     恢复良好
    # 平和档特意覆盖 0 两侧各 0.3：静息时 relaxation 本来就在 0 上下来回抖，
    # 若把分界压在 0 或 −0.1，每一帧的抖动都会在「偏紧」和「平和」之间翻，
    # 而「偏紧」是要弹窗的——那就变成了无意义的打扰。
    relaxation_tense_max: float = -0.8
    relaxation_slight_max: float = -0.3
    relaxation_calm_min: float = 0.6
    # 目标镇静度随放松度连续变化：target = base − slope × relaxation
    # （relaxation 越负越紧张，target 越大，也就是要越深的音频）
    relaxation_target_base: float = 0.48
    relaxation_target_slope: float = 0.18
    relaxation_target_min: float = 0.10
    relaxation_target_max: float = 0.92
    # 强度 = arousal / (判定阈值 × 此倍率)，再截断到 0..1。
    # 取 2.5 是为了让"刚过阈值(0.4)"到"明显紧张(1.0)"之间留出可分辨的梯度；
    # 直接用 arousal/阈值 会让超过阈值的所有情况都顶到 1.0，强度信息丢失。
    emotion_intensity_ceiling_ratio: float = 2.5

    # --- 情绪->推荐 ---
    emotion_low_confidence: float = 0.55  # 低于此置信度时优先稳妥选项
    emotion_smoothing_seconds: float = 15.0  # 情绪轴复用状态机的平滑窗口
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
    # 推荐打分里 VAD 目标匹配所占权重。
    # v2.0.0 从 0.42 降到 0.18：推荐策略改成「对应情绪播放」（判定悲伤就只从
    # 悲伤类里选），此时同类音频的 VAD 相近，VAD 只该做类内微调；
    # 而且"听悲伤类音频"与"把 V 拉正"在几何上是反向的，权重高了会自相矛盾。
    emotion_recommend_vad_weight: float = 0.18
    # 三项加权（v3.2.0）：档位适配 + 镇静度贴合 + 基频贴合。
    # 适配度仍是主项——它决定"是哪一类"；后两项负责同一档内的类内排序。
    # 三项权重之和为 1（代码会再归一化一次，防止手改配置漏加）。
    #
    # 适配度保持 0.72 是刻意的：相邻档的适配度差至少 0.45，
    # 0.45 × 0.72 = 0.324，大于类内两项满分之和 0.28。
    # 这样"紧张给 D3、放松给 D0"的互补顺序不会被类内微调翻掉。
    emotion_recommend_affinity_weight: float = 0.72
    # 镇静度贴合：音频的镇静度越接近目标越靠前。
    # 从原来的 0.28 让出 0.15 给基频，两项合计仍是 0.28。
    emotion_recommend_calmness_weight: float = 0.13
    # 基频贴合：颂钵的基频与听感深度强相关（本库实测 Spearman −0.664：
    # 越深沉的音频基频越低）。紧张时目标基频低，放松时目标基频高，
    # 同一档内再按"离目标基频多近"细分。
    emotion_recommend_frequency_weight: float = 0.15
    # 目标基频的映射端点：目标镇静度 1.0 → low，0.0 → high，按对数插值。
    # 90/600 Hz 取自本库 5%–90% 分位（54–578 Hz）的两端略作外扩。
    emotion_frequency_low_hz: float = 90.0
    emotion_frequency_high_hz: float = 600.0
    # 允许的倍频程偏差：偏离目标 2 个八度即贴合度归零。
    # 取 2 是因为本库基频跨度约 5.5 个八度，容差太窄会让大多数音频同分。
    emotion_frequency_tolerance_octaves: float = 2.0
    # 边界状态（relaxation 接近 0）不轻信精确目标基频：
    # 此时档位本身可能来回抖，把基频权重打到 6 折，让适配度更主导。
    # |relaxation| ≥ 2 时恢复满权重。
    emotion_frequency_adaptive_floor: float = 0.6
    # 同档内避免三条候选基频几乎一样：与已选音频相差小于 0.25 个八度时降权。
    emotion_f0_diversity_octaves: float = 0.25
    emotion_f0_diversity_penalty: float = 0.03
    emotion_recommend_representativeness_weight: float = 0.12
    # 适配度低于此值的音频情绪直接不进候选池。
    # v2.0.0 的矩阵是对角线 1.0、其余 0，所以这条线等价于"只从对应情绪里选"。
    emotion_recommend_affinity_floor: float = 0.10
    # 多样性惩罚：同一情绪的音频每被选走一条，后续同情绪候选降权。
    emotion_diversity_penalty: float = 0.06
    # 同一情绪的音频在单次推荐里最多出现几条。
    # v2.0.0 从 1 改为 3：策略是「对应情绪播放」，Top-3 本来就该是同一类，
    # 限制成 1 反而会让候选跑到别的情绪去，和需求相反。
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
    # 结果判定要求"压力分下降"与"放松度回升"两路证据一致。
    # 单看压力分会被单指标噪声带偏；放松度同时要求至少回升 0.2，
    # 这个量级约等于从"紧张"跨到"偏紧"的一半。
    outcome_relaxation_delta_min: float = 0.2
    # 置信度按复测样本数归一化：10 条有效样本算"充分"。
    outcome_confidence_sample_target: int = 10

    # --- 接口 ---
    frame_max_bytes: int = 8192  # 单帧上限，防止误传大包拖垮服务
    # 背景音（故事/自然声）叠在颂钵上的音量。颂钵默认 0.4，
    # 背景压到 0.18：能听出层次，又不会盖住钵声的起振和余韵。
    background_volume: float = 0.18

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
            "suggestCooldownSeconds": self.suggest_cooldown_seconds,
            "declineCooldownSeconds": self.decline_cooldown_seconds,
            "maxDeclinesBeforeSilence": self.max_declines_before_silence,
            "emotionTenseArousalMin": self.emotion_tense_arousal_min,
            "emotionCalmArousalMax": self.emotion_calm_arousal_max,
            "emotionLowMoodComfortMax": self.emotion_low_mood_comfort_max,
            "emotionLowConfidence": self.emotion_low_confidence,
            "emotionRecommendTopN": self.emotion_recommend_top_n,
            "emotionRecommendVadWeight": self.emotion_recommend_vad_weight,
        }


DEFAULT = Settings()

# 演示模式：把 3 分钟基线 / 2 分钟持续判定 / 3 分钟播放压缩到十几秒，
# 保证周五演示「三条脚本」在几分钟内跑完。判定逻辑完全一致，只压时间轴。
DEMO = replace(
    DEFAULT,
    baseline_seconds=30.0,
    baseline_min_samples=15,
    tension_seconds_to_suggest=20.0,
    # 演示里非平静情绪持续 15 秒就提示，否则一场演示要等一分钟才看到弹窗。
    # 这个值只影响演示节奏，不改变判定逻辑本身。
    emotion_suggest_seconds=15.0,
    # 演示跑一轮 3 首：每首 20 秒，共 1 分钟，能看到两次换曲。
    intervention_seconds=20.0,
    round_retest_seconds=8.0,
    suggest_cooldown_seconds=60.0,
    decline_cooldown_seconds=150.0,
    post_session_retest_seconds=10.0,
)


def resolve(demo: bool) -> Settings:
    return DEMO if demo else DEFAULT
