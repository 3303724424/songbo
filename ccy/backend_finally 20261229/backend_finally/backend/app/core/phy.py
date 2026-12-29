"""生理证据：个人基线 → 生理紧绷度 + 生理五行权重 → 与问卷融合 / 调节五音计分。

**为什么基线取采集期的前 60 秒，而不是整段 180 秒**：
拿整段算基线，再用同一段算"此刻有多紧"，等于拿自己给自己打分——z 恒等于 0，
生理项永远 50 分，融合只会把问卷分往中间拽。所以基线只取"刚坐下"的前 60 秒，
之后的所有判读都是**相对刚坐下时的变化**：
    采集期后 60 秒 vs 前 60 秒 → 越坐越紧还是越坐越松（参与初始紧绷度与五行权重）
    播放中的最近 60 秒 vs 前 60 秒 → 声音有没有把人放松下来（实时与体验后）

这条口径的代价是：**生理项只解释变化，不解释绝对水平**。没有人群常模之前，
"你比别人紧"这件事不能用自己的基线来论证；能论证的是"你比自己刚进来时更紧"。

两条消费路径：
    1. 紧绷度融合 `fuse()`：只用 HR / RMSSD 的稳健 z（0.65·(−z_HRV) + 0.35·z_HR），
       与问卷紧绷度按 0.7 : 0.3 融合；`source=questionnaire` 表示不达标、退回问卷分。
    2. 五行权重 `physio_weighting()`：用 HR / RMSSD / BR / 静息度 四个信号偏离，
       输出 五行权重 w(E) ∈ [0.75, 1.35]，交给 `wuyin.score_answers(..., physio=...)`
       做 `Final(E) = Base(E) × w(E) + 六气 + 时段` 的加权计分。

三道闸，缺一条就走问卷分 / 权重恒 1：
    1. 基线（前 60 秒）≥ 15 帧、整段 ≥ 30 帧
    2. 基线 HR 与 RMSSD 都有中位数，且至少一项有变异（否则 z 无意义）
    3. 当前窗口 ≥ 10 帧，且确实与基线有差异（|z| ≥ 0.5 / 静息度偏离目标 ≥ 5 个百分点）

融合权重沿用 `tension.PHYSIO_FUSE_LAMBDA = 0.3`（0.7 问卷 + 0.3 生理）。
"""

from __future__ import annotations

from statistics import median, pstdev

from . import tension as TX
from .wuyin import PHYSIO_WEIGHT_MAX, PHYSIO_WEIGHT_MIN

MIN_BASELINE_FRAMES = 30
MIN_REFERENCE_FRAMES = 15
REFERENCE_FRAMES = 60          # 前 60 秒 = "刚坐下"
MIN_LIVE_FRAMES = 10
Z_MIN = 0.5                    # 小于半个标准差就当没变化
HR_Z_FLOOR = 4.0               # bpm：基线无变异时用"生理噪声下限"当尺度
RMSSD_Z_FLOOR = 4.0            # ms
BR_Z_FLOOR = 2.0               # 次/分：呼吸率噪声下限
STILL_TARGET = 85.0            # %：静息度目标线（响应矩阵 still 目标 ≥85%）
STILL_SPAN = 35.0              # %：静息度偏离映射跨度（85%→0，50%→+1）
STILL_TOLERANCE = 5.0          # 个百分点：偏离目标不足 5 个点视为没变化
SOURCE_REAL = ("ppg", "ppg-replay", "band")   # 已知真实来源（文档 / meta 展示用）
SOURCE_SIM = ("sim",)                          # 唯一被排除的模拟来源


def is_real_source(src: str | None) -> bool:
    """是否真实来源：除 `sim`（及空）外一律视为真实。

    后续接新的手环 SDK / PPG 算法库时，自定义 `src`（如 `ble`、`cheez`、`huawei`）
    直接可用，不需要改白名单；只有系统自己的模拟帧 `sim` 被挡在融合与权重之外。
    """
    return str(src or "").strip().lower() not in ("", *SOURCE_SIM)

