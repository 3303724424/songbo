"""生理证据：个人基线 → 生理紧绷度 → 与问卷紧绷度融合。

**为什么基线取采集期的前 60 秒，而不是整段 180 秒**：
拿整段算基线，再用同一段算"此刻有多紧"，等于拿自己给自己打分——z 恒等于 0，
生理项永远 50 分，融合只会把问卷分往中间拽。所以基线只取"刚坐下"的前 60 秒，
之后的所有判读都是**相对刚坐下时的变化**：
    采集期后 60 秒 vs 前 60 秒 → 越坐越紧还是越坐越松（参与初始紧绷度）
    播放中的最近 60 秒 vs 前 60 秒 → 声音有没有把人放松下来（实时与体验后）

这条口径的代价是：**生理项只解释变化，不解释绝对水平**。没有人群常模之前，
"你比别人紧"这件事不能用自己的基线来论证；能论证的是"你比自己刚进来时更紧"。

三道闸，缺一条就走问卷分：
    1. 基线（前 60 秒）≥ 15 帧、整段 ≥ 30 帧
    2. 基线 HR 与 RMSSD 都有中位数，且至少一项有变异（否则 z 无意义）
    3. 当前窗口 ≥ 10 帧，且确实与基线有差异（|z| ≥ 0.5，否则视为"没变化"）

融合权重沿用 `tension.PHYSIO_FUSE_LAMBDA = 0.3`（0.7 问卷 + 0.3 生理）。
"""

from __future__ import annotations

from statistics import median, pstdev

from . import tension as TX

MIN_BASELINE_FRAMES = 30
MIN_REFERENCE_FRAMES = 15
REFERENCE_FRAMES = 60          # 前 60 秒 = "刚坐下"
MIN_LIVE_FRAMES = 10
Z_MIN = 0.5                    # 小于半个标准差就当没变化
HR_Z_FLOOR = 4.0               # bpm：基线无变异时用"生理噪声下限"当尺度
RMSSD_Z_FLOOR = 4.0            # ms
SOURCE_REAL = ("ppg", "ppg-replay")


def _median_mad(vals) -> tuple[float | None, float | None, int]:
    v = [float(x) for x in vals if isinstance(x, (int, float))]
    if not v:
        return None, None, 0
    m = float(median(v))
    mad = float(median([abs(x - m) for x in v]))
    return round(m, 2), round(mad, 3), len(v)


def _sd(vals) -> float | None:
    v = [float(x) for x in vals if isinstance(x, (int, float))]
    return round(float(pstdev(v)), 3) if len(v) >= 2 else None


def z_of(value: float, med: float | None, mad: float | None,
         sd: float | None = None, floor: float = 0.0) -> float:
    """稳健 z：1.4826×MAD 近似标准差，截断到 ±3。

    基线几乎不动时（干跑数据、短窗口），MAD 与 SD 都会接近 0；此时用 floor 当尺度，
    否则 1 bpm 的漂移会被放大成好几个标准差，生理分直接顶到底。
    """
    if med is None:
        return 0.0
    scale = max(1.4826 * (mad or 0.0), float(sd or 0.0), float(floor or 0.0))
    if scale <= 1e-9:
        return 0.0
    return max(-3.0, min(3.0, (float(value) - med) / scale))


def frame_source(frames: list[dict]) -> str:
    """这批帧来自哪：真实 PPG / 回放 / 模拟。"""
    for f in frames:
        s = (f or {}).get("src")
        if s:
            return str(s)
    return "sim"


def baseline_from_frames(frames: list[dict]) -> dict:
    """采集期帧 → 个人基线：只取前 60 秒（刚坐下），不是整段平均。"""
    frames = frames or []
    ref = frames[:REFERENCE_FRAMES]
    hrs = [f.get("hr") for f in ref]
    rms = [f.get("rmssd") for f in ref]
    hr_med, hr_mad, hr_n = _median_mad(hrs)
    rm_med, rm_mad, rm_n = _median_mad(rms)
    hr_sd, rm_sd = _sd(hrs), _sd(rms)
    src = frame_source(frames)
    ok = (
        len(frames) >= MIN_BASELINE_FRAMES
        and hr_n >= MIN_REFERENCE_FRAMES
        and rm_n >= MIN_REFERENCE_FRAMES
        and bool(hr_med) and bool(rm_med)
    )
    note = ""
    if not ok:
        if len(frames) < MIN_BASELINE_FRAMES:
            note = f"基线帧仅 {len(frames)} 条（需 ≥{MIN_BASELINE_FRAMES}）"
        elif hr_n < MIN_REFERENCE_FRAMES:
            note = f"前 {REFERENCE_FRAMES} 秒只有 {hr_n} 帧（需 ≥{MIN_REFERENCE_FRAMES}）"
        elif not rm_med:
            note = "基线缺少 RMSSD，无法建立 HRV 基线"
    return {
        "ok": bool(ok),
        "refSeconds": REFERENCE_FRAMES,
        "hrMedian": hr_med,
        "hrMad": hr_mad,
        "hrSd": hr_sd,
        "hrFrames": hr_n,
        "rmssdMedian": rm_med,
        "rmssdMad": rm_mad,
        "rmssdSd": rm_sd,
        "rmssdFrames": rm_n,
        "source": src,
        "isReal": src in SOURCE_REAL,
        "note": note,
    }


