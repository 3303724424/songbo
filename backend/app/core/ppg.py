"""PPG 原始信号 → 心率 / HRV（纯 numpy 实现，不依赖 scipy）。

为什么不用 scipy：交付环境 `requirements.txt` 只有 numpy，`backend_heart` 那套
`sosfiltfilt + find_peaks` 装不上就跑不起来。这里用两级滑动平均做带通、用自适应阈值
+ 不应期找峰，精度够做"趋势与相对基线"，不追求临床级。

设备协议（与 backend_heart / ppg-service 一致）：
    每条一行 ASCII —— ``PPG原始ADC,设备心率,血氧``，标称采样率 125 Hz。
    也可以直接喂采样点数组（前端/回放用这个口）。

输出直接对齐后端帧字段：hr / rmssd / rr，另附 sdnn / pnn50 / quality 供判定。

质量门槛沿用 `backend_heart/hrv.py` 的口径：间隔少于 4 个、质量低于 40、时长不足 8 秒，
一律判不可用（宁可不算，也不拿噪声出数）。
"""

from __future__ import annotations

import math

import numpy as np

DEFAULT_FS = 125.0
BAND = (0.5, 5.0)          # Hz：覆盖 30–300 bpm，同时滤掉基线漂移与工频
REFRACTORY = 0.33          # s：生理上限 180 bpm
MIN_SECONDS = 8.0          # 短于此不判读
MIN_IBI = 4
QUALITY_MIN = 40.0
HR_RANGE = (40.0, 180.0)
IBI_RANGE = (300.0, 1500.0)  # ms


def parse_line(line: str) -> dict:
    """解析 ADC,HR,HRV；第三列不是血氧。"""
    if not line or not isinstance(line, str):
        return {}
    parts = [p.strip() for p in line.strip().replace("\t", ",").split(",")]
    if len(parts) < 1 or not parts[0]:
        return {}
    out: dict = {"adc": None, "deviceHr": None, "deviceHrv": None}
    try:
        out["adc"] = float(parts[0])
    except ValueError:
        return {}
    if len(parts) > 1 and parts[1]:
        try:
            out["deviceHr"] = float(parts[1])
        except ValueError:
            pass
    if len(parts) > 2 and parts[2]:
        try:
            out["deviceHrv"] = float(parts[2])
        except ValueError:
            pass
    return out


def moving_average(x: np.ndarray, win: int) -> np.ndarray:
    """居中滑动平均（同长度，边缘按实际点数归一）。"""
    x = np.asarray(x, dtype=float)
    if win <= 1 or x.size == 0:
        return x.copy()
    win = min(win, x.size)
    k = np.ones(win, dtype=float)
    num = np.convolve(x, k, mode="same")
    den = np.convolve(np.ones_like(x), k, mode="same")
    den[den == 0] = 1.0
    return num / den


