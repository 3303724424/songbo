"""五音颂钵后端配置。"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Settings:
    # --- 基础 ---
    app_name: str = "五音颂钵体验系统"
    version: str = "1.0.0"

    # --- 体验流程（秒）---
    baseline_seconds: float = 180.0          # 第 3 步：问卷后个人基线
    playback_seconds: float = 2400.0         # 第 4 步：40 分钟三音轨播放

    # --- 演示压缩 ---
    demo_baseline_seconds: float = 30.0
    demo_playback_seconds: float = 120.0

    # --- 六气 / 时段权重 ---
    six_qi_weight: float = 0.8
    time_slot_weight: float = 0.3

    # --- 信号门禁 ---
    min_signal_quality: float = 60.0
    max_motion_level: float = 0.6
    frame_timeout_seconds: float = 3.0

    # --- 音频 ---
    upload_dir: str = "data/uploads"
    audio_dir: str = "data/audio"
    max_upload_mb: int = 200
    allowed_audio_ext: tuple[str, ...] = (".mp3", ".wav", ".m4a", ".ogg", ".flac")

    # --- 音频规格（对齐《规则工作台》audio_spec）---
    library_sample_rate: int = 48000     # 生产母带采样率
    library_bitrate_kbps: int = 320      # 交付码率
    voice_ducking_db: float = -5.5       # 人声叠轨时配乐闪避

    # --- 后台默认三音轨 ---
    bg_volume: float = 0.16
    bowl_volume: float = 0.45
    voice_volume: float = 0.8

    # --- 换曲 / 转场 ---
    bowl_pool_size: int = 4            # 服务端保留的备选曲数量（含当前主推）
    transition_seconds: float = 3.0    # 反馈不满意后的转场时长

    # --- 报告 ---
    total_score_weights: dict[str, float] = field(
        default_factory=lambda: {"subjective": 0.40, "cardio": 0.35, "resp": 0.25}
    )


BASE = Settings()

# 演示模式：基线 30 秒、播放 120 秒（一键看完所有阶段）
DEMO = Settings(
    baseline_seconds=30.0,
    playback_seconds=120.0,
    transition_seconds=1.0,
)

# 40 分钟 6 阶段（对齐报告模板区 3）
STAGES: list[dict] = [
    {"key": "arrive", "name": "进场", "start": 0, "end": 300, "note": "入场静坐，呼吸自然"},
    {"key": "baseline", "name": "基线", "start": 300, "end": 600, "note": "静息状态记录"},
    {"key": "initial_relax", "name": "初松", "start": 600, "end": 1200, "note": "颂钵主音进入"},
    {"key": "deep_immersion", "name": "深浸", "start": 1200, "end": 1800, "note": "深层次沉浸"},
    {"key": "silence", "name": "静默", "start": 1800, "end": 2100, "note": "静默留白"},
    {"key": "closing", "name": "收束", "start": 2100, "end": 2400, "note": "回神收束"},
]


def settings_for(demo: bool) -> Settings:
    return DEMO if demo else BASE
