"""生理指标计算与报告统计（纯函数）。

输入帧字段（均可缺）：
    t      相对播放开始的秒
    hr     心率 bpm
    rmssd  RMSSD ms（缺失时由 rr 计算）
    br     呼吸频率 次/分
    spo2   血氧 %
    motion 体动 0..1
    rr     RR 间期序列（ms），用于 SDNN / LF/HF
"""

from __future__ import annotations

import math
from statistics import mean, pstdev

import numpy as np

from . import response_matrix as RM

STAGE_NAMES = ["进场", "基线", "初松", "深浸", "静默", "收束"]
STAGE_RANGES = [(0, 300), (300, 600), (600, 1200), (1200, 1800), (1800, 2100), (2100, 2400)]


def _clean(vals) -> list[float]:
    return [float(v) for v in vals if v is not None and not (isinstance(v, float) and math.isnan(v))]


def mean_of(vals: list[float], default: float = 0.0) -> float:
    v = _clean(vals)
    return mean(v) if v else default


def rmssd_of_rr(rr: list[float]) -> float:
    """RMSSD = sqrt( mean( (RR[i+1]-RR[i])^2 ) )"""
    r = _clean(rr)
    if len(r) < 2:
        return 0.0
    diffs = [r[i + 1] - r[i] for i in range(len(r) - 1)]
    return math.sqrt(sum(d * d for d in diffs) / len(diffs))


def sdnn_of_rr(rr: list[float]) -> float:
    r = _clean(rr)
    return float(pstdev(r)) if len(r) >= 2 else 0.0


def lf_hf_of_rr(rr: list[float], fs: float = 4.0) -> float | None:
    """RR 序列频域 LF/HF。

    把 RR（ms）按时间轴等间隔重采样到 fs，去均值后做 FFT；
    LF 0.04–0.15 Hz，HF 0.15–0.40 Hz，积分功率比。
    样本不足或 HF 能量为 0 时返回 None（不硬算）。
    """
    r = _clean(rr)
    if len(r) < 32:
        return None
    t = np.cumsum(r) / 1000.0  # 秒
    t = t - t[0]
    if t[-1] <= 0:
        return None
    grid = np.arange(0, t[-1], 1.0 / fs)
    if grid.size < 16:
        return None
    y = np.interp(grid, t, r)
    y = y - y.mean()
    spec = np.abs(np.fft.rfft(y)) ** 2
    freqs = np.fft.rfftfreq(y.size, 1.0 / fs)
    lf = spec[(freqs >= 0.04) & (freqs < 0.15)].sum()
    hf = spec[(freqs >= 0.15) & (freqs < 0.40)].sum()
    if hf <= 1e-9:
        return None
    return float(lf / hf)


def stillness_pct(motion: float) -> float:
    """体动 → 静卧度 0–100%（体动 0 完全安稳，1 最躁动）。"""
    m = max(0.0, min(1.0, float(motion)))
    return round((1.0 - m) * 100.0, 1)


def zscore(v: float, base: list[float]) -> float:
    b = _clean(base)
    if len(b) < 2:
        return 0.0
    mu = mean(b)
    sd = float(pstdev(b))
    if sd <= 1e-9:
        return 0.0
    return max(-3.0, min(3.0, (v - mu) / sd))


def _stage_index(t: float) -> int | None:
    for i, (a, b) in enumerate(STAGE_RANGES):
        if a <= t < b:
            return i
    return None


def curve_points(frames: list[dict], base_hr: float, base_rmssd: float) -> tuple[list[int], int, str]:
    """40 分钟 6 阶段放松曲线（0–100）+ 峰值分钟 + 一句话解读。

    每阶段取心率与 RMSSD 相对个人基线的偏离，合成 0–100：
        relax = 50 + 30·z(RMSSD 升高) − 20·z(HR 升高)
    心率降、RMSSD 升 → 分数升高。
    """
    buckets: list[dict[str, list[float]]] = [{"hr": [], "rmssd": []} for _ in STAGE_NAMES]
    for f in frames:
        idx = _stage_index(float(f.get("t", 0)))
        if idx is None:
            continue
        if f.get("hr") is not None:
            buckets[idx]["hr"].append(float(f["hr"]))
        if f.get("rmssd") is not None:
            buckets[idx]["rmssd"].append(float(f["rmssd"]))
    pts: list[int] = []
    for b in buckets:
        hr = mean_of(b["hr"], base_hr)
        rm = mean_of(b["rmssd"], base_rmssd)
        d_hr = _rel_delta(hr, base_hr)
        d_rm = _rel_delta(rm, base_rmssd)
        score = 50.0 + 30.0 * d_rm - 20.0 * d_hr
        pts.append(int(round(max(0, min(100, score)))))
    peak_i = int(np.argmax(pts)) if pts else 0
    mid = (STAGE_RANGES[peak_i][0] + STAGE_RANGES[peak_i][1]) // 2 // 60
    caption = _curve_caption(pts)
    return pts, mid, caption


