"""颂钵音频的情绪分类（六类：喜悦 / 惊讶 / 悲伤 / 愤怒 / 恐惧 / 厌恶）。

v2.0.0 起改用离散基本情绪体系，与用户侧的情绪判定标签一一对应
（另有一类「平静」只在用户侧存在，不作为音频分类——平静时不播放音声）。

方法

223 个文件里绝大多数只有数字名或哈希名，靠文件名分类不可能。所以：

1. 先量客观声学特征（基频、明亮度、噪声性、起振、余韵、脉动、动态）；
2. 用**绝对阈值**（不是分位数）把特征映射到 0..1。
   这一步很关键：分位数会把语料强行拉成均匀分布，等于谎称"这批素材六情均衡"；
   绝对阈值才能如实反映"这批素材整体偏暗、偏低、偏纯音"。
3. 按写死的权重表算六情得分，取最高。权重全部集中在 WEIGHTS，改分类只改那张表。
4. 文件名里带明确情绪词的（如「铜锣-喜悦」「深度睡眠」），优先采用人工标注，
   并标 `source="name"`。其余标 `source="acoustic"`。

必须说清楚的边界

音声与情绪的对应是文化约定 + 听觉联想，不是物理定律。且实测发现本批素材
声学高度同质（多数质心 100–400Hz、低频占比 >0.9、谱平坦度 ≈0.001），
「喜悦」与「深度睡眠」的声学特征几乎重合。因此声学分类的**区分力有限**，
结果必须带分数与次选供人工复核，不能当成客观真理。
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass

import numpy as np
import soundfile as sf

ROOT = r"D:/大三项目组/颂钵/颂钵音频001"
OUT_JSON = r"D:/大三项目组/颂钵/backend/app/data/audio_emotion_map.json"

TARGET_SR = 8000
# 分析带宽统一到 0–4kHz。这是一处必要修正：mp3 压缩会切掉高频，
# 而 wav 保留，导致同一段音色的"谱平坦度"差 4 倍以上，
# 「噪声性」特征于是变成了"文件格式"的代理，而不是音色本身。
# 钵声主要能量在 4kHz 以内，限带后两种格式才可比。
ANALYSIS_SECONDS = 60.0
SKIP_HEAD_SECONDS = 10.0
FRAME = 1024
HOP = 512

EMOTIONS = ("joy", "surprise", "sadness", "anger", "fear", "disgust")
EMOTION_ZH = {
    "joy": "喜悦",
    "surprise": "惊讶",
    "sadness": "悲伤",
    "anger": "愤怒",
    "fear": "恐惧",
    "disgust": "厌恶",
}

# 文件名里的明确情绪词 → 采用人工标注。只收语义明确、不容易误判的词。
# 「舒缓」「放松」「冥想」这类**功能描述**已从词表移除：它们不是情绪，
# 硬映射到某一类等于用命名替代测量。这些文件改由声学特征判定。
NAME_HINTS: tuple[tuple[str, str], ...] = (
    ("喜悦", "joy"),
    ("欢快", "joy"),
    ("开心", "joy"),
    ("提神", "joy"),
    ("活力", "joy"),
    ("悲", "sadness"),
    ("忧伤", "sadness"),
    ("低落", "sadness"),
    ("低沉", "sadness"),
    ("深睡", "sadness"),
    ("睡眠", "sadness"),
    ("愤怒", "anger"),
    ("怒吼", "anger"),
    ("激昂", "anger"),
    ("恐惧", "fear"),
    ("惊悚", "fear"),
    ("害怕", "fear"),
    ("厌恶", "disgust"),
    ("刺耳", "disgust"),
    ("惊讶", "surprise"),
    ("铜锣", "anger"),
)

# 六类权重。每行和为 1.0。特征全部是 0..1，含义见 _to_unit()。
#
# 三对最容易混淆的类别，靠什么分开：
#   惊讶 vs 愤怒 —— 都用「起振快 + 动态大」。惊讶 = 短促 + 明亮（一声就没了）；
#                   愤怒 = 低频厚重 + 粗糙（持续的重击）。
#   恐惧 vs 厌恶 —— 都用「尖锐」。恐惧 = **音色飘忽**（centroid_cv 高）+ 长余韵（在回荡）；
#                   厌恶 = 干涩无余韵（短促刺耳，不想再听）。
#   喜悦 vs 惊讶 —— 都用「明亮」。喜悦 = 有节律脉动 + 偏高的基频（欢快）；
#                   惊讶 = 极快起振 + 大动态落差（突兀）。
#
# **noise（谱平坦度）不再担任任何一类的主特征**，只留 ≤0.12 的辅助权重。
# 原因是实测出来的：电平 -44dBFS 的文件归一化后底噪被放大，平坦度飙到 0.9+，
# 结果 77 条"低电平录音"被判成「恐惧」——那是在判录音信噪比，不是在判音色。
# 恐惧改用 centroid_cv（逐帧质心的变异系数），它不受整体电平影响。
WEIGHTS: dict[str, dict[str, float]] = {
    # 喜悦：明亮 + 基频偏高 + 有节律脉动 + 起振干脆
    "joy": {"bright": 0.28, "high_pitch": 0.24, "pulse": 0.26, "percus": 0.22},
    # 惊讶：起振极快（突兀）+ 动态落差大 + 短促 + 明亮
    "surprise": {"percus": 0.38, "loud": 0.25, "short_tail": 0.22, "bright": 0.15},
    # 悲伤：低频厚重 + 暗 + 长余韵 + 无脉动
    "sadness": {"lowness": 0.30, "dark": 0.26, "tail": 0.26, "still": 0.18},
    # 愤怒：**暗（大件乐器）+ 低频厚重**是主特征，冲击只作辅助。
    # 这里踩过一次坑：原来 percus 给 0.32，结果"敲击颂钵15cm，解压放松"
    # 这类文件被判成「愤怒」——因为颂钵本来就是敲出来的，起振必然快。
    # 把 percus 当愤怒主特征，等于把"这是打击乐器"当成"这是愤怒"。
    # 真正愤怒的是大铜锣：bright 0.12、high_pitch 0.00、lowness 0.88。
    "anger": {"dark": 0.32, "lowness": 0.26, "loud": 0.24, "percus": 0.18},
    # 恐惧：**音色飘忽**（主特征，见 _features 里 centroid_cv 的说明）
    #       + 尖锐 + 有余韵（回荡）+ 颤动
    "fear": {"unstable": 0.34, "high_pitch": 0.24, "tail": 0.22, "pulse": 0.20},
    # 厌恶：高频刺耳 + 基频高 + 干涩无余韵 + 少量粗糙
    "disgust": {"bright": 0.36, "high_pitch": 0.30, "short_tail": 0.24, "noise": 0.10},
}


# 极端类别的准入门槛。**这是这套分类最重要的一处设计**。
#
# 为什么需要：颂钵素材在"暗—亮"轴上连续分布，而「愤怒」和「悲伤」都用
# "暗 + 低频"描述，特征空间高度重叠。只靠加权求和，"愤怒"会变成所有
# 低频厚重音频的收纳器——实测标着"解压放松"的 11 个文件里有 8 个被判成
# 愤怒/恐惧/厌恶，用户看到"放松"被标"愤怒"就再也不会信这套分类。
#
# 加门槛后，愤怒/厌恶/恐惧/惊讶只在特征**真的极端**时才成立：
#   anger   —— 大件低频乐器的重击（铜锣：bright 0.12 / lowness 0.88）
#   disgust —— 真正的高频干涩刺耳（bright ≥0.58 且基频 ≥0.68）
#   fear    —— 音色确实飘忽（centroid_cv 高）
#   surprise—— 确实突兀（起振极快且不稳）
# 不满足就退回主轴（暗→悲伤 / 亮→喜悦），宁可少一类，也不硬贴。
GATES: dict[str, "callable"] = {
    "anger": lambda u: u["dark"] >= 0.72 and u["lowness"] >= 0.62,
    "disgust": lambda u: u["bright"] >= 0.55 and u["high_pitch"] >= 0.72,
    "fear": lambda u: u["unstable"] >= 0.55,
    "surprise": lambda u: u["percus"] >= 0.80 and u["unstable"] >= 0.40,
}


def pick_emotion(
    scores: dict[str, float], unit: dict[str, float]
) -> tuple[str, float, list[tuple[str, float]]]:
    """按分数从高到低取第一个通过门槛的类别。

    全都不通过时退回最高分——但会如实记录，不做二次修饰。
    """
    ranked = sorted(scores.items(), key=lambda kv: -kv[1])
    for emo, sc in ranked:
        gate = GATES.get(emo)
        if gate is None or gate(unit):
            return emo, sc, ranked
    return ranked[0][0], ranked[0][1], ranked


# 绝对阈值：(下限, 上限)，用于把物理量映射到 0..1。依据实测分布与听感常识。刻度。
def _scale(value: float, low: float, high: float, log: bool = False) -> float:
    value = max(value, 1e-9)
    if log:
        value, low, high = np.log10(value), np.log10(max(low, 1e-9)), np.log10(max(high, 1e-9))
    if high <= low:
        return 0.0
    return float(np.clip((value - low) / (high - low), 0.0, 1.0))


def load_window(path: str) -> tuple[np.ndarray, int]:
    info = sf.info(path)
    dur, sr = float(info.duration), int(info.samplerate)
    start = min(SKIP_HEAD_SECONDS, max(0.0, dur * 0.1))
    length = min(ANALYSIS_SECONDS, max(5.0, dur - start))
    data, sr = sf.read(
        path, start=int(start * sr), frames=int(length * sr), dtype="float32", always_2d=True
    )
    mono = data.mean(axis=1)
    if sr > TARGET_SR:
        factor = int(sr // TARGET_SR)
        if factor > 1:
            n = (len(mono) // factor) * factor
            mono = mono[:n].reshape(-1, factor).mean(axis=1)
            sr = sr // factor
    return mono, sr


def _features(x: np.ndarray, sr: int) -> dict[str, float]:
    """返回原始物理量（未归一化）。

    f0        —— 长时平均谱的峰值频率（Hz），近似钵体基频，反映钵的大小
    centroid  —— 频谱质心（Hz），明亮度
    centroid_cv —— 逐帧质心的变异系数，音色稳定度（越高越飘忽/不安）
    lowness   —— 40–300Hz 能量占比
    flatness  —— 谱平坦度，0=纯音、1=噪声（注意：对录音电平敏感，不做主特征）
    rise      —— 起振上升时间中位数（秒），越小冲击感越强
    onset_rate—— 每秒起振次数，反映是否有节奏地敲击
    tail      —— 峰值后衰减 20dB 的时间（秒）
    pulse     —— 包络 0.1–2Hz 调制强度
    loud      —— 峰值 RMS / 平均 RMS
    """
    if x.size < FRAME * 4:
        raise ValueError("样本过短")
    x = x / (float(np.max(np.abs(x))) or 1.0)

    n_frames = 1 + (len(x) - FRAME) // HOP
    idx = np.arange(FRAME)[None, :] + HOP * np.arange(n_frames)[:, None]
    frames = x[idx]
    spec = np.abs(np.fft.rfft(frames * np.hanning(FRAME), axis=1)) + 1e-12
    freqs = np.fft.rfftfreq(FRAME, 1.0 / sr)

    power = spec**2
    rms = np.sqrt(np.mean(frames**2, axis=1))

    # 帧门控：只用能量最高的 40% 帧计算音色特征。
    # 低电平录音（实测有 -44dBFS 的）归一化后底噪与信号同量级，
    # 若用全帧平均，谱平坦度和质心变异都会被底噪主导——
    # 第一版就是这样把 77 条"低电平录音"判成了「恐惧」，
    # 换用 centroid_cv 之后仍然被污染（底噪让质心随机跳动）。
    # 门控后特征只反映真正发声的片段，电平高低不再影响结论。
    gate = rms >= np.percentile(rms, 60)
    if int(gate.sum()) < 8:  # 帧太少则退回全帧，避免除零
        gate = np.ones_like(gate, dtype=bool)
    spec_g = spec[gate]
    power_g = spec_g**2
    total_g = power_g.sum(axis=1) + 1e-12

    centroids = (power_g * freqs[None, :]).sum(axis=1) / total_g
    centroid = float(np.mean(centroids))
    # 音色稳定度：逐帧质心的变异系数。持续音（钵体长鸣）应该很小，
    # 音色飘忽不定（颤音、摩擦、不规则敲击）才大。
    centroid_cv = float(np.std(centroids) / (centroid + 1e-9))

    avg = spec_g.mean(axis=0)
    band = (freqs >= 40) & (freqs <= 2000)
    f0 = float(freqs[band][np.argmax(avg[band])]) if band.any() else 0.0

    flatness = float(
        np.mean(np.exp(np.mean(np.log(spec_g), axis=1)) / (np.mean(spec_g, axis=1) + 1e-12))
    )
    low_mask = (freqs >= 40) & (freqs < 300)
    lowness = float(np.mean(power_g[:, low_mask].sum(axis=1) / total_g))

    peak_rms, mean_rms = float(rms.max()) or 1e-9, float(rms.mean()) or 1e-9
    loud = peak_rms / mean_rms

    # 起振检测：谱通量过自适应阈值 + 局部极大 + 最小间隔 0.15s
    flux = np.maximum(0.0, np.diff(spec, axis=0)).sum(axis=1)
    thr = float(np.median(flux) + 1.5 * np.std(flux))
    min_gap = max(1, int(0.15 * sr / HOP))
    onsets: list[int] = []
    for i in range(1, len(flux) - 1):
        if flux[i] > thr and flux[i] >= flux[i - 1] and flux[i] > flux[i + 1]:
            if not onsets or i - onsets[-1] >= min_gap:
                onsets.append(i)

    rises: list[float] = []
    for i in onsets[:40]:
        seg = rms[i : i + int(0.8 * sr / HOP) + 1]
        if seg.size < 2:
            continue
        rises.append(float(np.argmax(seg)) * HOP / sr)
    rise = float(np.median(rises)) if rises else 0.8
    duration = len(x) / sr
    onset_rate = len(onsets) / duration if duration > 0 else 0.0

    peak_idx = int(np.argmax(rms))
    below = np.where(rms[peak_idx:] < peak_rms * 0.1)[0]
    tail = float(below[0] * HOP / sr) if below.size else float(len(rms[peak_idx:]) * HOP / sr)

    env_sr, step = 50.0, max(1, int(sr / HOP / 50.0))
    env = rms[::step]
    env = env - env.mean()
    if env.size >= 8:
        mag = np.abs(np.fft.rfft(env))
        efreqs = np.fft.rfftfreq(env.size, 1.0 / env_sr)
        m = (efreqs >= 0.1) & (efreqs <= 2.0)
        pulse = float(mag[m].max() / (mag[1:].mean() + 1e-12)) if m.any() else 0.0
    else:
        pulse = 0.0

    return {
        "f0": f0,
        "centroid": centroid,
        "centroid_cv": centroid_cv,
        "lowness": lowness,
        "flatness": flatness,
        "rise": rise,
        "onset_rate": onset_rate,
        "tail": tail,
        "pulse": pulse,
        "loud": loud,
    }


def _to_unit(raw: dict[str, float]) -> dict[str, float]:
    """物理量 → 0..1（绝对阈值，不是分位数）。"""
    bright = _scale(raw["centroid"], 120.0, 2000.0, log=True)
    high_pitch = _scale(raw["f0"], 80.0, 700.0, log=True)
    lowness = _scale(raw["lowness"], 0.15, 0.95)
    noise = _scale(raw["flatness"], 0.002, 0.45, log=True)
    percus = float(np.clip((0.60 - raw["rise"]) / 0.55, 0.0, 1.0))
    tail = _scale(raw["tail"], 0.5, 40.0, log=True)
    pulse = _scale(raw["pulse"], 5.0, 80.0, log=True)
    loud = _scale(raw["loud"], 1.5, 12.0)
    unstable = _scale(raw["centroid_cv"], 0.08, 0.65)
    return {
        "bright": bright,
        "high_pitch": high_pitch,
        "dark": 1.0 - bright,
        "lowness": lowness,
        "noise": noise,
        "pure": 1.0 - noise,
        "percus": percus,
        "soft_attack": 1.0 - percus,
        "tail": tail,
        "short_tail": 1.0 - tail,
        "pulse": pulse,
        "still": 1.0 - pulse,
        "loud": loud,
        "unstable": unstable,
    }


def _name_hint(filename: str) -> str | None:
    for word, emotion in NAME_HINTS:
        if word in filename:
            return emotion
    return None


@dataclass
class Result:
    file: str
    seconds: float
    emotion: str
    emotion_zh: str
    source: str
    score: float
    margin: float
    runner_up: str
    raw: dict[str, float]
    unit: dict[str, float]
    scores: dict[str, float]


def main() -> None:
    files = sorted(
        os.path.join(ROOT, f) for f in os.listdir(ROOT) if f.lower().endswith((".mp3", ".wav"))
    )
    print(f"共 {len(files)} 个文件，提取特征…")

    results: list[Result] = []
    failed: list[str] = []
    for path in files:
        name = os.path.basename(path)
        try:
            x, sr = load_window(path)
            raw = _features(x, sr)
            secs = round(len(x) / sr, 2)
        except Exception as exc:
            failed.append(f"{name}: {type(exc).__name__}: {exc}")
            continue

        unit = _to_unit(raw)
        scores = {e: sum(w * unit[k] for k, w in WEIGHTS[e].items()) for e in EMOTIONS}
        acoustic, _, ranked = pick_emotion(scores, unit)

        hint = _name_hint(name)
        final = hint or acoustic
        # margin 一律算"选中类相对**其他类**最高分"的领先幅度。
        # 不能再拿 ranked[0]-ranked[1]，因为门槛可能让选中类不是最高分那个。
        others = [(e, s) for e, s in ranked if e != final]
        lead = float(scores[final] - (others[0][1] if others else 0.0))
        results.append(
            Result(
                file=name,
                seconds=secs,
                emotion=final,
                emotion_zh=EMOTION_ZH[final],
                source="name" if hint else "acoustic",
                score=round(float(scores[final]), 4),
                margin=round(lead, 4) if not hint else 1.0,
                runner_up=EMOTION_ZH[others[0][0]] if others else EMOTION_ZH[final],
                raw={k: round(float(v), 4) for k, v in raw.items()},
                unit={k: round(float(v), 4) for k, v in unit.items()},
                scores={e: round(float(s), 4) for e, s in scores.items()},
            )
        )

    dist: dict[str, int] = {}
    for r in results:
        dist[r.emotion_zh] = dist.get(r.emotion_zh, 0) + 1

    print(f"完成 {len(results)}，跳过 {len(failed)}")
    for item in failed:
        print(f"  [跳过] {item}", file=sys.stderr)

    print("\n=== 六类分布 ===")
    for key in EMOTIONS:
        print(f"  {EMOTION_ZH[key]}: {dist.get(EMOTION_ZH[key], 0)}")
    n_name = sum(1 for r in results if r.source == "name")
    print(f"\n  其中按文件名人工标注: {n_name}，按声学特征: {len(results) - n_name}")

    spread = {}
    for r in results:
        if r.source == "acoustic":
            spread.setdefault(r.emotion_zh, []).append(r.score)
    print("\n=== 各类平均得分 / 平均领先优势（声学判定部分）===")
    for k, vals in spread.items():
        margins = [r.margin for r in results if r.source == "acoustic" and r.emotion_zh == k]
        print(f"  {k}: n={len(vals):2d} 均分={np.mean(vals):.3f} 均领先={np.mean(margins):.3f}")

    payload = {
        "note": (
            "六类情绪分类（喜悦/惊讶/悲伤/愤怒/恐惧/厌恶）。"
            "source=name 表示采用文件名里的人工标注，source=acoustic 表示按声学特征判定"
        ),
        "method": "绝对阈值映射 + 权重表，见 scripts/audio_emotion.py 的 WEIGHTS 与 _to_unit",
        "emotions": {e: EMOTION_ZH[e] for e in EMOTIONS},
        "count": len(results),
        "distribution": dist,
        "nameHinted": n_name,
        "items": [asdict(r) for r in results],
    }
    os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=1)
    print(f"\n已写入 {OUT_JSON}")


if __name__ == "__main__":
    main()
