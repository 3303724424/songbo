"""Two-mode, table-based 0–100 recommendation scoring."""
from __future__ import annotations

from datetime import datetime
from statistics import median

from . import wuyin as W

# Order follows the specification: gong, shang, jue, zhi, yu.
E = ("earth", "metal", "wood", "fire", "water")
A = {"hr": .10, "rmssd": .08, "br": .07, "season": .105, "time": .045}
B = {"hr": .15, "rmssd": .12, "br": .08, "season": .14, "time": .06}
# Rows in gong, shang, jue, zhi, yu order.
PHYS = {
    "hr_fast": (80,45,50,0,100), "hr_normal": (70,65,65,60,65),
    "hr_slow_day": (60,75,85,90,40), "hr_slow_night": (80,60,50,20,90),
    "rmssd_low": (85,60,65,15,100), "rmssd_normal": (70,65,65,65,65),
    "rmssd_high": (70,75,75,75,70),
    "br_fast": (50,100,65,10,90), "br_normal": (70,65,65,65,65),
    "br_slow": (80,70,60,50,85),
}
PURPOSE = {
    "sleep": (70,50,40,10,100), "relax": (75,65,95,25,90),
    "focus": (100,85,60,55,40), "recharge": (70,75,85,95,60),
    "explore": (60,60,60,60,60),
}
FEELING = {
    "tense": (60,65,100,10,80), "excited": (80,50,40,0,100),
    "confused": (100,60,75,45,70), "low": (70,100,80,65,40),
    "tired": (80,70,75,90,90), "calm": (60,60,60,60,60),
}


def classify(values, when, scene, age=None, history=None):
    """Historical resting baseline is supplied explicitly for revisits."""
    history = history or {}
    out = {}
    hr, hrv, br = (values.get(k) for k in ("hr","rmssd","br"))
    if hr is not None:
        ref = history.get("hr")
        fast, slow = (hr > ref*1.10, hr < ref*.90) if ref and ref > 0 else (hr >= 85, hr < 65)
        out["hr"] = ("hr_fast" if fast else
                     ("hr_slow_night" if when.hour >= 21 or when.hour < 5 or scene == "sleep"
                      else "hr_slow_day") if slow else "hr_normal")
    if hrv is not None:
        ref = history.get("rmssd")
        lo, hi = (ref*.85, ref*1.15) if ref and ref > 0 else ((18,45) if age is not None and age >= 50 else (25,55))
        out["rmssd"] = "rmssd_low" if (hrv <= lo if ref and ref > 0 else hrv < lo) else "rmssd_high" if hrv > hi else "rmssd_normal"
    if br is not None:
        ref = history.get("br")
        fast, slow = (br >= ref+2, br <= ref-2) if ref and ref > 0 else (br >= 17, br < 12)
        out["br"] = "br_fast" if fast else "br_slow" if slow else "br_normal"
    return out


