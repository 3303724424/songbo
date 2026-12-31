"""Single service for the existing mini program and the ccy algorithm."""
import json
import mimetypes
import os
from pathlib import Path
import secrets
import sys
from threading import RLock
import time

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response

# Reuse login, storage, the hardware transport and report rendering as packages.
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.append(str(ROOT))

from backend_heart.backend.app.auth import WechatLoginRequest, exchange, issue_token, user_from_authorization
from backend_heart.backend.app.datasource import FrameHub
from backend_heart.backend.app.emotion import load_catalog
from backend_heart.backend.app.ppg_adapter import PPGPacket, device_status, to_frame
from backend_heart.backend.app.records_db import create_records_repository
from backend_heart.backend.app.report_word import ReportExportError, render_report

from .api.routes import bowl_audio_file
from .core.wuyin import TONES
from .services.manager import manager
from .services.mini_experience import MiniExperience, PlaybackAction, StartExperience, questionnaire_plan, score_answers
from .services.session import SessionError

SUPPORT_ROOT = ROOT / "backend_heart"
VOICE_ROOT = SUPPORT_ROOT / "backend" / "app" / "data" / "five_tone_audio"
VOICE_PREFIXES = {"morning": "guide_01", "moon": "guide_02", "fire": "guide_03"}
TONE_FILES = {Path(tone["file"]).stem: tone["file"] for tone in TONES.values()}
COMPANION_ROOTS = {"nature": SUPPORT_ROOT / "自然", "story": SUPPORT_ROOT / "故事"}


def companion_files(kind: str) -> list[Path]:
    folder = COMPANION_ROOTS.get(kind)
    if folder is None:
        raise HTTPException(404, "未知背景类型")
    return sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in (".mp3", ".wav", ".m4a")) if folder.is_dir() else []


def checked_payload(payload: dict, label: str) -> None:
    if len(json.dumps(payload, ensure_ascii=False)) > 2_000_000:
        raise HTTPException(413, f"{label}数据过大")