def _rel_delta(v: float, base: float) -> float:
    if base <= 1e-6:
        return 0.0
    return max(-3.0, min(3.0, (v - base) / base * 3.0))


def _curve_caption(pts: list[int]) -> str:
    if not pts:
        return "本次记录数据不足，曲线仅供参考。"
    rise = max(pts) - min(pts)
    if rise >= 25:
        return f"整体呈上行放松趋势，{STAGE_NAMES[int(np.argmax(pts))]}阶段来到峰值。"
    if rise >= 8:
        return "过程平稳略有抬升，身体在体验中逐步安定下来。"
    return "全程波动不大，状态保持平稳，可继续体验累积放松。"


def compute_report_stats(
    baseline_frames: list[dict],
    play_frames: list[dict],
    mood_before: dict | None = None,
    mood_after: dict | None = None,
    *,
    strict_measured: bool = False,
) -> dict:
    """把两段帧 + 前后自评汇总成报告所需数值。

    baseline_frames：180 秒基线期帧（体验前）。
    play_frames：40 分钟播放期帧（体验中），用于静默阶段体验后指标与曲线。
    """
    base_hr = mean_of([f.get("hr") for f in baseline_frames], 74.0)
    base_rmssd = mean_of([f.get("rmssd") for f in baseline_frames], 30.0)
    base_br = mean_of([f.get("br") for f in baseline_frames], 16.0)
    base_spo2 = mean_of([f.get("spo2") for f in baseline_frames], 98.0)

    silence = [f for f in play_frames if 1800 <= float(f.get("t", 0)) < 2100]
    tail = silence or [f for f in play_frames if float(f.get("t", 0)) >= 2100]
    after_frames = tail or play_frames[-30:]
    after_hr = mean_of([f.get("hr") for f in after_frames], base_hr)
    after_rmssd = mean_of([f.get("rmssd") for f in after_frames], base_rmssd)
    after_br = mean_of([f.get("br") for f in after_frames], base_br)
    after_spo2 = mean_of([f.get("spo2") for f in after_frames], base_spo2)

    # 静卧度：体验前用基线体动，体验后取静默段均值
    still_before = stillness_pct(mean_of([f.get("motion", 0.0) for f in baseline_frames], 0.6))
    still_after = stillness_pct(mean_of([f.get("motion", 0.0) for f in after_frames], 0.6))

    rr_all: list[float] = []
    for f in play_frames:
        if f.get("rr"):
            rr_all.extend(f["rr"])
    sdnn = sdnn_of_rr(rr_all) if rr_all else 0.0
    lfhf = lf_hf_of_rr(rr_all) if rr_all else None

    total_score, score_delta = total_scores(
        base_hr, after_hr, base_rmssd, after_rmssd,
        base_br, after_br, still_before, still_after,
        mood_before, mood_after,
        base_spo2, after_spo2,
    )

    pts, peak_min, caption = curve_points(play_frames, base_hr, base_rmssd)

    result = {
        "hrBefore": round(base_hr, 1),
        "hrAfter": round(after_hr, 1),
        "hrDelta": round(base_hr - after_hr, 1),
        "rmssdBefore": round(base_rmssd, 1),
        "rmssdAfter": round(after_rmssd, 1),
        "rmssdDelta": round(after_rmssd - base_rmssd, 1),
        "rmssdDeltaPct": round((after_rmssd - base_rmssd) / base_rmssd * 100, 1) if base_rmssd > 0 else 0.0,
        "sdnn": round(sdnn, 1),
        "lfHf": round(lfhf, 2) if lfhf is not None else None,
        "brBefore": round(base_br, 1),
        "brAfter": round(after_br, 1),
        "brDelta": round(base_br - after_br, 1),
        "brBand": br_band(after_br),
        "spo2Before": round(base_spo2, 1),
        "spo2After": round(after_spo2, 1),
        "spo2Delta": round(after_spo2 - base_spo2, 1),
        "spo2Status": spo2_status(after_spo2),
        "stillBefore": round(still_before, 1),
        "stillPct": round(still_after, 1),
        "totalScore": round(total_score, 1),
        "scoreDelta": round(score_delta, 1),
        "curvePoints": pts,
        "peakMin": peak_min,
        "curveCaption": caption,
        "vitalWeights": RM.scoring_weights(),
    }
    if strict_measured:
        # Preserve missing values instead of the legacy demo defaults.
        pairs = (("hr", "hrBefore", "hrAfter", "hrDelta", -1),
                 ("rmssd", "rmssdBefore", "rmssdAfter", "rmssdDelta", 1),
                 ("br", "brBefore", "brAfter", "brDelta", -1),
                 ("spo2", "spo2Before", "spo2After", "spo2Delta", 1))
        for field, before_key, after_key, delta_key, sign in pairs:
            before = _clean([f.get(field) for f in baseline_frames])
            after = _clean([f.get(field) for f in after_frames])
            result[before_key] = round(mean(before), 1) if before else None
            result[after_key] = round(mean(after), 1) if after else None
            result[delta_key] = round(sign * (mean(after) - mean(before)), 1) if before and after else None
        result["rmssdDeltaPct"] = (round(result["rmssdDelta"] / result["rmssdBefore"] * 100, 1)
                                   if result["rmssdDelta"] is not None and result["rmssdBefore"] else None)
        result["brBand"] = br_band(result["brAfter"]) if result["brAfter"] is not None else None
        result["spo2Status"] = spo2_status(result["spo2After"]) if result["spo2After"] is not None else None
        for frames, key in ((baseline_frames, "stillBefore"), (after_frames, "stillPct")):
            values = _clean([f.get("stillnessPct") if f.get("stillnessPct") is not None
                             else stillness_pct(f["motion"]) if f.get("motion") is not None
                             else None for f in frames])
            result[key] = round(mean(values), 1) if values else None
        result["sdnn"] = round(sdnn, 1) if len(rr_all) >= 2 else None
        if any(result[k] is None for k in ("hrBefore", "hrAfter", "rmssdBefore", "rmssdAfter",
                                            "brBefore", "brAfter", "stillBefore", "stillPct")):
            result["totalScore"] = result["scoreDelta"] = None
        if (result["hrBefore"] is None or result["rmssdBefore"] is None or
                any(not any(_stage_index(float(f.get("t", 0))) == i and
                            f.get("hr") is not None and f.get("rmssd") is not None for f in play_frames)
                    for i in range(6))):
            result.update(curvePoints=[], peakMin=None, curveCaption="真实采集数据不足，未生成完整放松曲线。")
        result["measuredOnly"] = True
    return result


