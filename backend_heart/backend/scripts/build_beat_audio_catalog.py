"""按拍频分区重建音频目录（v2：拍频分类）。

输入：`backend_heart/音频001_拍频分区/<拍频段>/*.wav`
输出：`app/data/audio_catalog.json`

与旧版（songbo-music-heart 的 high/down）相比：
- 目录按拍频段划分，每条音频多一个 `beatBand` 字段，用于「心率分段 → 拍频段」精确匹配；
- emotion 仍保留 high / down / calm，兼容现有推荐权重与音量表；
- 时长、基频、频谱质心由 WAV 实测，避免界面上出现 0Hz 占位值。

用法（需要 numpy，用 Anaconda base 环境即可）：
    python scripts/build_beat_audio_catalog.py
"""

from __future__ import annotations

import json
import re
import wave
from pathlib import Path

import numpy as np

BACKEND_DIR = Path(__file__).resolve().parents[1]
AUDIO_ROOT = BACKEND_DIR.parent / "音频001_拍频分区"
OUTPUT = BACKEND_DIR / "app" / "data" / "audio_catalog.json"
RULES = BACKEND_DIR / "app" / "data" / "emotion_rules.json"

# 拍频段 → 当前项目的心率目标区间。emotion 仅保留给旧推荐接口兼容；
# 真正的一一对应由运行时 targetBeatBand 过滤完成。
BANDS = {
    "0.5-4Hz拍频": dict(key="delta", zh="0.5-4Hz拍频", emotion="high", prior=0.95),
    "4-8Hz拍频": dict(key="theta", zh="4-8Hz拍频", emotion="high", prior=0.75),
    "8-13Hz拍频": dict(key="alpha", zh="8-13Hz拍频", emotion="calm", prior=0.45),
    "13-30Hz拍频": dict(key="beta", zh="13-30Hz拍频", emotion="down", prior=0.20),
    "无拍频": dict(key="none", zh="无拍频", emotion="calm", prior=0.50),
}
ID_PREFIX = {"delta": "DELTA", "theta": "THETA", "alpha": "ALPHA", "beta": "BETA", "none": "NONE"}
EMOTION_VAD = {
    "high": [0.55, 0.20, 0.62],
    "down": [0.50, 0.58, 0.58],
    "calm": [0.52, 0.32, 0.55],
}
VOLUME = {"high": 0.30, "down": 0.36, "calm": 0.32}
FADE_IN = {"high": 4.0, "down": 2.5, "calm": 3.0}
FADE_OUT = 0.8
CAUTION = "装心脏起搏器者、孕妇、对声音敏感者请勿使用"


def wav_seconds(path: Path) -> tuple[float, int]:
    with wave.open(str(path)) as fh:
        rate = fh.getframerate()
        return fh.getnframes() / float(rate), rate


def acoustic_features(path: Path, rate: int) -> tuple[float, float]:
    """返回 (基频估计 Hz, 频谱质心 Hz)。只看最前面 1 秒，长音频不整段读。"""
    with wave.open(str(path)) as fh:
        if fh.getsampwidth() != 2:
            return 0.0, 0.0
        frames = fh.readframes(min(fh.getnframes(), rate))
    if not frames:
        return 0.0, 0.0
    x = np.frombuffer(frames, dtype="<i2").astype(np.float32) / 32768.0
    if x.size < rate // 2:
        return 0.0, 0.0
    x = x - x.mean()
    spectrum = np.abs(np.fft.rfft(x * np.hanning(x.size)))
    freqs = np.fft.rfftfreq(x.size, d=1.0 / rate)
    total = spectrum.sum()
    centroid = float((freqs * spectrum).sum() / total) if total > 0 else 0.0

    # 自相关估基频：用 FFT 计算，避免 O(N²) 在 300 多个文件上跑几分钟。
    n = x.size
    spec = np.fft.rfft(x, 2 * n)
    corr = np.fft.irfft(np.abs(spec) ** 2)[:n]
    lo = max(1, int(rate / 2000))
    hi = min(corr.size - 1, int(rate / 80))
    if hi <= lo:
        return 0.0, centroid
    lag = lo + int(np.argmax(corr[lo:hi]))
    f0 = rate / lag if lag else 0.0
    return float(f0), centroid