def create_app(session_manager=manager, records=None, clock=time.time) -> FastAPI:
    app = FastAPI(title="钵语知心 · ccy 小程序服务")
    records = records if records is not None else create_records_repository()
    sessions: dict[str, MiniExperience] = {}
    hub = FrameHub()
    lock = RLock()
    real_id = None
    real_last_seen = 0.0

    @app.exception_handler(SessionError)
    async def session_error(_request, error: SessionError):
        return JSONResponse({"detail": str(error)}, status_code=error.code)

    def get(session_id: str) -> MiniExperience:
        nonlocal real_last_seen
        with lock:
            session = sessions.get(session_id)
            if session is None:
                raise HTTPException(404, "体验会话不存在")
            if session_id == real_id:
                real_last_seen = clock()
            return session

    @app.get("/api/health")
    def health():
        return {"status": "ok", "algorithm": "ccy", "algorithmVersion": "4.1.0"}

    @app.post("/api/questionnaire-plan")
    def plan(answers: dict[str, str]):
        return questionnaire_plan(score_answers(answers, clock()))

    @app.post("/api/sessions")
    def create_session(body: StartExperience):
        nonlocal real_id, real_last_seen
        now = clock()
        with lock:
            if body.dataMode == "real_device":
                if not device_status(hub)["signalUsable"]:
                    raise HTTPException(409, "尚未收到可用手环数据")
                if real_id and now - real_last_seen < 60:
                    previous = sessions[real_id]
                    if not previous.closed and previous.session.state != "report":
                        raise HTTPException(409, "手环正在用于另一次体验")
            experience = MiniExperience.create(session_manager, body, now)
            sessions[experience.session.id] = experience
            if body.dataMode == "real_device":
                real_id, real_last_seen = experience.session.id, now
        return experience.view(now)

    @app.post("/api/sessions/{session_id}/start")
    def start_session(session_id: str):
        return get(session_id).start(clock())

    @app.get("/api/sessions/{session_id}")
    def session_status(session_id: str):
        return get(session_id).view(clock())

    @app.post("/api/sessions/{session_id}/intervention")
    def control(session_id: str, body: PlaybackAction):
        return get(session_id).action(body, clock())

    @app.post("/api/sessions/{session_id}/self-report")
    def feedback(session_id: str, body: dict):
        experience = get(session_id)
        now = clock()
        if body.get("discomfort"):
            level = "relaxed" if body.get("comfort") == 8 else "calm"
            experience.session.submit_feedback(level, experience.finished_at or now)
            session_manager.save(experience.session)
        return experience.view(now)

    @app.post("/api/sessions/{session_id}/close")
    def close(session_id: str):
        experience = get(session_id)
        now = clock()
        with experience.session._lock:
            experience.finish(now)
            experience.closed = True
            return experience.view(now)

    @app.get("/api/devices/ppg")
    def ppg_status():
        return device_status(hub)

    @app.post("/api/ppg/realtime")
    def ingest(packet: PPGPacket, request: Request):
        token = os.environ.get("SONGBO_PPG_TOKEN", "")
        if token and not secrets.compare_digest(request.headers.get("X-Token", ""), token):
            raise HTTPException(401, "硬件接入令牌不正确")
        if not token and (not request.client or request.client.host not in ("127.0.0.1", "::1", "testclient")):
            raise HTTPException(403, "远程采集端需配置 SONGBO_PPG_TOKEN")
        try:
            frame = to_frame(packet)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        accepted = hub.push(frame, time.monotonic())
        status = device_status(hub)
        with lock:
            active = sessions.get(real_id)
            if accepted and status["signalUsable"] and active and clock() - real_last_seen < 60:
                active.ingest({"hr": frame.heartRateBpm, "rmssd": frame.hrvRmssd, "spo2": frame.spo2,
                               "quality": frame.signalQuality, "src": "ppg"}, clock())
        return {"accepted": accepted, **status}

    @app.post("/api/auth/wechat")
    async def login(body: WechatLoginRequest):
        user = await exchange(body.code, body.deviceId)
        return {**user, "nickname": body.nickname or "钵语用户", "token": issue_token(user["userId"])}

    @app.get("/api/records")
    def list_records(authorization: str | None = Header(default=None)):
        return {"items": records.list(user_from_authorization(authorization))}

    @app.post("/api/records")
    def save_record(body: dict, authorization: str | None = Header(default=None)):
        user_id = user_from_authorization(authorization)
        checked_payload(body, "记录")
        record_id, at = body.get("id"), body.get("at")
        if not isinstance(record_id, str) or not 1 <= len(record_id) <= 128:
            raise HTTPException(422, "记录 ID 不正确")
        if type(at) is not int or at <= 0:
            raise HTTPException(422, "记录时间不正确")
        return records.save(user_id, body)

    @app.post("/api/reports/pdf")
    def pdf(body: dict):
        checked_payload(body, "报告")
        if any(not isinstance(body.get(key, []), list) for key in ("timeline", "heartRateTimeline")):
            raise HTTPException(422, "报告曲线数据不正确")
        try:
            content = render_report(body)
        except ReportExportError as error:
            raise HTTPException(503, str(error)) from error
        return Response(content, media_type="application/pdf",
                        headers={"Content-Disposition": 'attachment; filename="songbo-experience-report.pdf"'})

    @app.get("/api/five-tone/{track_id}/file")
    def original_audio(track_id: str):
        name = TONE_FILES.get(track_id)
        if not name or not (VOICE_ROOT / name).is_file():
            raise HTTPException(404, "声音文件不存在")
        return FileResponse(VOICE_ROOT / name, media_type="audio/mpeg")

    @app.get("/api/audio/{audio_id}/mobile")
    def audio(audio_id: str, request: Request):
        if audio_id.startswith("ccy-"):
            return bowl_audio_file(audio_id.removeprefix("ccy-"), request)
        if audio_id in TONE_FILES:
            return original_audio(audio_id)
        catalog = load_catalog()
        item = catalog.items.get(audio_id)
        if item is None:
            raise HTTPException(404, "声音文件不存在")
        root = Path(catalog.audio_root).resolve()
        path = (root / item.folder / item.file).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise HTTPException(404, "声音文件不存在")
        return FileResponse(path)

    @app.get("/api/audio/guide")
    @app.get("/api/audio/guide/{guide_id}")
    def guide(guide_id: str = "morning"):
        if guide_id == "random":
            guide_id = secrets.choice(tuple(VOICE_PREFIXES))
        prefix = VOICE_PREFIXES.get(guide_id)
        path = next(iter(sorted(VOICE_ROOT.glob(f"{prefix}*.mp3"))), None) if prefix else None
        if path is None:
            raise HTTPException(404, "未找到开场引导音频")
        return FileResponse(path, media_type="audio/mpeg")

    @app.get("/api/companion/{kind}")
    def companions(kind: str):
        return {"kind": kind, "items": [
            {"id": f"{kind}-{index}", "index": index, "title": path.stem, "sizeBytes": path.stat().st_size}
            for index, path in enumerate(companion_files(kind))
        ]}

    @app.get("/api/companion/{kind}/{index}/file")
    def companion(kind: str, index: int):
        files = companion_files(kind)
        if not 0 <= index < len(files):
            raise HTTPException(404, "背景音频不存在")
        return FileResponse(files[index], media_type=mimetypes.guess_type(files[index].name)[0])

    return app


app = create_app()
