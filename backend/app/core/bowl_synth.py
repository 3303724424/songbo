"""模拟颂钵音：真实录音还没到位时，现场合成一段可播放、可循环的钵音。

为什么是"合成"而不是"一段占位静音"：
    播放链路（三音轨混音、音量衰减、进场预留）必须能在没有素材的情况下被验收，
    静音文件会让"有没有声音、音高对不对、能不能循环"全部测不出来。

音色依据（Singing bowl 的声学特征，非音乐合成惯例）：
    颂钵不是谐波乐器。敲击后除基频外，还有一组**非整数倍**分音（约 2.7、5.2、8.6 倍），
    且各分音衰减速率不同——高次分音先消失，留下低频长尾。所以这里用
    "基频 + 三个非谐分音 + 不同衰减时间常数"，而不是叠加整数谐波。
    基频之间用双振荡器微失谐（约 ±1.2‰）产生缓慢拍频（0.3 Hz 量级），
    这是钵音"嗡"感与"活"感的来源。

五音基频（与 wuyin.TONES 的宫商角徵羽一一对应，取低八度以便贴合钵体共鸣）：
    宫 gong 130.81 / 商 shang 146.83 / 角 jue 164.81 / 徵 zhi 196.00 / 羽 yu 220.00 Hz

输出：22050 Hz、16 bit、单声道 PCM WAV（stdlib `wave` 写入，不引入 scipy/soundfile）。
"""

from __future__ import annotations

import math
import wave
from pathlib import Path

import numpy as np

SAMPLE_RATE = 22050
DEFAULT_SECONDS = 60.0
MAX_SECONDS = 300.0
MIN_SECONDS = 5.0

# 五音元数据：基频 + 曲名（曲名与 wuyin.TONES 保持一致，改一处需同步）
TONE_META: dict[str, dict] = {
    "gong": {"ij": "宫", "track": "归心", "element": "earth", "pitch": 130.81},
    "shang": {"ij": "商", "track": "澄怀", "element": "metal", "pitch": 146.83},
    "jue": {"ij": "角", "track": "舒展", "element": "wood", "pitch": 164.81},
    "zhi": {"ij": "徵", "track": "和光", "element": "fire", "pitch": 196.00},
    "yu": {"ij": "羽", "track": "静夜", "element": "water", "pitch": 220.00},
}
TONES = tuple(TONE_META)

# (频率比, 振幅, 衰减时间常数 s)
PARTIALS: tuple[tuple[float, float, float], ...] = (
    (1.00, 1.00, 9.0),
    (2.72, 0.36, 5.0),
    (5.19, 0.15, 2.8),
    (8.55, 0.05, 1.6),
)
DETUNE = 0.0012          # 双振荡器相对失谐
STRIKE_ATTACK = 0.02     # 起振 20 ms，避免爆音
FADE_IN = 0.02
FADE_OUT = 0.15
PEAK = 0.9


def render(tone: str, seconds: float = DEFAULT_SECONDS, seed: int = 0) -> np.ndarray:
    """合成一段钵音，返回 float32 单声道波形（峰值已归一）。"""
    if tone not in TONE_META:
        raise ValueError(f"tone 必须是 {TONES} 之一，收到 {tone!r}")
    seconds = float(min(MAX_SECONDS, max(MIN_SECONDS, seconds)))
    fs = SAMPLE_RATE
    n = int(round(seconds * fs))
    t = np.arange(n, dtype=np.float64) / fs
    base = TONE_META[tone]["pitch"]

    out = np.zeros(n, dtype=np.float64)
    # 一次循环里敲两下（0 s 与 1/2 处），循环播放时约每 30 秒一记，接近声疗节奏
    strike_times = (0.0, seconds / 2.0)
    for k, t0 in enumerate(strike_times):
        local = t - t0
        gate = local >= 0
        if not gate.any():
            continue
        loc = np.where(gate, local, 0.0)
        # 起振包络：前 20 ms 线性上升
        attack = np.clip(loc / STRIKE_ATTACK, 0.0, 1.0)
        head = np.zeros(n, dtype=np.float64)
        for ratio, amp, tau in PARTIALS:
            f = base * ratio
            if f >= fs / 2 - 100:      # 超过奈奎斯特的直接丢掉
                continue
            # 同分音两路微失谐 → 拍频；同相相加，振幅包络缓慢起伏
            s = 0.5 * (
                np.sin(2 * math.pi * f * (1 + DETUNE) * loc + 0.7 * k)
                + np.sin(2 * math.pi * f * (1 - DETUNE) * loc + 1.9 * k)
            )
            head += amp * s * np.exp(-loc / tau)
        # 高次分音衰减快，用一个一阶低通随时间"变暗"的近似：短时噪声点击
        if seed:
            rng = np.random.default_rng(seed + k)
            click = rng.normal(0.0, 1.0, n) * np.exp(-loc / 0.05) * 0.03
        else:
            click = np.zeros(n)
        out += attack * head + attack * click

    # 归一 + 首尾淡入淡出（保证 loop 时不炸音）
    peak = float(np.max(np.abs(out))) or 1.0
    out = out / peak * PEAK
    fi = max(1, int(FADE_IN * fs))
    fo = max(1, int(FADE_OUT * fs))
    out[:fi] *= np.linspace(0.0, 1.0, fi)
    out[-fo:] *= np.linspace(1.0, 0.0, fo)
    return out.astype(np.float32)


def to_pcm16(waveform: np.ndarray) -> bytes:
    """float32 [-1,1] → 16 bit PCM 小端字节。"""
    clipped = np.clip(waveform, -1.0, 1.0)
    return (clipped * 32767.0).astype("<i2").tobytes()


def write_wav(path: Path, tone: str, seconds: float = DEFAULT_SECONDS, seed: int = 0) -> Path:
    """合成并落盘，返回文件路径（已存在且非空则直接复用）。"""
    path = Path(path)
    if path.is_file() and path.stat().st_size > 1024:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    data = to_pcm16(render(tone, seconds, seed))
    tmp = path.with_suffix(".tmp")
    with wave.open(str(tmp), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(data)
    tmp.replace(path)
    return path


def duration_of(path: Path) -> float:
    """读 WAV 头拿时长（秒）；读不出返回 0。"""
    try:
        with wave.open(str(path), "rb") as wf:
            rate = wf.getframerate() or SAMPLE_RATE
            return round(wf.getnframes() / float(rate), 2)
    except (OSError, wave.Error, EOFError):
        return 0.0