def tension_from_frames(frames: list[dict], baseline: dict | None) -> dict:
    """一段帧 → 生理紧绷度 0–100（相对个人基线）。"""
    frames = frames or []
    hr_med, _, hr_n = _median_mad([f.get("hr") for f in frames])
    rm_med, _, rm_n = _median_mad([f.get("rmssd") for f in frames])
    src = frame_source(frames)
    base = baseline or {}
    out = {
        "ok": False,
        "score": None,
        "hr": hr_med,
        "rmssd": rm_med,
        "hrZ": None,
        "hrvZ": None,
        "frames": min(hr_n, rm_n),
        "source": src,
        "isReal": src in SOURCE_REAL,
        "note": "",
    }
    if not base.get("ok"):
        out["note"] = "未建立个人基线，不产生生理分"
        return out
    if hr_n < MIN_LIVE_FRAMES or rm_n < MIN_LIVE_FRAMES or not hr_med or not rm_med:
        out["note"] = f"当前窗口 {min(hr_n, rm_n)} 帧（需 ≥{MIN_LIVE_FRAMES}）"
        return out
    z_hr = z_of(hr_med, base.get("hrMedian"), base.get("hrMad"), base.get("hrSd"), HR_Z_FLOOR)
    z_hrv = z_of(rm_med, base.get("rmssdMedian"), base.get("rmssdMad"), base.get("rmssdSd"), RMSSD_Z_FLOOR)
    if abs(z_hr) < Z_MIN and abs(z_hrv) < Z_MIN:
        out.update({"note": "与自己刚坐下时相比没有明显变化，生理项不参与融合",
                    "hrZ": round(z_hr, 2), "hrvZ": round(z_hrv, 2)})
        return out
    score = TX.physiology_tension(z_hr, z_hrv)
    out.update({"ok": True, "score": score, "hrZ": round(z_hr, 2), "hrvZ": round(z_hrv, 2),
                "note": f"心率 {hr_med:.0f}（z {z_hr:+.2f}）、RMSSD {rm_med:.0f}（z {z_hrv:+.2f}）"})
    return out


def fuse(questionnaire: dict | None, physiology: dict | None,
         lam: float = TX.PHYSIO_FUSE_LAMBDA, allow_sim: bool = False) -> dict:
    """问卷分与生理分融合；生理不可用（或只有模拟帧）时原样返回问卷分。

    模拟帧（`src=sim`）默认不参与融合：演示模式下心率/HRV 是按进度编的，
    混进来自我证明不了任何事，只会让报告里的"融合"变成假的。
    """
    q = dict(questionnaire or {})
    if not q:
        return {}
    p = physiology or {}
    if not p.get("ok") or p.get("score") is None:
        return {**q, "source": "questionnaire", "physiology": p or None,
                "fusion": None}
    if not allow_sim and p.get("isReal") is False:
        return {**q, "source": "questionnaire", "physiology": p,
                "fusion": {"skipped": "simulated", "source": p.get("source")}}
    q_score = float(q.get("score") or 0.0)
    p_score = float(p["score"])
    score = TX.fuse_physiology(q_score, p_score, lam)
    lv = TX.tension_level_of(score)
    return {
        **q,
        "score": score,
        "level": lv["level"],
        "levelZh": lv["levelZh"],
        "note": lv["note"],
        "source": "fused",
        "physiologyScore": p_score,
        "physiology": p,
        "fusion": {
            "lambda": lam,
            "questionnaireScore": q_score,
            "physiologyScore": p_score,
            "source": p.get("source"),
        },
    }