def br_band(br: float) -> dict:
    """呼吸率落点：舒适带 9–15，正常静息 12–20。"""
    if 9.0 <= br <= 15.0:
        return {"key": "comfort", "zh": "舒适带 9–15"}
    if 12.0 <= br <= 20.0:
        return {"key": "normal", "zh": "正常范围 12–20"}
    return {"key": "attention", "zh": "偏离常见范围"}


def spo2_status(spo2: float) -> dict:
    """血氧状态：只作平稳确认与安全门控，不作为疗效指标。"""
    if spo2 >= 95.0:
        return {"key": "normal", "zh": "平稳（≥95%）"}
    if spo2 >= 90.0:
        return {"key": "check", "zh": "建议复检佩戴（<95%）"}
    return {"key": "low", "zh": "偏低（<90%），需立即复测"}


def total_scores(
    hr_before: float,
    hr_after: float,
    rmssd_before: float,
    rmssd_after: float,
    br_before: float,
    br_after: float,
    still_before: float,
    still_after: float,
    mood_before: dict | None,
    mood_after: dict | None,
    spo2_before: float = 98.0,
    spo2_after: float = 98.0,
) -> tuple[float, float]:
    """身心舒缓总分（0–10）。

    权重（见 response_matrix.TOTAL_WEIGHTS）：
        主观自评 40% + 心率/HRV 35% + 呼吸/静卧 21% + 血氧 4%
    其中：
      cardio = 0.5 + 0.5 * (0.6·RMSSD升幅 + 0.4·心率降幅)
      resp   = 0.5 + 0.5 * (0.35·呼吸降幅 + 0.65·静卧度/100)
      spo2   = 0.5 + 0.5 * clamp((血氧 - 92)/8, 0, 1)   # 95% 以上视为平稳
    呼吸率（总分 7.35%）与血氧（4%）为低权重辅助指标，血氧同时用于安全门控。
    """
    mb = _mood_mean(mood_before)
    ma = _mood_mean(mood_after)

    clamp = lambda x, lo, hi: max(lo, min(hi, x))
    hr = clamp(5 + (hr_before - hr_after) / 10 * 5, 2, 10)
    rm = clamp(5 + ((rmssd_after - rmssd_before) / rmssd_before * 100
                    if rmssd_before > 0 else 0) / 25 * 5, 2, 10)
    br = clamp(5 + (br_before - br_after) / 4 * 5, 3, 10)
    if 9 <= br_after <= 15:
        br = max(7.5, br)
    still = clamp(0.7 * still_after / 10 + 0.3 * (5 + (still_after - still_before) / 20 * 5), 2, 10)
    mood = clamp(0.6 * ma + 0.4 * clamp(5 + ma - mb, 2, 10), 1, 10)
    w = RM.TOTAL_WEIGHTS
    score = (w["subjective"] * mood + w["cardio"] * (0.45 * hr + 0.55 * rm)
             + w["resp"] * (0.45 * br + 0.55 * still))
    pre = (w["subjective"] * mb + w["cardio"] * 5
           + w["resp"] * (0.45 * 5 + 0.55 * (0.7 * still_before / 10 + 0.3 * 5)))
    return round(score, 1), round(score - pre, 1)


def _mood_mean(m: dict | None) -> float:
    if not m:
        return 5.0
    vals = [float(v) for v in m.values() if isinstance(v, (int, float))]
    return mean(vals) if vals else 5.0