def safe_title(stem: str, forbidden: list[str]) -> str:
    title = stem
    for word in forbidden:
        title = title.replace(word, "")
    title = re.sub(r"[【】\[\]（）()]", "", title)
    return title.strip(" -_·，,") or stem


def main() -> None:
    if not AUDIO_ROOT.is_dir():
        raise SystemExit(f"拍频目录不存在：{AUDIO_ROOT}")

    forbidden: list[str] = []
    try:
        rules = json.loads(RULES.read_text(encoding="utf-8"))
        forbidden = list(rules.get("compliance", {}).get("forbiddenWords", []))
    except Exception:
        pass

    items: list[dict] = []
    counters: dict[str, int] = {key: 0 for key in ID_PREFIX}
    for folder, meta in BANDS.items():
        folder_path = AUDIO_ROOT / folder
        if not folder_path.is_dir():
            raise SystemExit(f"缺少拍频目录：{folder_path}")
        for path in sorted(folder_path.glob("*.wav")):
            duration, rate = wav_seconds(path)
            f0, centroid = acoustic_features(path, rate)
            # 文件夹间和同一文件夹内都可能有 001 这类重复前缀；ID 必须全局唯一。
            counters[meta["key"]] += 1
            item_id = f"BF-{ID_PREFIX[meta['key']]}-{counters[meta['key']]:03d}"
            # 质心越低越"低沉"。与拍频段先验各占一半，避免短文件估计不稳。
            centroid_norm = max(0.0, min(1.0, (centroid - 150.0) / 3500.0))
            lowness = 0.5 * (1.0 - centroid_norm) + 0.5 * meta["prior"]
            v, a, d = EMOTION_VAD[meta["emotion"]]
            if meta["emotion"] == "high":
                a -= 0.08 * lowness
                d += 0.04 * lowness
            elif meta["emotion"] == "down":
                a += 0.06 * (1.0 - lowness)
                v += 0.03 * (1.0 - lowness)
            items.append(
                {
                    "id": item_id,
                    "title": safe_title(path.stem, forbidden),
                    "version": "beat-v1",
                    "filename": path.name,
                    "file": path.name,
                    "folder": folder,
                    "emotion": meta["emotion"],
                    "emotionZh": meta["zh"],
                    "beatBand": meta["key"],
                    "durationSeconds": round(duration, 1),
                    "baseFrequencyHz": round(f0, 1),
                    "spectralCentroidHz": round(centroid, 1),
                    "lowness": round(max(0.0, min(1.0, lowness)), 4),
                    "timbreTag": "低频厚实" if lowness >= 0.7 else ("高频明亮" if lowness <= 0.35 else "中频平稳"),
                    "vadProfile": [round(max(-1.0, min(1.0, v)), 3), round(max(0.0, min(1.0, a)), 3), round(d, 3)],
                    "representativeness": 1.0,
                    "classificationScore": 1.0,
                    "classificationMargin": 0.0,
                    "labelSource": "folder",
                    "recommendedVolume": VOLUME[meta["emotion"]],
                    "fadeInSeconds": FADE_IN[meta["emotion"]],
                    "fadeOutSeconds": FADE_OUT,
                    "caution": CAUTION,
                    "placeholder": False,
                }
            )

    items.sort(key=lambda row: (row["beatBand"], row["id"]))
    distribution: dict[str, int] = {}
    for row in items:
        distribution[row["emotion"]] = distribution.get(row["emotion"], 0) + 1

    payload = {
        "catalogVersion": "heart-audio-catalog-2.0.0-beat",
        "note": "按音频001_拍频分区重建：拍频段 → 心率分段，emotion 仅表示调节方向。",
        "audioRoot": AUDIO_ROOT.name,
        "emotionVad": EMOTION_VAD,
        "count": len(items),
        "distribution": distribution,
        "items": items,
    }
    OUTPUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"wrote {OUTPUT} · {len(items)} items · {distribution}")


if __name__ == "__main__":
    main()