# ------------------------------------------------- 生理指标 → 五行权重调节 ----
# 信号方向统一为 +1 = 比刚坐下时更紧 / 更亢，−1 = 更松，0 = 与基线持平。
# 五行载荷矩阵（自研，设计思路：先定"该生理偏离主要指向哪一行的偏胜"，再由
# 5×3 路由矩阵把它翻译成五音；不是给某个五音硬编码疗效加分）：
#   心率偏快  → 火（心主血脉，火性急迫）为主、木（肝阳上亢）为辅
#   HRV 偏低  → 木（肝主疏泄，应激郁滞）为主、水（肾藏精，恢复不足）为辅
#   呼吸偏快  → 金（肺主气、司呼吸）为主
#   静息度低  → 木（肝主筋、风动）与火（神浮、坐不住）平分，土（脾主思、不安）少量
# 载荷只是相对大小（同一量纲下比较），权重最终由 λ 与区间截断控制：
#   w(E) = clip(1 + λ · Σ_m loading(E, m) · s_m, 0.75, 1.35)
PHYSIO_WEIGHT_LAMBDA = 0.35
PHYSIO_ELEMENT_LOADINGS = {
    "wood":  {"hr": 0.20, "hrv": 0.55, "br": 0.00, "still": 0.25},
    "fire":  {"hr": 0.60, "hrv": 0.15, "br": 0.10, "still": 0.25},
    "earth": {"hr": 0.00, "hrv": 0.05, "br": 0.05, "still": 0.20},
    "metal": {"hr": 0.00, "hrv": 0.00, "br": 0.70, "still": 0.00},
    "water": {"hr": 0.00, "hrv": 0.40, "br": 0.00, "still": 0.15},
}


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
    """采集期帧 → 个人基线：只取前 60 秒（刚坐下），不是整段平均。

    HR / RMSSD 决定基线是否可用；BR 只在设备给了呼吸率时才建（缺了不影响基线成立）。
    """
    frames = frames or []
    ref = frames[:REFERENCE_FRAMES]
    hrs = [f.get("hr") for f in ref]
    rms = [f.get("rmssd") for f in ref]
    brs = [f.get("br") for f in ref]
    hr_med, hr_mad, hr_n = _median_mad(hrs)
    rm_med, rm_mad, rm_n = _median_mad(rms)
    br_med, br_mad, br_n = _median_mad(brs)
    hr_sd, rm_sd, br_sd = _sd(hrs), _sd(rms), _sd(brs)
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
        "brMedian": br_med,
        "brMad": br_mad,
        "brSd": br_sd,
        "brFrames": br_n,
        "source": src,
        "isReal": is_real_source(src),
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
        "isReal": is_real_source(src),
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


def still_of(f: dict) -> float | None:
    """单帧静息度（0–100%）：优先 stillnessPct，缺省由 motion 换算 (1−motion)×100。"""
    v = f.get("stillnessPct")
    if isinstance(v, (int, float)) and 0 <= v <= 100:
        return float(v)
    m = f.get("motion")
    if isinstance(m, (int, float)) and 0 <= m <= 1:
        return (1.0 - float(m)) * 100.0
    return None


def _signal_of_z(z: float) -> float:
    """稳健 z → [-1, 1] 信号：|z|<0.5 视为没变化，3σ 封顶。"""
    if abs(z) < Z_MIN:
        return 0.0
    return max(-1.0, min(1.0, z / 3.0))


