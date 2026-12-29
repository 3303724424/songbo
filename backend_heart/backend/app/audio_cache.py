"""音频预处理缓存：裁掉开头静音 + 响度归一化。

素材库里不少文件有两个问题：
1. 开头有 10 秒以上的近乎静音（例如"静水流深"前 12 秒 RMS 只有 600），
   用户点播放后听不到声音，会以为播放失败；
2. 整体录制偏轻（峰值只有满量程的 15%~20%），手机外放几乎听不见。

这里对偏轻或开头明显静音的 16-bit PCM WAV 做一次处理：
裁掉开头静音后，把峰值提升到约 -1 dBFS。结果按源文件 mtime/size 缓存，
避免每次请求都重新计算。
"""

from __future__ import annotations

import os
import wave
from pathlib import Path

CACHE_DIR = Path(__file__).resolve().parent.parent / "data" / "audio_cache"
CACHE_VERSION = "v3"
MAX_BYTES = 60 * 1024 * 1024
TARGET_PEAK = int(0.9 * 32767)
MIN_GAIN = 1.05
MAX_GAIN = 8.0
AUDIBLE_RMS = 1500
SCAN_SECONDS = 30
LEAD_IN_SECONDS = 0.3

try:  # Python 3.12 仍内置 audioop，C 实现比逐样本循环快很多
    import warnings

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        import audioop
except ImportError:  # pragma: no cover - Python 3.13+ 的兜底
    audioop = None


def _rms(frames: bytes) -> int:
    if audioop is not None:
        return audioop.rms(frames, 2)
    import struct

    samples = struct.unpack("<%dh" % (len(frames) // 2), frames)
    return int((sum(v * v for v in samples) / len(samples)) ** 0.5) if samples else 0


def _peak(frames: bytes) -> int:
    if audioop is not None:
        return audioop.max(frames, 2)
    import struct

    samples = struct.unpack("<%dh" % (len(frames) // 2), frames)
    return max(max(samples), -min(samples)) if samples else 0


def _scale(frames: bytes, gain: float) -> bytes:
    if audioop is not None:
        return audioop.mul(frames, 2, gain)
    import struct

    values = []
    for (value,) in struct.iter_unpack("<h", frames):
        scaled = int(value * gain)
        values.append(32767 if scaled > 32767 else -32768 if scaled < -32768 else scaled)
    return struct.pack("<%dh" % len(values), *values)


def _trim_offset(frames: bytes, params) -> int:
    """返回开头静音应裁掉的帧数；没有明显静音时返回 0。"""
    frame_bytes = params.nchannels * params.sampwidth
    window_frames = max(1, int(params.framerate * 0.5))
    limit = min(len(frames) // frame_bytes, int(params.framerate * SCAN_SECONDS))
    for start in range(0, limit, window_frames):
        chunk = frames[start * frame_bytes:(start + window_frames) * frame_bytes]
        if _rms(chunk) >= AUDIBLE_RMS:
            lead = int(params.framerate * LEAD_IN_SECONDS)
            return max(0, start - lead)
    return 0


def normalized_path(source: Path, audio_id: str) -> Path | None:
    """返回处理后的缓存文件；不需要或无法处理时返回 None。"""
    try:
        stat = source.stat()
    except OSError:
        return None
    if stat.st_size > MAX_BYTES:
        return None

    cache = CACHE_DIR / f"{CACHE_VERSION}-{audio_id}-{stat.st_mtime_ns}-{stat.st_size}.wav"
    if cache.is_file():
        return cache

    try:
        with wave.open(str(source), "rb") as src:
            params = src.getparams()
            frames = src.readframes(src.getnframes())
    except (wave.Error, OSError):
        return None
    if params.sampwidth != 2 or not frames:
        return None

    offset = _trim_offset(frames, params)
    frame_bytes = params.nchannels * params.sampwidth
    trimmed = frames[offset * frame_bytes:] if offset else frames
    if not trimmed:
        return None

    peak = _peak(trimmed)
    if peak <= 0:
        return None
    gain = min(MAX_GAIN, TARGET_PEAK / peak)
    if offset == 0 and gain < MIN_GAIN:
        return None

    scaled = _scale(trimmed, gain) if gain > 1.0 else trimmed
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    tmp = cache.with_suffix(f".{os.getpid()}.tmp")
    try:
        with wave.open(str(tmp), "wb") as out:
            out.setnchannels(params.nchannels)
            out.setsampwidth(params.sampwidth)
            out.setframerate(params.framerate)
            out.writeframes(scaled)
        os.replace(tmp, cache)
    except (wave.Error, OSError):
        try:
            tmp.unlink()
        except OSError:
            pass
        return None
    return cache
