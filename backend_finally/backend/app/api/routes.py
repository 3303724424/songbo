"""五音颂钵后端路由。"""

from __future__ import annotations

import shutil
import json
import re
from contextlib import nullcontext
import tempfile
import uuid
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response

from .. import APP_NAME, __version__
from ..core.config import BASE, STAGES
from ..core import activity as ACT
from ..core import phy as PHY
from ..core import ppg as P
from ..core import response_matrix as RM
from ..core import tension as TX
from ..core import wuyin as W
from ..core import weighted_score as WS
from ..services import audio_lib as A
from ..services import bowl_audio as B
from ..services import guide_import as G
from ..services.manager import manager
from ..services import manager as MG
from ..services import recording as REC
from ..services.ble import receiver
from ..services.session import FEEDBACK_LEVELS, QUESTIONNAIRE, SessionError
from .schemas import (
    ActivityIn,
    ActivityOut,
    VitalsOut,
    SessionOut,
    DeviceDataIn,
    AudioPatchIn,
    BindDeviceIn,
    BleConnectIn,
    CreateSessionIn,
    FeedbackIn,
    FrameIn,
    ImportDirIn,
    MoodAfterIn,
    PpgIn,
    PpgReplayIn,
    QuestionnaireIn,
)

router = APIRouter()

TEMPLATE_CSV = Path(__file__).resolve().parents[2] / "data" / "templates" / "引导词导入模板.csv"
AUDIO_FILE_KEYS = ("files", "file")


def _sess(session_id: str):
    s = manager.get(session_id)
    if s is None:
        raise HTTPException(status_code=404, detail=f"会话 {session_id} 不存在")
    return s


def _scene_list(raw: str | None) -> list[str] | None:
    """「explore,relax / explore，relax」→ ["explore", "relax"]。"""
    if not raw:
        return None
    items = [s.strip() for s in raw.replace("，", ",").replace("/", ",").split(",")]
    return [s for s in items if s] or None


