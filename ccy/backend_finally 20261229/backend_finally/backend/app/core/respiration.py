"""PPG respiratory rate estimation using beat interval and amplitude modulation.

Python adaptation of the feature-based approach in RRest (Peter H. Charlton,
King's College London, GPL-3.0-or-later). This is not a full RRest port.
"""
from __future__ import annotations

import numpy as np
from scipy import signal

MIN_SECONDS = 30.0
RESP_BAND = (0.10, 0.50)  # 6–30 breaths/min, adult research setting


def _spectrum(times, values):
    """Interpolate a beat series and estimate its dominant respiratory peak."""
    if len(times) < 12 or times[-1] - times[0] < MIN_SECONDS - 2:
        return None
    grid = np.arange(times[0], times[-1], 0.25)
    if len(grid) < 100:
        return None
    y = np.interp(grid, times, values)
    y = signal.detrend(y)
    if np.std(y) < 1e-8:
        return None
    freq, power = signal.periodogram(y, fs=4.0, window="hann",
                                      nfft=max(1024, len(y)), scaling="spectrum")
    band = (freq >= RESP_BAND[0]) & (freq <= RESP_BAND[1])
    f, p = freq[band], power[band]
    if not len(p) or p.sum() <= 1e-16:
        return None
    i = int(np.argmax(p))
    # Concentration around peak, using actual window resolution.
    width = 1.5 / (grid[-1] - grid[0])
    concentration = float(p[np.abs(f - f[i]) <= width].sum() / p.sum())
    if concentration < 0.35:
        return None
    return float(f[i] * 60), concentration


def estimate(samples, fs: float) -> dict:
    """Estimate breaths/min from uniformly sampled PPG; return None if unreliable."""
    def unavailable(reason):
        return {"br": None, "usable": False, "reason": reason,
                "method": "rrest-inspired-fm-am", "channels": {}}

    x = np.asarray(samples, dtype=float)
    if not np.isfinite(fs) or fs < 10 or x.ndim != 1:
        return unavailable("invalid_sampling")
    if len(x) < int(np.ceil(MIN_SECONDS * fs)):
        return unavailable("insufficient_duration")
    if not np.all(np.isfinite(x)) or np.std(x) < 1e-10:
        return unavailable("invalid_signal")
    # Preserve amplitude modulation by filtering only the cardiac component.
    sos = signal.butter(3, [0.5, min(5.0, fs * 0.45)], btype="bandpass",
                        fs=fs, output="sos")
    y = signal.sosfiltfilt(sos, x)
    candidates = []
    for sign in (1, -1):
        z = sign * y
        peaks, _ = signal.find_peaks(z, distance=int(fs * 0.40),
                                      prominence=float(np.std(z) * 0.55))
        if len(peaks) < 15:
            continue
        intervals = np.diff(peaks) / fs
        valid = (intervals >= 0.4) & (intervals <= 1.5)
        score = float(valid.mean()) * min(1.0, len(peaks) / (len(x)/fs))
        candidates.append((score, z, peaks))
    if not candidates:
        return unavailable("insufficient_beats")
    score, z, peaks = max(candidates, key=lambda c: c[0])
    if score < 0.7:
        return unavailable("irregular_beats")
    intervals = np.diff(peaks) / fs
    valid = (intervals >= 0.4) & (intervals <= 1.5)
    median = np.median(intervals[valid]) if valid.any() else 0
    valid &= np.abs(intervals - median) <= 0.20 * median
    if valid.mean() < 0.7:
        return unavailable("irregular_beats")
    # Midpoint times for frequency modulation (FM).
    fm_t = (peaks[1:] + peaks[:-1]) / (2 * fs)
    # Pulse amplitude is peak minus preceding trough (AM).
    amplitudes = np.array([z[peaks[i+1]] - np.min(z[peaks[i]:peaks[i+1]])
                           for i in range(len(peaks)-1)])
    am_t = peaks[1:] / fs
    channels = {}
    for name, times, values in (
        ("FM", fm_t[valid], intervals[valid]),
        ("AM", am_t[valid], amplitudes[valid]),
    ):
        result = _spectrum(times, values)
        if result:
            channels[name] = {"br": round(result[0], 1), "quality": round(result[1], 3)}
    # Require independent feature agreement to limit spurious peaks.
    if len(channels) < 2 or abs(channels["FM"]["br"] - channels["AM"]["br"]) > 3:
        result = unavailable("insufficient_agreement")
        result["channels"] = channels
        return result
    weights = [v["quality"] for v in channels.values()]
    br = float(np.average([v["br"] for v in channels.values()], weights=weights))
    return {"br": round(br, 1), "usable": True, "reason": "",
            "method": "rrest-inspired-fm-am", "channels": channels}