def score(answers, when: datetime, frames, age=None, history=None):
    ans = {str(k).lower(): str(v).strip() for k,v in answers.items()}
    mode = "B" if ans.get("mode","A").upper() == "B" else "A"
    scene = ans.get("purpose","explore") if mode == "B" else W.SCENES.get(ans.get("q1","D").upper(), ("relax",""))[0]
    if mode == "A":
        q = {i: float(W.OPTION_SCORE.get(ans.get(f"q{i}","C").upper(),3))*20 for i in range(2,7)}
        energy = ans.get("q7","B").upper()
        if energy == "C":
            subjective = (q[5],q[6],q[3],q[4],q[2])
        elif energy == "A":
            subjective = (q[6],q[5],max(q[2],q[4]),0,q[3])
        else:
            subjective = (q[4],q[5],q[2],q[3],q[6])
        contributions = {"questionnaire": [v*.60 for v in subjective]}
        weights = dict(A)
    else:
        purpose = PURPOSE.get(scene, PURPOSE["explore"])
        feeling = FEELING.get(ans.get("feeling","calm"), FEELING["calm"])
        contributions = {"purpose": [v*.25 for v in purpose], "feeling": [v*.20 for v in feeling]}
        weights = dict(B)
    # Never mix simulated frames with device measurements.
    real = [f for f in frames if f.get("src") != "sim"]
    mixed = bool(real) and len(real) != len(frames)
    source = "watch" if real else "sim" if frames else "missing"
    scoring_frames = real if real else frames
    clean_frames = [f for f in scoring_frames
                    if (f.get("motion") is None or f["motion"] <= 0.6)
                    and (f.get("quality") is None or f["quality"] >= 60)]
    values = {}
    for key in ("hr","rmssd","br","spo2"):
        valid = [f[key] for f in clean_frames if isinstance(f.get(key),(int,float)) and f[key] > 0
                 and f[key] < 1000 and (key != "rmssd" or (f.get("hrvValidPct") is None or f["hrvValidPct"] >= 75))]
        if valid and (key != "rmssd" or len(valid) >= .75*len(clean_frames)):
            values[key] = median(valid)
    if "hr" not in values:
        # Missing HR cannot absorb missing weights. Return a provisional ranking.
        pass
    for key in ("rmssd","br"):
        if key not in values and "hr" in values:
            weights["hr"] += weights[key]
            weights[key] = 0
    bins = classify(values, when, scene, age, history)
    for key in ("hr","rmssd","br"):
        contributions[key] = [v*weights[key] for v in PHYS[bins[key]]] if key in bins else [0.]*5
    season, slot = W.six_qi_of(when), W.time_slot_of(when.hour)
    contributions["season"] = [100*weights["season"] if e == season["element"] else 0 for e in E]
    contributions["time"] = [100*weights["time"] if e == slot["element"] else 0 for e in E]
    scores = {e: round(sum(v[i] for v in contributions.values()), 3) for i,e in enumerate(E)}
    priority = (["water","earth"] if scene == "sleep" else ["earth","metal"] if scene == "focus"
                else [season["element"]])
    priority += [e for e in E if e not in priority]
    ranked = sorted(E, key=lambda e: (-scores[e],priority.index(e)))
    flags = []
    for key, test in (("hr",lambda v: v > 110 or v < 45),
                      ("br",lambda v: v > 28 or v < 8)):
        if key in values and test(values[key]):
            flags.append(key)
    oxygen = sorted((float(f["t"]), f["spo2"]) for f in frames
                    if isinstance(f.get("t"), (int,float))
                    and isinstance(f.get("spo2"), (int,float)) and f["spo2"] > 0)
    run_start = None
    previous = None
    for t, value in oxygen:
        if value < 94:
            if run_start is None or (previous is not None and t-previous > 5):
                run_start = t
            if t-run_start >= 30:
                flags.append("spo2")
                break
        else:
            run_start = None
        previous = t
    times = [float(f["t"]) for f in scoring_frames if isinstance(f.get("t"), (int,float))]
    duration = max(times)-min(times) if len(times) >= 2 else 0
    quality_notes = []
    if mixed:
        quality_notes.append("已排除模拟帧")
    elif source == "sim":
        quality_notes.append("当前使用模拟数据")
    if duration < 120:
        quality_notes.append("未确认达到 2 分钟静息采集")
    if len(clean_frames) < len(scoring_frames):
        quality_notes.append("已剔除高体动或低质量帧")
    subjective = contributions.get("questionnaire")
    raw_subjective = [v/.60 for v in subjective] if subjective else None
    raw_tables = {}
    if mode == "A":
        raw_tables["questionnaire"] = dict(zip(E, subjective))
    else:
        raw_tables["purpose"] = dict(zip(E, purpose))
        raw_tables["feeling"] = dict(zip(E, feeling))
    for key in ("hr", "rmssd", "br"):
        raw_tables[key] = dict(zip(E, PHYS[bins[key]])) if key in bins else None
    raw_tables["season"] = {e: 100 if e == season["element"] else 0 for e in E}
    raw_tables["time"] = {e: 100 if e == slot["element"] else 0 for e in E}
    effective = ({"questionnaire": .60} if mode == "A" else {"purpose": .25, "feeling": .20}) | weights
    per_tone = {
        W.TONE_BY_ELEMENT[e]: {"element": e, "toneZh": W.TONE_ZH[W.TONE_BY_ELEMENT[e]],
            "track": W.TONES[W.TONE_BY_ELEMENT[e]]["track"], "total": scores[e],
            "rank": ranked.index(e)+1,
            "rawScores": {k: v[e] if v is not None else None for k,v in raw_tables.items()},
            "weightedContributions": {k: round(v[e], 3) for k,v in
                ((k, dict(zip(E, vals))) for k, vals in contributions.items())}}
        for e in E
    }
    return {"mode":mode, "scene":scene, "scores":scores, "ranked":ranked,
            "rankedTones": [W.TONE_BY_ELEMENT[e] for e in ranked],
            "effectiveWeights": effective, "rawTables": raw_tables, "perTone": per_tone,
            "subjectiveScores": dict(zip(E, raw_subjective)) if raw_subjective else None,
            "season": season, "timeSlot": slot,
            "baseline": {"age": age, "historical": history or {}, "durationSeconds": duration,
                         "inputFrames": len(frames), "scoringFrames": len(clean_frames)},
            "qualityNotes": quality_notes,
            "bins":bins, "values":values, "weights":weights,
            "contributions":{k:dict(zip(E, map(lambda v: round(v,3), vals)))
                             for k,vals in contributions.items()},
            "safetyFlags":flags, "provisional": "hr" not in values or source != "watch" or duration < 120,
            "source": source,
            "note":"仅供日常选曲参考，异常读数请静坐并核查佩戴。"}