def _wrap(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except SessionError as exc:
        raise HTTPException(status_code=exc.code, detail=exc.message) from exc


def _track_of(view: dict) -> dict | None:
    """换曲只回当前可播曲目：id / url / 时长，不含曲名、五音、音色标签。"""
    state = view.get("state")
    if state == "questionnaire":
        track = view.get("trialTrack") or {}
    elif state == "transition":
        transition = view.get("transition") or {}
        track = {"id": transition.get("to"), "url": transition.get("url")}
    else:
        track = (view.get("recommendation") or {}).get("audio") or {}
    if not track:
        return None
    return {
        "id": track.get("id") or track.get("trackId"),
        "url": track.get("url"),
        "durationSeconds": track.get("durationSeconds"),
    }


# ------------------------------------------------------------------ meta ----
@router.get("/api/health")
def health() -> dict:
    items = A.list_audio(enabled_only=False)
    voices = [i for i in items if i["role"] == "voice"]
    return {
        "status": "ok",
        "app": APP_NAME,
        "version": __version__,
        "audioItems": len(items),
        "audioByRole": {r: sum(1 for i in items if i["role"] == r) for r in A.ROLES},
        "voiceByStage": {
            st: sum(1 for i in voices if (i.get("stage") or "") == st) for st in A.VOICE_STAGES
        },
        "states": ["wait_device", "questionnaire", "baseline", "recommend",
                   "playing", "transition", "report"],
        "baselineSeconds": BASE.baseline_seconds,
        "playbackSeconds": BASE.playback_seconds,
    }


@router.get("/api/meta")
def meta() -> dict:
    payload = {
        "app": APP_NAME,
        "version": __version__,
        "questionnaire": QUESTIONNAIRE,
        "stages": STAGES,
        "baselineSeconds": BASE.baseline_seconds,
        "playbackSeconds": BASE.playback_seconds,
        "tones": W.TONES,
        "elements": W.ELEMENT_ZH,
        "energies": [{"key": v[0], "label": v[1]} for v in W.ENERGIES.values()],
        "timbres": [{"key": v[0], "label": v[1]} for v in W.TIMBRES.values()],
        "scenes": [{"key": v[0], "label": v[1]} for v in W.SCENES.values()],
        "feedbackLevels": [{"key": k, "label": v} for k, v in FEEDBACK_LEVELS.items()],
        "roles": ["bowl", "bg", "voice"],
        "audioStages": [s["key"] for s in STAGES],
        "voiceStages": list(A.VOICE_STAGES),
        "stageLabels": A.STAGE_LABELS,
        # 五音 × 生命指标响应矩阵（含呼吸率/血氧两个低权重指标）
        "responseMatrix": RM.all_responses(),
        "vitalSigns": RM.vital_signs(),
        "lowWeightMetrics": RM.low_weight_metrics(),
        "vitalWeights": RM.scoring_weights(),
        "tension": {
            "weights": TX.TENSION_WEIGHTS,
            "energy": TX.TENSION_ENERGY,
            "direction": TX.TENSION_DIRECTION,
            "levels": [
                {"upper": u, "level": k, "label": zh}
                for u, k, zh, _ in TX.TENSION_LEVELS
            ],
            "types": [
                {"element": e, "label": zh, "desc": desc}
                for e, (_, zh, desc) in TX.TENSION_TYPE.items()
            ],
            "confidence": {"high": 0.75, "mid": 0.50,
                           "formula": "0.45·完整度 + 0.30·作答区分度 + 0.25·自评一致性"},
            "physiologyFuseLambda": TX.PHYSIO_FUSE_LAMBDA,
            "formula": "0.40·能量态(Q7) + 0.35·五维偏胜×方向(Q2–Q6) + 0.25·体验前自评 tension，×100",
            "excluded": ["Q1 场景", "Q8 音色", "六气主气", "时段流注"],
            "doc": "docs/紧绷程度算法说明.md",
        },
        "ppg": {
            "fs": P.DEFAULT_FS,
            "band": list(P.BAND),
            "refractory": P.REFRACTORY,
            "minSeconds": P.MIN_SECONDS,
            "minIbi": P.MIN_IBI,
            "qualityMin": P.QUALITY_MIN,
            "baselineFrames": PHY.MIN_BASELINE_FRAMES,
            "liveFrames": PHY.MIN_LIVE_FRAMES,
            "fuseLambda": TX.PHYSIO_FUSE_LAMBDA,
            "routeProfile": W.TENSION_PROFILE,
            "endpoints": {
                "ingest": "POST /api/sessions/{id}/ppg",
                "vitals": "GET /api/sessions/{id}/vitals",
                "replay": "POST /api/sessions/{id}/ppg/replay",
            },
            "doc": "docs/生理链路对接说明.md",
        },
        "physioWeights": {
            "formula": "w(E)=clip(1+λ·Σ_m loading(E,m)·s_m, 0.75, 1.35); final(E)=base(E)×w(E)+六气+时段",
            "lambda": PHY.PHYSIO_WEIGHT_LAMBDA,
            "range": [W.PHYSIO_WEIGHT_MIN, W.PHYSIO_WEIGHT_MAX],
            "loadings": PHY.PHYSIO_ELEMENT_LOADINGS,
            "signals": ["hr", "hrv", "br", "still"],
            "floors": {"hr": PHY.HR_Z_FLOOR, "rmssd": PHY.RMSSD_Z_FLOOR, "br": PHY.BR_Z_FLOOR},
            "stillTarget": PHY.STILL_TARGET,
            "stillSpan": PHY.STILL_SPAN,
            "sourceReal": list(PHY.SOURCE_REAL),
            "sourceSim": list(PHY.SOURCE_SIM),
            "sourceRule": "除 sim 外的 src 均视为真实来源，后续接新手环/算法库可直接用自定义 src",
            "note": "模拟帧不参与；未建立基线或与刚坐下相比无偏离时权重恒 1.0",
            "doc": "docs/生理链路对接说明.md",
        },
        "bowlAudio": B.describe(),
        # 规则契约（对齐《规则工作台》建库 JSON，供前端与验收脚本直接读）
        "weightedScoring": {
            "modeA": WS.A, "modeB": WS.B,
            "purposeOptions": list(WS.PURPOSE), "feelingOptions": list(WS.FEELING),
            "elementOrder": list(WS.E), "physiologyTable": WS.PHYS,
            "note": "当前选曲采用百分制线性加权，静息度与血氧不参与选音加分。",
        },
        "ruleSpec": {
            "schemaVersion": "4.0.0",
            "scoring": {
                "formula": "总分 = 主观分×权重 + HR分×权重 + RMSSD分×权重 + BR分×权重 + 六气分×权重 + 时段分×权重",
                "modeA": {"subjective": 0.60, "hr": 0.10, "rmssd": 0.08, "br": 0.07, "season": 0.105, "time": 0.045},
                "modeB": {"purpose": 0.25, "feeling": 0.20, "hr": 0.15, "rmssd": 0.12, "br": 0.08, "season": 0.14, "time": 0.06},
                "spo2": 0, "still": 0,
            },
            "tieBreak": {**W.TIE_FIRST, "others": "顺取五行首项（木火土金水）"},
            "routing": {el: {en: {"primary": p, "fallback": [] if p == b else [b]}
                            for en, (p, b) in row.items()} for el, row in W.ROUTE.items()},
            "audioSpec": {
                "sampleRate": BASE.library_sample_rate,
                "bitrateKbps": BASE.library_bitrate_kbps,
                "voiceDuckingDb": BASE.voice_ducking_db,
            },
            "feedbackFields": ["track_id", "primary_element", "energy_state",
                               "six_qi", "feedback_level"],
        },
    }


    # The report's scoring contract supersedes the earlier multiplier model.
    spec = WS.specification()
    payload["weightedScoring"] = spec
    payload["physioWeights"] = {
        "formula": "Σ(分项适配分 × 分项权重)",
        "modeA": spec["modeA"]["weights"], "modeB": spec["modeB"]["weights"],
        "scoringSignals": ["hr", "rmssd", "br"], "safetyOnly": ["spo2"],
        "excludedFromScoring": ["still"], "fallback": spec["fallback"],
    }
    payload["ruleSpec"] = {
        "schemaVersion": spec["schemaVersion"], "scoring": {
            "formula": "Σ(分项适配分 × 分项权重)",
            "modeA": spec["modeA"]["weights"], "modeB": spec["modeB"]["weights"],
            "spo2": 0, "still": 0},
        "tieBreak": spec["tieBreak"], "routing": "综合分降序，第一名主推，第二名备选",
        "audioSpec": {"sampleRate": BASE.library_sample_rate,
                      "bitrateKbps": BASE.library_bitrate_kbps,
                      "voiceDuckingDb": BASE.voice_ducking_db},
        "feedbackFields": ["track_id", "primary_element", "energy_state", "six_qi", "feedback_level"],
    }
    # Per-tone response descriptions are for observation and audio selection only.
    payload["vitalWeights"] = {"modeA": spec["modeA"]["weights"],
                               "modeB": spec["modeB"]["weights"], "spo2": 0, "still": 0}
    payload["vitalSigns"] = [
        {"key":"hr", "zh":"心率", "unit":"次/分", "scoring":True},
        {"key":"rmssd", "zh":"HRV（RMSSD）", "unit":"ms", "scoring":True},
        {"key":"br", "zh":"呼吸率", "unit":"次/分", "scoring":True},
        {"key":"spo2", "zh":"血氧", "unit":"%", "scoring":False, "role":"安全提示"},
        {"key":"still", "zh":"静息度", "unit":"%", "scoring":False, "role":"质量辅助"},
    ]
    payload["lowWeightMetrics"] = []
    return payload


# -------------------------------------------------------------- sessions ----
@router.post("/api/sessions")
def create_session(body: CreateSessionIn) -> dict:
    if body.rememberBaseline and not (body.userId and body.userId.strip()):
        raise HTTPException(status_code=422, detail="保存个人基线需要 userId")
    s = manager.create(body.userName, body.demoMode, body.userId, body.rememberBaseline)
    return s.view()


@router.get("/api/sessions/{session_id}", response_model=SessionOut)
def get_session(session_id: str) -> dict:
    return _sess(session_id).view()


@router.post("/api/sessions/{session_id}/device")
def bind_device(session_id: str, body: BindDeviceIn) -> dict:
    s = _sess(session_id)
    if body.source == "ble":
        raise HTTPException(400, "Use /ble/connect")
    return _wrap(s.bind_device, body.deviceId, body.source)


@router.post("/api/sessions/{session_id}/ble/connect")
def ble_connect(session_id: str, body: BleConnectIn) -> dict:
    s = _sess(session_id)
    if s.state != "wait_device" and not s.real_band:
        raise HTTPException(409, "Session is not in BLE mode")
    if s.state == "report":
        raise HTTPException(409, "Session has ended")
    try:
        return receiver.start(s, body.fs, body.hrvUnit, body.characteristic, body.framing)
    except RuntimeError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.get("/api/sessions/{session_id}/ble/status")
def ble_status(session_id: str) -> dict:
    _sess(session_id)
    status = receiver.snapshot()
    return status if status.get("sessionId") == session_id else {"state": "idle"}


@router.get("/api/sessions/{session_id}/ble/waveform")
def ble_waveform(session_id: str) -> dict:
    """Raw ADC display only; never returns simulated or stale samples."""
    s = _sess(session_id)
    status = receiver.snapshot()
    if status.get("sessionId") != session_id or not status.get("receiving"):
        return {"fs": None, "samples": [], "at": None, "totalSamples": 0}
    return s.band_waveform()


@router.post("/api/sessions/{session_id}/ble/disconnect")
def ble_disconnect(session_id: str) -> dict:
    receiver.disconnect(_sess(session_id))
    return {"ok": True}


@router.post("/api/sessions/{session_id}/questionnaire/start")
def questionnaire_start(session_id: str) -> dict:
    s = _sess(session_id)
    return _wrap(s.start_questionnaire)


@router.post("/api/sessions/{session_id}/questionnaire")
def questionnaire_submit(session_id: str, body: QuestionnaireIn) -> dict:
    s = _sess(session_id)
    return _wrap(s.submit_questionnaire, body.answers, body.moodBefore, age=body.age, history=body.historicalBaseline, timezone_offset=body.timezoneOffsetMinutes)


@router.post("/api/sessions/{session_id}/frames")
def push_frame(session_id: str, body: FrameIn) -> dict:
    s = _sess(session_id)
    if s.real_band:
        raise HTTPException(409, "Use the bound BLE receiver")
    _wrap(s.add_frame, body.model_dump(exclude_none=True))
    return {"ok": True}


@router.post("/api/sessions/{session_id}/activity", response_model=ActivityOut)
def push_activity(session_id: str, body: ActivityIn) -> dict:
    """Estimate stillness from one complete window of acceleration or device counts."""
    s = _sess(session_id)
    if (body.acceleration is None) == (body.counts is None):
        raise HTTPException(status_code=422, detail="请提供 acceleration 或 counts 中的一项")
    try:
        if body.acceleration is not None:
            result = ACT.from_acceleration(body.acceleration, body.fs, body.threshold, body.epochSeconds)
        else:
            result = ACT.from_counts(body.counts, body.threshold)
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if result["usable"]:
        _wrap(s.add_frame, {"motion": result["motion"], "stillnessPct": result["stillnessPct"],
                            "src": "actigraphy", "timestamp": body.timestamp})
    s.activity_vitals = dict(result)
    return result


@router.get("/api/sessions/{session_id}/activity", response_model=ActivityOut | None)
def get_activity(session_id: str):
    return _sess(session_id).activity_vitals


@router.post("/api/sessions/{session_id}/device-data")
def push_device_data(session_id: str, body: DeviceDataIn) -> dict:
    s = _sess(session_id)
    if s.real_band:
        raise HTTPException(409, "Use the bound BLE receiver")
    if not s.device or s.device.get("deviceId") != body.deviceId:
        raise HTTPException(status_code=409, detail="设备编号与已绑定设备不一致")
    frame = body.model_dump(exclude_none=True)
    if body.rmssd is not None and body.rmssdUnit == "s":
        frame["rmssd"] = body.rmssd * 1000
    if body.br is not None and body.brUnit == "Hz":
        frame["br"] = body.br * 60
    if body.rr is not None and body.rrUnit == "s":
        frame["rr"] = [x * 1000 for x in body.rr]
    frame["src"] = "band"
    _wrap(s.add_frame, frame)
    return {"ok": True, "timestamp": body.timestamp}


# ------------------------------------------------------------------ ppg ----
@router.post("/api/sessions/{session_id}/ppg")
def push_ppg(session_id: str, body: PpgIn) -> dict:
    """原始 PPG 入口：采样点数组（批量）或设备一行 ADC,HR,HRV。"""
    s = _sess(session_id)
    if s.real_band:
        raise HTTPException(409, "Use the bound BLE receiver")
    if not body.samples and not body.line:
        raise HTTPException(status_code=400, detail="samples 与 line 至少给一个")
    return _wrap(s.add_ppg, body.samples, fs=body.fs, spo2=body.spo2, line=body.line)


@router.get("/api/sessions/{session_id}/vitals", response_model=VitalsOut)
def get_vitals(session_id: str) -> dict:
    """最近一次 PPG 判读 + 个人基线 + 实时紧绷度。"""
    s = _sess(session_id)
    return {
        "state": s.state,
        "vitals": s.vitals,
        "activity": s.activity_vitals,
        "phyBaseline": s.phy_baseline,
        "tension": s.tension,
        "tensionLive": s.live_tension(),
        "tensionTrend": list(s.tension_trend),
        "tensionTrendIntervalSeconds": 5,
        "frames": {"baseline": len(s.baseline_frames), "play": len(s.play_frames)},
    }


@router.post("/api/sessions/{session_id}/ppg/replay")
def replay_ppg(session_id: str, body: PpgReplayIn) -> dict:
    """合成一段指定心率/HRV 的 PPG 波形，逐秒喂进同一套算法（无手环时验收用）。

    逐秒喂是为了让"每秒一帧"的入账节奏与真实设备一致：缓冲满 8 秒后开始出帧，
    所以 30 秒回放约能落 20 多帧，正好够看一眼基线与实时紧绷度。
    """
    s = _sess(session_id)
    if s.real_band:
        raise HTTPException(409, "Replay is disabled in real BLE mode")
    total = max(8.0, min(180.0, float(body.seconds)))
    wave = P.synth(total, hr=body.hr, rmssd=body.rmssd, fs=body.fs, seed=body.seed)
    step = max(1, int(max(0.5, body.stepSeconds) * body.fs))
    last: dict | None = None
    usable_steps = 0
    for i in range(0, len(wave), step):
        last = s.add_ppg(wave[i:i + step], fs=body.fs, recording_source="ppg_replay")
        if last and last.get("usable"):
            usable_steps += 1
    return {
        "ok": bool(last and last.get("usable")),
        "vitals": last,
        "state": s.state,
        "usableSteps": usable_steps,
        "frames": {"baseline": len(s.baseline_frames), "play": len(s.play_frames)},
        "note": "" if s.state in ("baseline", "playing") else "当前不在采集/播放阶段，帧未入库，只做了算法判读",
    }


@router.post("/api/sessions/{session_id}/playback/start")
def playback_start(session_id: str) -> dict:
    s = _sess(session_id)
    return _wrap(s.start_playback)


@router.post("/api/sessions/{session_id}/mood/after")
def mood_after(session_id: str, body: MoodAfterIn) -> dict:
    s = _sess(session_id)
    return _wrap(s.submit_mood_after, body.mood)


@router.post("/api/sessions/{session_id}/feedback")
def session_feedback(session_id: str, body: FeedbackIn) -> dict:
    """听后 1 秒微反馈：回写 track_id / primary_element / energy_state / six_qi / feedback_level。"""
    s = _sess(session_id)
    view = _wrap(s.submit_feedback, body.level)
    manager.save(s)
    return view


@router.post("/api/sessions/{session_id}/bowl/next")
def bowl_next(session_id: str) -> dict:
    """切换下一首（试听态 / 播放态同一套服务端备选池），只回当前可播曲目。"""
    s = _sess(session_id)
    view = _wrap(s.next_bowl)
    manager.save(s)
    return {"state": view["state"], "track": _track_of(view), "transition": view.get("transition")}


@router.post("/api/sessions/{session_id}/bowl/reselect")
def bowl_reselect(session_id: str) -> dict:
    """反馈「不太贴合」后转场换曲：进入 transition 中间态，结束时切入新曲。"""
    s = _sess(session_id)
    view = _wrap(s.reselect_bowl)
    manager.save(s)
    return {"state": view["state"], "track": _track_of(view), "transition": view.get("transition")}


@router.get("/api/sessions/{session_id}/report")
def get_report(session_id: str) -> dict:
    s = _sess(session_id)
    s.settle()
    if s.report is None:
        raise HTTPException(status_code=409, detail="报告尚未生成（播放结束或提交体验后自评后生成）")
    return {"report": s.report}


def _recording_context(session_id: str):
    # Only server-generated IDs can be used, including files from earlier runs.
    if not re.fullmatch(r"[0-9a-f]{12}", session_id):
        raise HTTPException(404, "会话不存在")
    live = manager.get(session_id)
    snapshot = MG.SESS_DIR / f"{session_id}.json"
    folder = REC.directory(MG.SESS_DIR, session_id)
    if live is None and not snapshot.is_file() and not folder.is_dir():
        raise HTTPException(404, "会话记录不存在")
    return live, snapshot


def _historical_rows(snapshot: Path, kind: str):
    if not snapshot.is_file() or kind not in ("frames", "tension"):
        return None
    try:
        data = json.loads(snapshot.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise HTTPException(503, "无法读取会话快照") from exc
    return REC.snapshot_rows(data, kind)


@router.get("/api/sessions/{session_id}/recordings")
def recordings(session_id: str):
    """List available CSVs even after the service is restarted."""
    live, snapshot = _recording_context(session_id)
    with live._lock if live else nullcontext():
        records = []
        for kind, (filename, _) in REC.FILES.items():
            target = REC.path(MG.SESS_DIR, session_id, kind)
            fallback = not target.is_file() and bool(_historical_rows(snapshot, kind))
            available = target.is_file() or fallback
            records.append({"kind": kind, "file": filename, "available": available,
                            "bytes": target.stat().st_size if target.is_file() else None,
                            "historicalSnapshot": fallback,
                            "url": f"/api/sessions/{session_id}/recordings/{kind}" if available else None})
        return {"sessionId": session_id, "recordings": records,
                "error": live.recording_error if live else None}


@router.get("/api/sessions/{session_id}/recordings/{kind}")
def download_recording(session_id: str, kind: str):
    if kind not in REC.FILES:
        raise HTTPException(404, "记录类型不存在")
    live, snapshot = _recording_context(session_id)
    with live._lock if live else nullcontext():
        target = REC.path(MG.SESS_DIR, session_id, kind)
        if target.is_file():
            # Read under the session lock so active writes cannot split the last row.
            content = b"\xef\xbb\xbf" + target.read_bytes()
        else:
            rows = _historical_rows(snapshot, kind)
            if not rows:
                raise HTTPException(404, "该会话没有此类记录")
            content = REC.csv_bytes(kind, rows)
    return Response(content=content, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{session_id}_{REC.FILES[kind][0]}"'})


# ----------------------------------------------------------------- audio ----
# ----------------------------------------------------------------- guide ----
@router.get("/api/guide")
def guide_catalog() -> dict:
    """引导词总览：每个阶段几套、文稿是否齐、音频是否落地。"""
    cat = A.voice_catalog()
    return {**cat, "order": list(A.VOICE_STAGES), "labels": A.STAGE_LABELS}


@router.get("/api/guide/template.csv", include_in_schema=False)
def guide_template():
    """下载引导词导入模板（发给健康学院按表填）。"""
    if not TEMPLATE_CSV.is_file():
        raise HTTPException(status_code=404, detail="模板文件缺失")
    return FileResponse(TEMPLATE_CSV, media_type="text/csv; charset=utf-8",
                        filename="引导词导入模板.csv")


@router.get("/api/guide/{stage}")
def guide_stage(stage: str) -> dict:
    """单个阶段的全部引导词（含文稿），供前端做字幕与后台审词。"""
    key = "" if stage in ("generic", "all") else stage
    if key and key not in A.VOICE_STAGES:
        raise HTTPException(status_code=404, detail=f"未知阶段 {stage}，可选 {A.VOICE_STAGES}")
    sets = A.voice_sets(key)
    return {
        "stage": key,
        "stageZh": A.STAGE_LABELS.get(key, key),
        "count": len(sets),
        "sets": [
            {
                "id": i["id"],
                "title": i.get("title"),
                "setNo": i.get("setNo"),
                "text": i.get("text"),
                "fileUrl": f"/api/audio/{i['id']}/file",
            }
            for i in sets
        ],
    }


@router.get("/api/audio/trial")
def audio_trial(session: str | None = None) -> dict:
    """试听态与播放态同口径：带会话时只回当前一首；不带会话时为素材目录。"""
    if session:
        s = _sess(session)
        return s.trial_view()
    items = A.list_audio("bowl", True)[:8]
    return {
        "items": [
            {
                "id": i["id"],
                "title": i["title"],
                "tone": i.get("tone"),
                "timbre": i.get("timbre"),
                "fileUrl": f"/api/audio/{i['id']}/file",
            }
            for i in items
        ]
    }


@router.get("/api/audio/{audio_id}/file")
def audio_file(audio_id: str):
    item = A.get_audio(audio_id)
    if item is None:
        raise HTTPException(status_code=404, detail=f"音频 {audio_id} 不存在")
    root = A.UPLOAD_DIR.resolve()
    path = A.audio_path(item).resolve()
    try:
        path.relative_to(root)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="非法的音频路径") from exc
    if not path.is_file():
        raise HTTPException(status_code=404, detail="音频文件缺失")
    media = _media_type(path)
    return FileResponse(path, media_type=media)


# ------------------------------------------------------------- bowl audio ----
def _media_type(path: Path) -> str:
    return {
        ".mp3": "audio/mpeg",
        ".wav": "audio/wav",
        ".m4a": "audio/mp4",
        ".ogg": "audio/ogg",
        ".flac": "audio/flac",
    }.get(path.suffix.lower(), "application/octet-stream")


def _range_response(path: Path, request: Request, media: str, headers: dict | None = None):
    """带 Range 的文件响应：<audio> 拖动进度与长时间循环都要它。"""
    size = path.stat().st_size
    base_headers = {"Accept-Ranges": "bytes", **(headers or {})}
    raw = request.headers.get("range") or ""
    if not raw.startswith("bytes=") or size <= 0:
        return FileResponse(path, media_type=media, headers=base_headers)
    spec = raw[len("bytes="):].split(",")[0].strip()
    left, _, right = spec.partition("-")
    try:
        if left == "":                       # bytes=-N 末尾 N 字节
            length = min(int(right), size)
            start = size - length
            end = size - 1
        else:
            start = int(left)
            end = int(right) if right else size - 1
    except ValueError:
        return Response(status_code=416, headers={"Content-Range": f"bytes */{size}"})
    end = min(end, size - 1)
    if start < 0 or start > end or start >= size:
        return Response(status_code=416, headers={"Content-Range": f"bytes */{size}"})
    length = end - start + 1
    with path.open("rb") as fh:
        fh.seek(start)
        chunk = fh.read(length)
    return Response(
        content=chunk,
        status_code=206,
        media_type=media,
        headers={
            **base_headers,
            "Content-Range": f"bytes {start}-{end}/{size}",
            "Content-Length": str(len(chunk)),
        },
    )


@router.get("/api/bowl/catalog")
def bowl_catalog(seconds: float | None = None) -> dict:
    """五个音各一条可播条目（真实录音优先，缺失则给模拟音）。"""
    return B.catalog(seconds or B.DEFAULT_SECONDS)


@router.get("/api/bowl/audio/{track_id}")
def bowl_audio_file(track_id: str, request: Request, seconds: float | None = None):
    """颂钵音频的唯一播放入口：mock-<tone> 走合成音，库内 id 走真实文件。"""
    if not str(track_id).startswith("mock-"):
        item = A.get_audio(track_id)
        if item is not None:
            path = A.audio_path(item).resolve()
            try:
                path.relative_to(A.UPLOAD_DIR.resolve())
            except ValueError as exc:
                raise HTTPException(status_code=400, detail="非法的音频路径") from exc
            if path.is_file():
                return _range_response(path, request, _media_type(path))
        raise HTTPException(status_code=404, detail=f"颂钵音频 {track_id} 不存在")
    try:
        path = B.mock_file(track_id, seconds or B.DEFAULT_SECONDS)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=f"未知的五音 {track_id}") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _range_response(
        path, request, "audio/wav",
        headers={"Cache-Control": "public, max-age=86400",
                 "X-Bowl-Provider": "mock"},
    )


# ----------------------------------------------------------------- admin ----
@router.get("/api/admin/audio")
def admin_audio() -> dict:
    items = A.load_library()["items"]
    for i in items:
        i["fileUrl"] = f"/api/audio/{i['id']}/file"
    return {"items": items, "count": len(items)}


@router.post("/api/admin/audio")
async def admin_upload(
    file: UploadFile = File(...),
    role: str = Form("bowl"),
    trackTier: str | None = Form(None),
    title: str | None = Form(None),
    audioId: str | None = Form(None),
    tone: str | None = Form(None),
    timbre: str | None = Form(None),
    scene: str | None = Form(None),
    stage: str | None = Form(None),
    text: str | None = Form(None),
    setNo: int | None = Form(None),
    source: str = Form("upload"),
    category: str | None = Form(None),
    scenes: str | None = Form(None, description="多场景标签，逗号分隔，如 explore,relax"),
    material: str | None = Form(None),
    applicableState: str | None = Form(None),
    matchRule: str | None = Form(None),
    timbreNote: str | None = Form(None),
    pitchHz: float | None = Form(None),
    lufs: float | None = Form(None),
    wuxingElement: str | None = Form(None),
    referenceNote: str | None = Form(None),
    strikeCount: int | None = Form(None),
    relPath: str | None = Form(None),
) -> dict:
    if role not in A.ROLES:
        raise HTTPException(status_code=400, detail=f"role 必须是 {A.ROLES} 之一")
    ext = Path(file.filename or "").suffix.lower()
    if ext not in A.ALLOWED_EXT:
        raise HTTPException(status_code=400, detail=f"不支持的音频格式 {ext}，允许 {A.ALLOWED_EXT}")
    A._ensure()
    tmp = A.UPLOAD_DIR / f"_incoming_{uuid.uuid4().hex}{ext}"
    try:
        with tmp.open("wb") as fh:
            shutil.copyfileobj(file.file, fh)
        size_mb = tmp.stat().st_size / 1024 / 1024
        if size_mb > BASE.max_upload_mb:
            raise HTTPException(status_code=413, detail=f"文件超过 {BASE.max_upload_mb} MB 上限")
        duration = None
        try:
            import soundfile as sf  # noqa: WPS433

            duration = float(sf.info(str(tmp)).duration)
        except Exception:
            duration = None
        item = A.add_audio(
            tmp,
            role=role,
            track_tier=trackTier,
            title=title,
            audio_id=audioId,
            tone=tone or None,
            timbre=timbre or None,
            scene=scene or None,
            scenes=_scene_list(scenes),
            category=category or None,
            material=material or None,
            applicable_state=applicableState or None,
            match_rule=matchRule or None,
            timbre_note=timbreNote or None,
            pitch_hz=pitchHz,
            lufs=lufs,
            wuxing_element=wuxingElement or None,
            reference_note=referenceNote or None,
            strike_count=strikeCount,
            rel_path=relPath or None,
            stage=stage or None,
            source=source,
            duration=duration,
            text=text or None,
            set_no=setNo,
        )
        item["fileUrl"] = f"/api/audio/{item['id']}/file"
        return item
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        if tmp.is_file():
            tmp.unlink()


@router.post("/api/admin/audio/import")
async def admin_import(
    table: UploadFile = File(..., description="引导词表（.csv / .xlsx）"),
    files: list[UploadFile] | None = File(default=None, description="音频文件，可多选"),
    defaultRole: str = Form("voice"),
    dryRun: bool = Form(False),
) -> dict:
    """表格 + 音频文件批量导入。

    一次请求搞定「一张表 + 一堆素材」：表里 file 列写文件名，与上传的音频按
    文件名（不区分大小写）配对。dryRun=true 只预检不落库，用于导入前核对。
    """
    if defaultRole not in A.ROLES:
        raise HTTPException(status_code=400, detail=f"defaultRole 必须是 {A.ROLES} 之一")
    try:
        raw = G.read_table(await table.read(), table.filename or "")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not raw:
        raise HTTPException(status_code=400, detail="表格没有数据行")

    records, bad = G.plan_import(raw, defaultRole)
    tmpdir = Path(tempfile.mkdtemp(prefix="songbo-import-"))
    filemap: dict[str, Path] = {}
    try:
        for f in files or []:
            name = Path(f.filename or "").name
            if not name:
                continue
            dst = tmpdir / name
            with dst.open("wb") as fh:
                shutil.copyfileobj(f.file, fh)
            if dst.stat().st_size / 1024 / 1024 > BASE.max_upload_mb:
                bad.append({"row": 0, "reason": f"{name} 超过 {BASE.max_upload_mb} MB 上限"})
                continue
            filemap[name.lower()] = dst

        if dryRun:
            missing = [{"row": r["row"], "reason": f"未提供音频文件「{r['file']}」"}
                       for r in records if r["file"].lower() not in filemap]
            return {
                "dryRun": True, "rows": len(raw), "readyCount": len(records) - len(missing),
                "addedCount": 0, "errorCount": len(bad) + len(missing),
                "ready": [{k: r[k] for k in ("row", "audio_id", "role", "stage", "set_no", "title")}
                          for r in records],
                "added": [], "errors": bad + missing,
            }

        result = G.commit_import(records, filemap)
        result["errors"] = bad + result["errors"]
        result["errorCount"] = len(result["errors"])
        result["dryRun"] = False
        result["rows"] = len(raw)
        return result
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


@router.post("/api/admin/audio/import-dir")
def admin_import_dir(body: ImportDirIn) -> dict:
    """本地素材目录导入：素材已在硬盘上时用它，免去逐条上传。

    不填 table 时只回目录里的音频清单，方便照着手工建表。
    """
    if body.defaultRole not in A.ROLES:
        raise HTTPException(status_code=400, detail=f"defaultRole 必须是 {A.ROLES} 之一")
    base = Path(body.dir).expanduser()
    if not base.is_dir():
        raise HTTPException(status_code=404, detail=f"目录不存在：{base}")

    filemap: dict[str, Path] = {}
    for p in sorted(base.iterdir()):
        if p.is_file() and p.suffix.lower() in A.ALLOWED_EXT:
            filemap[p.name.lower()] = p

    if not body.table:
        return {
            "dir": str(base), "audioCount": len(filemap),
            "files": [{"name": p.name, "sizeMb": round(p.stat().st_size / 1024 / 1024, 1)}
                      for p in filemap.values()],
            "hint": "按上面文件名填表（file 列），再带 table 参数调用本接口",
        }

    tpath = (base / Path(body.table).name).resolve()
    try:
        tpath.relative_to(base.resolve())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="表格必须放在该目录内") from exc
    if not tpath.is_file():
        raise HTTPException(status_code=404, detail=f"表格不存在：{tpath.name}")
    try:
        raw = G.read_table(tpath.read_bytes(), tpath.name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    records, bad = G.plan_import(raw, body.defaultRole)
    if body.dryRun:
        missing = [{"row": r["row"], "reason": f"目录内没有「{r['file']}」"}
                   for r in records if r["file"].lower() not in filemap]
        return {
            "dryRun": True, "rows": len(raw), "readyCount": len(records) - len(missing),
            "addedCount": 0, "errorCount": len(bad) + len(missing),
            "ready": [{k: r[k] for k in ("row", "audio_id", "role", "stage", "set_no", "title")}
                      for r in records],
            "added": [], "errors": bad + missing,
        }
    result = G.commit_import(records, filemap)
    result["errors"] = bad + result["errors"]
    result["errorCount"] = len(result["errors"])
    result["dryRun"] = False
    result["rows"] = len(raw)
    return result


@router.patch("/api/admin/audio/{audio_id}")
def admin_patch(audio_id: str, body: AudioPatchIn) -> dict:
    item = A.get_audio(audio_id)
    if item is None:
        raise HTTPException(status_code=404, detail="音频不存在")
    data = body.model_dump(exclude_none=True)
    allowed = {"trackTier", "enabled", "title", "tone", "timbre", "scene", "stage", "text", "setNo",
               "category", "scenes", "material", "applicableState", "matchRule",
               "timbreNote", "pitchHz", "lufs", "wuxingElement", "referenceNote",
               "strikeCount", "relPath"}
    if data.get("trackTier") and data["trackTier"] not in ("main", "low_stim", "deep_tail", "fade_out"):
        raise HTTPException(status_code=400, detail="无效的 trackTier")
    for k, v in data.items():
        if k not in allowed:
            raise HTTPException(status_code=400, detail=f"不允许修改字段 {k}")
    if data.get("stage") and item.get("role") == "voice" and data["stage"] not in A.VOICE_STAGES:
        raise HTTPException(status_code=400, detail=f"stage 必须是 {A.VOICE_STAGES} 之一")
    if data.get("scenes"):
        bad = [s for s in data["scenes"] if s not in A.SCENES]
        if bad:
            raise HTTPException(status_code=400, detail=f"scene_tag {bad} 无效，可选 {A.SCENES}")
        data["scene"] = data["scenes"][0]
    lib = A.load_library()
    for i in lib["items"]:
        if i["id"] == audio_id:
            i.update(data)
            A.save_library(lib)
            i["fileUrl"] = f"/api/audio/{i['id']}/file"
            return i
    raise HTTPException(status_code=404, detail="音频不存在")


@router.delete("/api/admin/audio/{audio_id}")
def admin_delete(audio_id: str) -> dict:
    ok = A.remove_audio(audio_id)
    if not ok:
        raise HTTPException(status_code=404, detail="音频不存在")
    return {"ok": True}
