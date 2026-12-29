"""基于有效设备帧的音轨分档决策。阈值为规范工程初值。"""
from __future__ import annotations

from statistics import median
import math

TIERS = ("main", "low_stim", "deep_tail", "fade_out")


def number(v):
    return float(v) if isinstance(v, (int, float)) and math.isfinite(v) else None


def still(f):
    v = number(f.get("stillnessPct"))
    if v is not None:
        return v if 0 <= v <= 100 else None
    m = number(f.get("motion"))
    return (1 - m) * 100 if m is not None and 0 <= m <= 1 else None


def summary(frames):
    # 模拟和回放数据不触发真实播放控制。
    fs = [f for f in frames if f.get("src") in ("band", "ppg")]
    def med(key, lo, hi, gated=False):
        vals = []
        for f in fs:
            s = still(f)
            if gated and (s is None or s < 70):
                continue
            v = number(f.get(key))
            if v is not None and lo <= v <= hi:
                vals.append(v)
        return median(vals) if vals else None
    ss = [still(f) for f in fs if still(f) is not None]
    return {"hr": med("hr", 40, 160), "rmssd": med("rmssd", 1, 300, True),
            "br": med("br", 4, 30, True), "still": sum(ss)/len(ss) if ss else None,
            "spo2": med("spo2", 50, 100), "count": len(fs)}


def delta(v, base):
    return (v - base) / base * 100 if v is not None and base and base > 0 else None


def classify(current, baseline, *, deep_seconds=0, deep_windows=0, sleep=False):
    hr = delta(current.get("hr"), baseline.get("hr"))
    rm = delta(current.get("rmssd"), baseline.get("rmssd"))
    br = current.get("br")
    br0 = baseline.get("br")
    bd = br - br0 if br is not None and br0 is not None else None
    st = current.get("still")
    out = {"hrDeltaPct": hr, "rmssdDeltaPct": rm, "brDelta": bd,
           "brRpm": br, "stillnessPct": st}
    if st is None:
        return None, out
    if st < 70 or (hr is not None and hr > 3) or (
        hr is not None and hr > -2 and rm is not None and rm < 0
    ):
        return "S0", out
    if (sleep and deep_seconds >= 480 and deep_windows >= 3 and st >= 92
            and hr is not None and hr <= -5 and br is not None and 9 <= br <= 15):
        return "S3", out
    if (st >= 85 and hr is not None and hr <= -6 and
            ((rm is not None and rm >= 20) or
             (rm is None and br is not None and br <= 12))):
        return "S2", out
    votes = sum((hr is not None and hr <= -3, rm is not None and rm >= 10,
                 (bd is not None and bd <= -1.5) or (br is not None and 9 <= br <= 15)))
    if st >= 70 and votes >= 2:
        return "S1", out
    return None, out


def decide(frames, baseline_frames, state, now_sec, *, sleep=False):
    """每 60 秒评估。state 由会话保存；时间单位为播放经过秒数。"""
    last = state.get("evaluatedAt")
    if last is not None and now_sec - last < 60:
        return state
    state = dict(state)
    state["evaluatedAt"] = now_sec
    window = [f for f in frames if now_sec - 120 <= f.get("t", -1) <= now_sec]
    base = [f for f in baseline_frames if 300 <= f.get("t", -1) < 600]
    # 独立课前基线没有 5–10 分钟时，使用实际课前采集期。
    if not base:
        base = baseline_frames
    cur, ref = summary(window), summary(base)
    state["metrics"] = cur
    if not window or not base or cur["count"] < 3 or ref["count"] < 3:
        state["quality"] = "insufficient"
        return state
    state["quality"] = "device"
    candidate, changes = classify(cur, ref, deep_seconds=state.get("deepSeconds", 0),
                                 deep_windows=state.get("deepWindows", 0), sleep=sleep)
    if candidate == "S2":
        state["deepCandidateSeconds"] = state.get("deepCandidateSeconds", 0) + 60
        if state["deepCandidateSeconds"] < 180:
            candidate = None
    else:
        state["deepCandidateSeconds"] = 0
    state["changes"] = changes
    state["candidate"] = candidate
    old = state.get("detectedState")
    if candidate == state.get("pending"):
        state["pendingCount"] = state.get("pendingCount", 0) + 1
    else:
        state["pending"], state["pendingCount"] = candidate, 1
    required = 2 if candidate in ("S1", "S2") or old == "S2" else 1
    if candidate and state["pendingCount"] >= required:
        state["detectedState"] = candidate
    current = state.get("detectedState")
    if current == "S2":
        state["deepSeconds"] = state.get("deepSeconds", 0) + 60 if old == "S2" else 60
        state["deepWindows"] = state.get("deepWindows", 0) + 1 if old == "S2" else 1
    else:
        state["deepSeconds"] = state["deepWindows"] = 0
    return state


ACTION = {
    "S0": {"trackTier": "low_stim", "volumeDb": -2, "crossfadeSec": 5, "lowPassHz": 2500, "cueId": "AD_01"},
    "S1": {"trackTier": "main", "volumeDb": 0, "crossfadeSec": 5, "lowPassHz": None, "cueId": "AD_02"},
    "S2": {"trackTier": "deep_tail", "volumeDb": -1.5, "crossfadeSec": 6, "lowPassHz": None, "cueId": "AD_03"},
    "S3": {"trackTier": "fade_out", "volumeDb": -3, "crossfadeSec": 6, "lowPassHz": None, "cueId": None},
}