def recommendation(answers, when, frames, age=None, history=None):
    detail = score(answers, when, frames, age, history)
    legacy = W.score_answers(answers, when).to_dict()
    top, second = detail["ranked"][:2]
    primary, backup = W.TONE_BY_ELEMENT[top], W.TONE_BY_ELEMENT[second]
    def card(tone):
        t = W.TONES[tone]
        return {"tone": tone, "toneZh": W.TONE_ZH[tone], "track": t["track"],
                "file": t["file"], "element": t["element"],
                "elementZh": W.ELEMENT_ZH[t["element"]]}
    if detail["mode"] == "B":
        energy = {"tense":"excess", "excited":"excess", "tired":"low"}.get(
            answers.get("feeling"), "balanced")
        legacy["timbre"] = None
        legacy["timbreZh"] = "未指定"
        legacy["energy"] = energy
        legacy["energyZh"] = dict(W.ENERGIES.values())[energy]
    subjective = (detail["rawTables"].get("questionnaire") or
                  {e: round((detail["rawTables"]["purpose"][e]*.25 +
                             detail["rawTables"]["feeling"][e]*.20)/.45, 3) for e in E})
    legacy.update({
        "scores": detail["scores"], "baseScores": subjective,
        "weightedScores": detail["scores"], "dominant": top, "dominantZh": W.ELEMENT_ZH[top],
        "primaryTone": primary, "backupTone": backup, "primary": card(primary), "backup": card(backup),
        "scene": detail["scene"], "sceneZh": {
            v[0]: v[1] for v in W.SCENES.values()}.get(detail["scene"], detail["scene"]),
        "ties": len(set(detail["scores"].values())) < 5 and
                detail["scores"][top] == detail["scores"][second],
        "physioApplied": bool(detail["bins"]), "physioWeights": detail["weights"],
        "physioSource": "watch" if detail["bins"] else None,
        "physioInfo": detail, "physioSummary": "按 HR、RMSSD、BR 分档线性加权",
        "dominantWithoutPhysio": None, "dominantWithoutPhysioZh": None,
        "dominantChangedByPhysio": False, "scoringDetail": detail,
        "routeRule": "双模式百分制加权", "routePrinciple": "按综合适配分排序",
        "reason": f"综合适配分最高，推荐{W.TONE_ZH[primary]}",
        "bestTime": W.BEST_TIME[top], "primaryResponse": W.RM.tone_response(primary),
        "tieNote": "按场景或当令六气优先级决胜" if detail["scores"][top] == detail["scores"][second] else "",
    })
    return legacy