def bandpass(x, fs: float = DEFAULT_FS, band: tuple[float, float] = BAND) -> np.ndarray:
    """带通：LP(hi) − LP(lo)，两级滑动平均，等价于一个粗糙的带通 FIR。"""
    x = np.asarray(x, dtype=float)
    if x.size < 4:
        return x - (np.mean(x) if x.size else 0.0)
    x = x - np.median(x)
    lo, hi = band
    win_lo = max(3, int(round(0.44 * fs / max(lo, 0.05))))   # 低端：长窗
    win_hi = max(3, int(round(0.44 * fs / max(hi, 0.05))))   # 高端：短窗
    if win_hi >= win_lo:
        win_hi = max(3, win_lo // 3)
    lp_hi = moving_average(x, win_hi)
    lp_lo = moving_average(x, win_lo)
    return lp_hi - lp_lo


def detect_peaks(y, fs: float = DEFAULT_FS, refractory: float = REFRACTORY) -> list[int]:
    """自适应阈值找峰。返回采样点下标。

    阈值取 99 分位的 40%（归一化后），并设 0.2 下限；相邻峰小于不应期时保留更高的那个。
    """
    y = np.asarray(y, dtype=float)
    if y.size < 5:
        return []
    y = moving_average(y, 3)
    scale = float(np.std(y))
    if scale <= 1e-12:
        return []
    z = (y - np.median(y)) / scale
    thr = max(0.2, 0.40 * float(np.percentile(z, 99)))
    peaks: list[int] = []
    gap = max(1, int(round(refractory * fs)))
    for i in range(1, z.size - 1):
        if z[i] <= thr or z[i] < z[i - 1] or z[i] <= z[i + 1]:
            continue
        if peaks and i - peaks[-1] < gap:
            if z[i] > z[peaks[-1]]:
                peaks[-1] = i
            continue
        peaks.append(i)
    return peaks


def clean_ibi(ibi_ms) -> np.ndarray:
    """剔除生理外间隔与相对中位数偏离 >20% 的异常（早搏/漏检）。"""
    x = np.asarray([v for v in ibi_ms if v is not None and math.isfinite(v)], dtype=float)
    if x.size == 0:
        return x
    x = x[(x >= IBI_RANGE[0]) & (x <= IBI_RANGE[1])]
    if x.size < 3:
        return x
    med = float(np.median(x))
    return x[np.abs(x - med) <= 0.20 * med]


def _hrv_of(ibi: np.ndarray) -> dict:
    if ibi.size < 2:
        return {"rmssd": 0.0, "sdnn": 0.0, "pnn50": 0.0, "hr": 0.0, "cv": 1.0}
    d = np.abs(np.diff(ibi))
    rmssd = float(np.sqrt(np.mean(np.diff(ibi) ** 2)))
    sdnn = float(np.std(ibi, ddof=1)) if ibi.size > 2 else 0.0
    pnn50 = float(np.mean(d > 50.0) * 100.0)
    hr = float(60000.0 / np.median(ibi)) if np.median(ibi) > 0 else 0.0
    cv = float(np.std(ibi) / np.mean(ibi)) if np.mean(ibi) > 0 else 1.0
    return {"rmssd": round(rmssd, 1), "sdnn": round(sdnn, 1),
            "pnn50": round(pnn50, 1), "hr": round(hr, 1), "cv": cv}


def _periodicity(y: np.ndarray, lag_samples: float) -> float:
    """脉搏周期性：在滞后 = 中位 IBI 处的归一化自相关（±2 点取最大）。

    只用 IBI 的变异系数判好坏会被"规则噪声"骗过（噪声峰也能排得很匀），
    所以再加一道周期性检查：真脉搏在自身周期处必然高相关，噪声不会。
    """
    y = np.asarray(y, dtype=float)
    if y.size < 8:
        return 0.0
    y = y - float(np.mean(y))
    denom = float(np.sum(y * y))
    if denom <= 1e-12:
        return 0.0
    best = 0.0
    c = int(round(lag_samples))
    for lag in range(max(2, c - 2), min(y.size - 2, c + 3)):
        best = max(best, float(np.sum(y[:-lag] * y[lag:]) / denom))
    return max(0.0, best)


def _candidate(y: np.ndarray, fs: float, duration: float, sign: int) -> dict:
    peaks = detect_peaks(sign * y, fs)
    if len(peaks) < 2:
        return {"ok": False, "quality": 0.0, "peaks": peaks, "ibi": np.array([]),
                "hr": 0.0, "cv": 1.0, "rmssd": 0.0, "sdnn": 0.0, "pnn50": 0.0,
                "periodicity": 0.0}
    ibi_all = np.diff(np.asarray(peaks, dtype=float)) / fs * 1000.0
    ibi = clean_ibi(ibi_all)
    h = _hrv_of(ibi)
    hr = h["hr"]
    if not (HR_RANGE[0] <= hr <= HR_RANGE[1]) or ibi.size < 2:
        return {"ok": False, "quality": 0.0, "peaks": peaks, "ibi": ibi,
                "hr": hr, **{k: h[k] for k in ("cv", "rmssd", "sdnn", "pnn50")},
                "periodicity": 0.0}
    per = _periodicity(sign * y, float(np.median(ibi)) / 1000.0 * fs)
    # 质量：规律性 45% + 覆盖度 25% + 周期性 30%
    regularity = 100.0 * (1.0 - min(1.0, h["cv"] / 0.30))
    expected = max(1.0, duration * hr / 60.0)
    coverage = 100.0 * min(1.0, len(ibi) / expected)
    quality = round(0.45 * regularity + 0.25 * coverage + 30.0 * min(1.0, per / 0.6), 1)
    return {"ok": True, "quality": quality, "peaks": peaks, "ibi": ibi, "hr": hr,
            "cv": h["cv"], "rmssd": h["rmssd"], "sdnn": h["sdnn"], "pnn50": h["pnn50"],
            "periodicity": round(per, 3)}


def metrics(samples, fs: float = DEFAULT_FS, spo2: float | None = None,
            device_hr: float | None = None) -> dict:
    """采样点 → 心率 / HRV / 质量。

    极性自动判定：PPG 有的设备出"血容量↑→ADC↑"，有的反过来（吸光度），
    两极性各跑一遍，取可用且质量更高的那个。
    """
    x = np.asarray([v for v in samples if v is not None], dtype=float)
    duration = x.size / fs if fs else 0.0
    base = {
        "fs": fs, "duration": round(duration, 2), "samples": int(x.size),
        "spo2": spo2, "deviceHr": device_hr,
    }
    if x.size < int(MIN_SECONDS * fs):
        return {**base, "ok": False, "usable": False, "quality": 0.0,
                "hr": device_hr or 0.0, "rmssd": 0.0, "sdnn": 0.0, "pnn50": 0.0,
                "ibiCount": 0, "ibi": [], "polarity": 0,
                "note": f"采样不足 {MIN_SECONDS:.0f} 秒，只缓存不算"}

    y = bandpass(x, fs)
    best = None
    for sign in (1, -1):
        c = _candidate(y, fs, duration, sign)
        c["polarity"] = sign
        if best is None:
            best = c
            continue
        # 可用优先，其次质量高，再次 IBI 变异小
        key_new = (c["ok"], c["quality"], -c["cv"])
        key_old = (best["ok"], best["quality"], -best["cv"])
        if key_new > key_old:
            best = c
    assert best is not None

    ibi_list = [round(float(v), 1) for v in best["ibi"]][-30:]
    usable = bool(
        best["ok"]
        and len(ibi_list) >= MIN_IBI
        and best["quality"] >= QUALITY_MIN
        and best.get("periodicity", 0.0) >= 0.35
        and duration >= MIN_SECONDS
    )
    note = ""
    if not best["ok"]:
        note = "未找到稳定脉搏峰（信号弱或电极脱落）"
    elif len(ibi_list) < MIN_IBI:
        note = f"有效间隔仅 {len(ibi_list)} 个（需 ≥{MIN_IBI}）"
    elif best.get("periodicity", 0.0) < 0.35:
        note = f"周期性不足（{best.get('periodicity', 0.0):.2f}），判为噪声而非脉搏"
    elif best["quality"] < QUALITY_MIN:
        note = f"信号质量 {best['quality']:.0f}（需 ≥{QUALITY_MIN:.0f}）"

    return {
        **base,
        "ok": bool(best["ok"]),
        "usable": usable,
        "quality": float(best["quality"]),
        "periodicity": float(best.get("periodicity", 0.0)),
        "hr": float(best["hr"]) if best["ok"] else float(device_hr or 0.0),
        "rmssd": float(best["rmssd"]),
        "sdnn": float(best["sdnn"]),
        "pnn50": float(best["pnn50"]),
        "ibiCount": len(ibi_list),
        "ibi": ibi_list,
        "polarity": int(best["polarity"]),
        "note": note,
    }


def frame_of(m: dict) -> dict:
    """PPG 指标 → 后端帧（只取 add_frame 认识的字段）。"""
    if not m or not m.get("usable"):
        return {}
    f = {
        "hr": m.get("hr"),
        "rmssd": m.get("rmssd"),
        "spo2": m.get("spo2"),
        "rr": m.get("ibi") or [],
        "src": "ppg",
    }
    return {k: v for k, v in f.items() if v is not None}


# BLE research mode: use a longer window and preserve the adjacency of intervals.
BLE_HRV_MIN_SECONDS = 30.0
BLE_HRV_WINDOW_SECONDS = 60.0
BLE_HRV_MIN_VALID_RATIO = 0.80


def pulse_hrv(samples, fs: float) -> dict:
    """Estimate pulse rate variability (RMSSD ms) using ADC only.

    No hardware HRV, no synthetic beats, and no differences across bad intervals.
    A 30–60 s PPG window is useful for research trends, not an ECG validation.
    """
    from scipy.signal import butter, sosfiltfilt, find_peaks

    x = np.asarray(samples, dtype=float)
    base = {"usable": False, "rmssd": None, "sdnn": None, "pnn50": None,
            "hr": None, "quality": None, "validRatio": None, "ibiCount": 0,
            "ibi": [], "windowSeconds": 0.0, "note": ""}
    if not math.isfinite(fs) or fs < 10 or x.ndim != 1:
        return {**base, "note": "PPG 采样率无效"}
    x = x[-int(BLE_HRV_WINDOW_SECONDS * fs):]
    seconds = len(x) / fs
    base["windowSeconds"] = round(seconds, 2)
    if seconds < BLE_HRV_MIN_SECONDS:
        return {**base, "note": f"缓存 PPG 波形 {seconds:.1f}/{BLE_HRV_MIN_SECONDS:.0f} 秒"}
    if not np.all(np.isfinite(x)) or np.ptp(x) <= 1e-9:
        return {**base, "note": "PPG 信号缺失或平坦"}
    y = sosfiltfilt(butter(3, (0.5, min(5.0, fs * .45)), btype="bandpass",
                            fs=fs, output="sos"), x)
    scale = float(np.std(y))
    if scale <= 1e-9:
        return {**base, "note": "PPG 脉搏信号过弱"}
    candidates = []
    for polarity in (1, -1):
        z = y * polarity
        peaks, _ = find_peaks(z, distance=max(1, int(.33 * fs)),
                              prominence=.55 * scale)
        # Filter edge transients and refine peak times with local quadratic fitting.
        peaks = peaks[(peaks >= int(.5 * fs)) & (peaks < len(z) - int(.5 * fs))]
        if len(peaks) < 12:
            continue
        a, b, c = z[peaks - 1], z[peaks], z[peaks + 1]
        denominator = a - 2*b + c
        offset = np.divide(.5*(a-c), denominator, out=np.zeros_like(b),
                           where=np.abs(denominator) > 1e-12)
        times = (peaks + np.clip(offset, -.5, .5)) / fs
        ibi = np.diff(times) * 1000.0
        plausible = (ibi >= IBI_RANGE[0]) & (ibi <= IBI_RANGE[1])
        if np.count_nonzero(plausible) < 10:
            continue
        med = float(np.median(ibi[plausible]))
        valid = plausible & (np.abs(ibi-med) <= .25*med)
        valid_ratio = float(np.mean(valid))
        adjacent = valid[:-1] & valid[1:]
        diffs = np.diff(ibi)[adjacent]
        if len(diffs) < 10:
            continue
        hr = 60000.0 / med
        periodicity = _periodicity(z, med / 1000 * fs)
        coverage = min(1.0, np.count_nonzero(valid) / max(1., (seconds-1)*hr/60))
        quality = 100 * (.45*valid_ratio + .25*coverage + .30*min(1., periodicity/.6))
        candidates.append({"hr": round(hr, 1), "validRatio": round(valid_ratio, 3),
                           "quality": round(quality, 1), "periodicity": round(periodicity, 3),
                           "coverage": coverage, "ibiCount": int(np.count_nonzero(valid)),
                           "ibi": [round(float(v), 2) for v in ibi[valid]],
                           "rmssd": round(float(np.sqrt(np.mean(diffs**2))), 2),
                           "sdnn": round(float(np.std(ibi[valid], ddof=1)), 2),
                           "pnn50": round(float(np.mean(np.abs(diffs)>50)*100), 2),
                           "polarity": polarity})
    if not candidates:
        return {**base, "note": "有效脉搏间隔不足"}
    best = max(candidates, key=lambda v: v["quality"])
    if (best["validRatio"] < BLE_HRV_MIN_VALID_RATIO or best["coverage"] < .75
            or best["periodicity"] < .35 or best["quality"] < 70
            or not HR_RANGE[0] <= best["hr"] <= HR_RANGE[1]):
        return {**base, "quality": best["quality"], "validRatio": best["validRatio"],
                "ibiCount": best["ibiCount"], "note": "PPG 波形质量不足，暂停 HRV 计算"}
    return {**base, **best, "usable": True, "note": "ADC 波形估算 RMSSD"}


def synth(seconds: float = 20.0, hr: float = 72.0, rmssd: float = 35.0,
          fs: float = DEFAULT_FS, seed: int = 7) -> list[float]:
    """造一段"像 PPG"的波形，用于回放与自测。

    基波 + 二次谐波模拟脉搏波型；瞬时周期按 0.25 Hz 呼吸性窦性心律不齐调制，
    调制幅度取 RMSSD 的量级，再叠一点白噪声。
    """
    rng = np.random.default_rng(seed)
    n = max(1, int(seconds * fs))
    t = np.arange(n) / fs
    base_rr = 60.0 / max(hr, 30.0)
    mod = (rmssd / 1000.0) * np.sin(2 * np.pi * 0.25 * t)
    inst_freq = 1.0 / np.clip(base_rr + mod, 0.30, 2.0)
    phase = 2 * np.pi * np.cumsum(inst_freq) / fs
    y = np.sin(phase) + 0.35 * np.sin(2 * phase - 0.6) + 0.06 * rng.standard_normal(n)
    return [round(float(v), 5) for v in y]