def physio_weighting(frames: list[dict], baseline: dict | None, *,
                     allow_sim: bool = False) -> dict:
    """采集期末帧（最近 60 帧）相对个人基线 → 五行权重向量 w(E) ∈ [0.75, 1.35]。

    四个信号（均为 +1 = 更紧/更亢，−1 = 更松，0 = 与基线持平/缺项）：
        hr    心率中位数相对基线偏高（稳健 z / 3）
        hrv   RMSSD 中位数相对基线偏低（−z / 3）
        br    呼吸率中位数相对基线偏高（稳健 z / 3，噪声下限 2 次/分）
        still 静息度低于目标线 85%（(85 − still) / 35）
    拿到信号后按 PHYSIO_ELEMENT_LOADINGS 加权得到：
        w(E) = clip(1 + 0.35 · Σ_m loading(E,m)·s_m, 0.75, 1.35)

    返回 dict（`weights` 恒存在；未生效时全为 1.0、`applied=False`）：
        applied / source / signals / z / deviations / weights / note
    """
    frames = frames or []
    base = baseline or {}
    src = frame_source(frames) if frames else "sim"
    out: dict = {
        "applied": False,
        "source": src,
        "signals": {"hr": 0.0, "hrv": 0.0, "br": 0.0, "still": 0.0},
        "z": {"hr": None, "hrv": None, "br": None},
        "deviations": {"hr": None, "rmssd": None, "br": None, "stillPct": None,
                       "frames": len(frames)},
        "weights": {e: 1.0 for e in PHYSIO_ELEMENT_LOADINGS},
        "note": "",
    }
    if not base.get("ok"):
        out["note"] = "未建立个人基线，生理权重不参与（按问卷原始分）"
        return out
    if not allow_sim and not is_real_source(src):
        out["note"] = "模拟帧不参与生理权重（按问卷原始分）"
        return out
    if len(frames) < MIN_LIVE_FRAMES:
        out["note"] = f"当前窗口 {len(frames)} 帧（需 ≥{MIN_LIVE_FRAMES}），生理权重不参与"
        return out

    hr_med, _, hr_n = _median_mad([f.get("hr") for f in frames])
    rm_med, _, rm_n = _median_mad([f.get("rmssd") for f in frames])
    br_med, _, br_n = _median_mad([f.get("br") for f in frames])
    stills = [still_of(f) for f in frames if still_of(f) is not None]
    still = round(float(median(stills)), 1) if stills else None
    out["deviations"] = {"hr": hr_med, "rmssd": rm_med, "br": br_med,
                         "stillPct": still, "frames": len(frames)}

    signals = {"hr": 0.0, "hrv": 0.0, "br": 0.0, "still": 0.0}
    zs = {"hr": None, "hrv": None, "br": None}
    if hr_n >= MIN_LIVE_FRAMES and hr_med is not None and base.get("hrMedian") is not None:
        z = z_of(hr_med, base.get("hrMedian"), base.get("hrMad"), base.get("hrSd"), HR_Z_FLOOR)
        zs["hr"] = round(z, 2)
        signals["hr"] = round(_signal_of_z(z), 3)
    if rm_n >= MIN_LIVE_FRAMES and rm_med is not None and base.get("rmssdMedian") is not None:
        z = z_of(rm_med, base.get("rmssdMedian"), base.get("rmssdMad"), base.get("rmssdSd"),
                 RMSSD_Z_FLOOR)
        zs["hrv"] = round(z, 2)
        signals["hrv"] = round(_signal_of_z(-z), 3)      # RMSSD 低于基线 = 更紧
    if br_n >= MIN_LIVE_FRAMES and br_med is not None and base.get("brMedian") is not None:
        z = z_of(br_med, base.get("brMedian"), base.get("brMad"), base.get("brSd"), BR_Z_FLOOR)
        zs["br"] = round(z, 2)
        signals["br"] = round(_signal_of_z(z), 3)
    if still is not None and abs(STILL_TARGET - still) >= STILL_TOLERANCE:
        signals["still"] = round(max(-1.0, min(1.0, (STILL_TARGET - still) / STILL_SPAN)), 3)

    out["signals"] = signals
    out["z"] = zs
    if not any(abs(v) > 0 for v in signals.values()):
        out["note"] = "与自己刚坐下时相比没有明显偏离，生理权重按 1.0（不改分）"
        return out

    weights: dict[str, float] = {}
    for e, row in PHYSIO_ELEMENT_LOADINGS.items():
        bias = sum(row[m] * signals[m] for m in signals)
        w = 1.0 + PHYSIO_WEIGHT_LAMBDA * bias
        weights[e] = round(max(PHYSIO_WEIGHT_MIN, min(PHYSIO_WEIGHT_MAX, w)), 3)
    out["applied"] = True
    out["weights"] = weights
    out["note"] = "生理权重生效：HR/HRV/呼吸率/静息度偏离已折成五行权重"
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