def specification():
    """Public field dictionary for the report's tables 1–4."""
    return {
        "schemaVersion": "4.1.0",
        "scoreUnit": "0–100",
        "toneOrder": list(E),
        "tones": {e: {"tone": W.TONE_BY_ELEMENT[e], "name": W.TONES[W.TONE_BY_ELEMENT[e]]["track"],
                       "elementZh": W.ELEMENT_ZH[e]} for e in E},
        "modeA": {"weights": {"subjective": .60, **A},
                  "questions": [{"id": "q"+str(i), "element": W.Q_ELEMENTS["Q"+str(i)]}
                                for i in range(2,7)],
                  "optionScores": {k: int(v*20) for k,v in W.OPTION_SCORE.items()},
                  "q7": {"B": "平缓·刚刚好", "C": "微蓄·偏内收", "A": "正盛·偏外放"},
                  "mappingInToneOrder": {
                      "B": ["Q4", "Q5", "Q2", "Q3", "Q6"],
                      "C": ["Q5", "Q6", "Q3", "Q4", "Q2"],
                      "A": ["Q6", "Q5", "max(Q2,Q4)", "0", "Q3"]},
                  "q1Options": {k: {"key": v[0], "label": v[1]} for k,v in W.SCENES.items()},
                  "q8Options": {k: {"key": v[0], "label": v[1]} for k,v in W.TIMBRES.items()},
                  "q1Use": "场景匹配及同分决胜", "q8Use": "音色筛选"},
        "modeB": {"weights": {"purpose": .25, "feeling": .20, **B},
                  "purposeTable": PURPOSE, "feelingTable": FEELING,
                  "purposeLabels": {"sleep":"睡前助眠","relax":"减压松绷","focus":"专注理思",
                                    "recharge":"缓解疲惫·充电","explore":"随便听听·顺时静心"},
                  "feelingLabels": {"tense":"偏紧绷/急躁","excited":"偏亢奋/脑子停不下",
                                    "confused":"偏纠结/头脑发沉","low":"偏低落/胸口发闷",
                                    "tired":"偏疲惫/没电乏力","calm":"整体挺平和的"}},
        "physiologyTable": PHYS,
        "classification": {
            "hr": {"unit":"次/分", "first": {"fast":">=85","normal":"65–<85","slow":"<65"},
                   "history": {"fast":">+10%","normal":"±10%","slow":"<-10%"},
                   "slowNight": "21:00–04:59 或助眠"},
            "rmssd": {"unit":"ms","firstUnder50": ["<25","25–55",">55"],
                      "first50Plus":["<18","18–45",">45"],
                      "history":["<=−15%","−15%至+15%（低档边界优先）",">+15%"],
                      "validPctMin":75},
            "br": {"unit":"次/分","first":[">=17","12–<17","<12"],
                   "history":[">=+2","两者之间","<=−2"]}},
        "seasonTable": W.SIX_QI, "timeTable": W.TIME_SLOTS,
        "tieBreak": {"sleep":["water","earth"],"focus":["earth","metal"],"other":"当令六气优先"},
        "fallback": "缺 RMSSD 或 BR 时，其权重并入 HR；缺 HR 时标记暂定",
        "safety": {"spo2Weight":0,"stillWeight":0,"hr":">110 或 <45",
                   "br":">28 或 <8","spo2":"持续 <94%，提示静坐和核查佩戴"},
        "implementationNotes": [
            "历史慢呼吸以低于基线 2 次/分作为深缓档，报告未明确该边界",
            "持续低血氧采用 30 秒观察窗，报告未规定持续时长",
            "体动 >0.6 或质量 <60 的帧剔除，阈值沿用项目配置",
            "低档优先处理 RMSSD 相对基线恰好下降 15% 的边界",
            "首次未提供年龄使用成人默认档",
            "未提供逐搏有效率时以有效帧比例代替，不能确认设备原始信号有效率",
        ],
    }
