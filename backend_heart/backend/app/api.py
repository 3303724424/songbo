"""FastAPI 应用：REST + WebSocket + 观测面板。

- ``/``              观测面板（app/static/index.html），没有前端构建步骤
- ``/docs``          交互式 API 文档
- ``/ws/sessions/id``给 C 组的实时状态推送
- ``POST /api/frames``给 A 组的统一数据流入口
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import mimetypes
import os
import time
import io
import wave
import array
import sys
import random
from collections import Counter
from pathlib import Path

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect, Request, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import ALGORITHM_VERSION, __version__
from .audio_cache import normalized_path
from .auth import WechatLoginRequest
from .auth import exchange as exchange_wechat_code
from .auth import issue_token, user_from_authorization
from .records_db import RecordRepository, create_records_repository
from .config import DEFAULT, DEMO
from .emotion import (
    EMOTION_LABEL_ORDER,
    contraindications,
    disclaimer,
    load_catalog,
    load_rules,
    recommend,
    validate_rules,
)
from .manager import SessionManager
from .five_tone import score as score_five_tone, TONE_NAMES
from .report_word import ReportExportError, render_report
from .scenarios import listing
from .schemas import (
    BaselineSelfReportRequest,
    FrameAccepted,
    InterventionRequest,
    SelfReportRequest,
    SessionCreateRequest,
    SessionView,
    TickRequest,
    VitalFrame,
)
from .session import SessionError
from .ppg_adapter import PPGPacket, to_frame, device_status

TICK_SECONDS = 1.0

# 观测面板静态资源目录（纯静态，无构建步骤）
STATIC_DIR = Path(__file__).resolve().parent / "static"
INDEX_FILE = STATIC_DIR / "index.html"
CALIBRATION_FILE = Path(__file__).resolve().parent / "data" / "heart_rate_calibration.json"
# 颂钵播放前的人声引导。放在 backend_heart/ 根目录，不进颂钵素材库：
# 它不属于任何情绪分类，也不参与推荐打分。
VOICE_GUIDE_FILE = Path(__file__).resolve().parents[2] / "人声引导.mp3"
# 可与颂钵同时播放的背景素材；仅通过下方受控接口暴露，不直接挂载目录。
COMPANION_ROOTS = {
    "story": Path(__file__).resolve().parents[2] / "故事",
    "nature": Path(__file__).resolve().parents[2] / "自然",
}

# 面板页面禁止缓存，避免改了前端还要手动强刷
_NO_STORE = {"Cache-Control": "no-store, no-cache, must-revalidate", "Pragma": "no-cache"}


def _label_rank(key: str) -> int:
    return EMOTION_LABEL_ORDER.index(key) if key in EMOTION_LABEL_ORDER else len(EMOTION_LABEL_ORDER)


def _missing_audio_files(catalog) -> list[str]:
    """catalog 里登记了、但磁盘上找不到的音频编号。

    启动时算一次。这个数字非 0 时，前端点播放一定没声音——
    而且是"数据问题"，不是播放器问题，排查方向完全不同。
    """
    root = Path(catalog.audio_root)
    missing: list[str] = []
    for item in catalog.items.values():
        if not (root / item.folder / item.file).is_file():
            missing.append(item.id)
    return missing


def _http_error(exc: SessionError) -> HTTPException:
    message = str(exc)
    if "不存在" in message:
        code = 404
    elif "不允许" in message or "已开始" in message:
        code = 409
    else:
        code = 400
    return HTTPException(status_code=code, detail=message)


def _api_index() -> dict:
    return {
        "service": "颂钵 B 组 算法与后台服务",
        "version": __version__,
        "algorithmVersion": ALGORITHM_VERSION,
        "panel": "/",
        "docs": "/docs",
        "health": "/api/health",
        "scenarios": "/api/scenarios",
        "settings": "/api/settings",
        "heartRateCalibration": "/api/heart-rate/calibration",
        "emotionLabels": "/api/emotion/labels",
        "audioCatalog": "/api/audio/catalog",
        "audioFile": "/api/audio/{audioId}/file",
        "wechatLogin": "POST /api/auth/wechat",
        "createSession": "POST /api/sessions",
        "listSessions": "/api/sessions",
        "sessionEmotion": "/api/sessions/{id}/emotion",
        "sessionRecommendation": "/api/sessions/{id}/recommendation",
        "sessionOutcome": "/api/sessions/{id}/outcome",
        "outcomes": "/api/outcomes?verdict=no_clear_change&followUp=true",
        "frameInlet": "POST /api/frames",
        "frameBatch": "POST /api/frames/batch",
        "source": "/api/source",
        "websocket": "/ws/sessions/{sessionId}",
        "note": "仅用于放松辅助演示，不做医疗诊断，不承诺疗效。",
    }


def create_app(manager: SessionManager | None = None, log_dir: Path | str | None = None,
               records_repository: RecordRepository | None = None) -> FastAPI:
    manager = manager or SessionManager(log_dir)
    records_repository = records_repository or create_records_repository()
    # 启动即自检规则表与音频清单：编号写错、淡出超时这类问题不该等到演示现场才发现。
    catalog = load_catalog()
    rules = load_rules()
    rule_problems = validate_rules(rules, catalog)
    # 素材缺失只在启动时扫一次；不能每次 health 都遍历 247 个真实文件。
    missing_audio = _missing_audio_files(catalog)

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI):
        """统一时钟：每秒推进一次所有活动会话（生产节奏，与真实雷达帧率对齐）。"""

        async def loop() -> None:
            while True:
                await asyncio.sleep(TICK_SECONDS)
                manager.tick_all(TICK_SECONDS)

        task = asyncio.create_task(loop())
        app.state.ticker = task
        try:
            yield
        finally:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

    app = FastAPI(
        title="颂钵 B 组 算法与后台服务",
        version=__version__,
        lifespan=lifespan,
        description=(
            "状态判定引擎 + 会话服务 + 会话日志。仅用于放松辅助演示，不做医疗诊断，不承诺疗效。"
        ),
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.state.manager = manager
    app.state.records_repository = records_repository
    app.state.ticker = None

    if STATIC_DIR.is_dir():
        app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    # ------------------------------------------------------------------ 首页 ----
    @app.get("/", include_in_schema=False)
    def index():
        """观测面板；静态文件缺失时降级为接口导航（不至于 404）。"""
        if INDEX_FILE.is_file():
            return FileResponse(INDEX_FILE, media_type="text/html; charset=utf-8", headers=_NO_STORE)
        return _api_index()

    @app.get("/api", include_in_schema=False)
    def api_index() -> dict:
        return _api_index()

    # ---------------------------------------------------------------- 基础信息 ----
    @app.get("/api/health")
    def health() -> dict:
        return {
            "status": "ok",
            "version": __version__,
            "algorithmVersion": ALGORITHM_VERSION,
            "rulesVersion": rules.rules_version,
            "catalogVersion": catalog.catalog_version,
            "ruleProblems": rule_problems,
            # 进程号：用 netstat 查到的 PID 可以和这里对上，
            # 一眼判断"8005 上跑的到底是不是我刚起的那个"。
            "processId": os.getpid(),
            "sessions": len(manager.sessions),
            "live": len(list(manager.live())),
            "source": manager.hub.status(),
            # 素材文件缺失数。点了播放没声音时，先看这个数：
            # 非 0 说明 catalog 里登记的路径在磁盘上找不到，
            # 是数据问题，不是播放器问题。启动时扫一次，不逐次请求扫盘。
            "audioFilesMissing": len(missing_audio),
            "audioFilesMissingIds": missing_audio[:10],
            "audioAssetRoot": catalog.audio_root,
        }

    @app.get("/api/scenarios")
    def scenarios() -> dict:
        return {"items": listing()}

    @app.post("/api/questionnaire-plan")
    def questionnaire_plan(answers: dict) -> dict:
        if all(f"Q{i}" in answers for i in range(1, 9)):
            try:
                plan = score_five_tone(answers)
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from exc
            return {**plan, "audioId": plan["trackId"], "title": plan["trackTitle"], "source": "questionnaire_v3_1"}
        # 产品偏好规则，不把问卷结果作为生理测量值。
        goal = answers.get('goal')
        band = 'theta' if goal == '准备入睡' else 'alpha'
        if answers.get('event') == '压力事务':
            band = 'alpha'
        items = [a for a in load_catalog().items.values()
                 if a.beat_band == band and '颂钵' in a.title
                 and (Path(load_catalog().audio_root) / a.folder / a.file).is_file()]
        if not items:
            raise HTTPException(503, '所选拍频区间暂无音频')
        items.sort(key=lambda a: (-a.duration_seconds, a.id))
        chosen = items[0]
        return {'audioId': chosen.id, 'title': chosen.title, 'beatBand': band, 'source': 'questionnaire'}

    @app.get("/api/five-tone/{track_id}/file")
    def five_tone_audio(track_id: str) -> FileResponse:
        if track_id not in TONE_NAMES:
            raise HTTPException(404, "五音曲目不存在")
        path = Path(__file__).resolve().parent / "data" / "five_tone_audio" / f"{track_id}.mp3"
        if not path.is_file():
            raise HTTPException(503, "五音音频尚未安装")
        return FileResponse(path, media_type="audio/mpeg", filename=path.name)

    @app.post("/api/auth/wechat")
    async def wechat_login(req: WechatLoginRequest) -> dict:
        """小程序登录：前端 wx.login 拿 code，后端换取用户标识。

        未配置小程序密钥时返回 ``mode=dev`` 的本地标识，方便联调；
        配置后走微信官方 jscode2session。
        """
        result = await exchange_wechat_code(req.code, req.deviceId)
        return {**result, "nickname": req.nickname or "钵语用户", "token": issue_token(result["userId"])}

    @app.get("/api/records")
    def list_records(authorization: str | None = Header(default=None)) -> dict:
        user_id = user_from_authorization(authorization)
        return {"items": records_repository.list(user_id)}

    @app.post("/api/records")
    def save_record(record: dict, authorization: str | None = Header(default=None)) -> dict:
        user_id = user_from_authorization(authorization)
        record_id = record.get("id")
        occurred_at = record.get("at")
        if not isinstance(record_id, str) or not record_id or len(record_id) > 128:
            raise HTTPException(status_code=422, detail="记录 ID 不正确")
        if isinstance(occurred_at, bool) or not isinstance(occurred_at, int) or occurred_at <= 0:
            raise HTTPException(status_code=422, detail="记录时间不正确")
        if len(json.dumps(record, ensure_ascii=False)) > 2_000_000:
            raise HTTPException(status_code=413, detail="记录过大")
        return records_repository.save(user_id, record)

    @app.post("/api/reports/pdf")
    def download_experience_report(record: dict) -> Response:
        if len(json.dumps(record, ensure_ascii=False)) > 2_000_000:
            raise HTTPException(413, "报告数据过大")
        if not isinstance(record.get("heartRateTimeline", []), list) or not isinstance(record.get("timeline", []), list):
            raise HTTPException(422, "报告曲线数据不正确")
        try:
            pdf = render_report(record)
        except ReportExportError as error:
            raise HTTPException(503, str(error)) from error
        return Response(pdf, media_type="application/pdf",
            headers={"Content-Disposition": 'attachment; filename="songbo-experience-report.pdf"'})

    @app.get("/api/settings")
    def settings() -> dict:
        return {"default": DEFAULT.to_dict(), "demo": DEMO.to_dict(), "tickSeconds": TICK_SECONDS}

    @app.get("/api/heart-rate/calibration")
    def heart_rate_calibration() -> dict:
        """返回两份真实数据得出的心率分位数与三分类阈值。"""
        return json.loads(CALIBRATION_FILE.read_text(encoding="utf-8"))

    # -------------------------------------------------------------- 情绪与推荐 ----
    @app.get("/api/emotion/labels")
    def emotion_labels() -> dict:
        """仅心率三状态标签、阈值说明与合规文案。

        注意 `playSound`：为 false 的标签（目前只有「平静」）不播放音声，
        界面应显示「当前平静，无需音声」，不要显示成"暂无推荐"。
        """
        rules = load_rules()
        return {
            "rulesVersion": rules.rules_version,
            "labels": [
                {
                    "key": label.key,
                    "zh": label.zh,
                    "display": label.display,
                    "rule": label.rule,
                    "summary": label.summary,
                    "playSound": label.play_sound,
                    # 这是该情绪的「目标状态」，不是标签的固定情绪向量。
                    # 当前情绪向量由 StateVector 连续算出，见 /emotion 的 vad 字段。
                    "goalVad": list(label.goal_vad),
                }
                for label in sorted(rules.labels.values(), key=lambda x: _label_rank(x.key))
            ],
            "axes": {
                "heartRate": "唯一判定指标：原始 BPM + 相对个人心率基线的偏离",
            },
            "vad": {
                "note": "VAD 由当前状态连续计算，不是按标签查表",
                "valence": "效价 -1..1，由 comfort 换算",
                "arousal": "唤醒 0..1，由 arousal 换算",
                "dominance": "掌控感 -1..1，由窗口波动+方向一致性+信号质量合成（状态可控性代理量）",
                "goalVad": "推荐所朝的目标状态，用于匹配音频特征",
            },
            "disclaimer": disclaimer(),
            "contraindications": contraindications(),
        }

    @app.get("/api/audio/guide", include_in_schema=False)
    def voice_guide() -> FileResponse:
        """人声引导音频，每次开始播放颂钵前由面板先播这一段。

        单独一个路由而不是塞进 catalog：它不参与情绪匹配，
        也不该出现在「下一首」的同类型列表里。
        """
        if not VOICE_GUIDE_FILE.is_file():
            raise HTTPException(status_code=404, detail="人声引导音频缺失：人声引导.mp3")
        return FileResponse(VOICE_GUIDE_FILE, media_type="audio/mpeg")

    @app.get("/api/audio/guide/{guide_id}", include_in_schema=False)
    def selected_voice_guide(guide_id: str) -> FileResponse:
        """播放方案页选中的开场人声引导。"""
        prefixes = {"morning": "guide_01", "moon": "guide_02", "fire": "guide_03"}
        if guide_id == "random":
            guide_id = random.choice(tuple(prefixes))
        prefix = prefixes.get(guide_id)
        if prefix is None:
            raise HTTPException(404, "开场引导不存在")
        root = Path(__file__).resolve().parent / "data" / "five_tone_audio"
        matches = sorted(root.glob(prefix + "*.mp3"))
        if not matches:
            raise HTTPException(404, "开场引导音频缺失")
        return FileResponse(matches[0], media_type="audio/mpeg")

    @app.get("/api/companion/{kind}")
    def companion_catalog(kind: str) -> dict:
        """故事/自然声背景库，供前端随机选一条与颂钵混播。"""
        root = COMPANION_ROOTS.get(kind)
        if root is None:
            raise HTTPException(status_code=404, detail="未知背景类型，仅支持 story 或 nature")
        files = sorted(path for path in root.iterdir() if path.is_file() and path.suffix.lower() in {".mp3", ".wav", ".m4a"}) if root.is_dir() else []
        return {
            "kind": kind,
            "items": [
                {"id": f"{kind}-{index}", "title": path.stem, "index": index,
                 "sizeBytes": path.stat().st_size, "fileUrl": f"/api/companion/{kind}/{index}/file"}
                for index, path in enumerate(files)
            ],
        }

    @app.get("/api/companion/{kind}/{index}/file", include_in_schema=False)
    def companion_file(kind: str, index: int) -> FileResponse:
        root = COMPANION_ROOTS.get(kind)
        if root is None or not root.is_dir():
            raise HTTPException(status_code=404, detail="背景音频目录不存在")
        files = sorted(path for path in root.iterdir() if path.is_file() and path.suffix.lower() in {".mp3", ".wav", ".m4a"})
        if index < 0 or index >= len(files):
            raise HTTPException(status_code=404, detail="背景音频不存在")
        path = files[index]
        return FileResponse(path, media_type=mimetypes.guess_type(path.name)[0] or "application/octet-stream")

    @app.get("/api/audio/catalog")
    def audio_catalog(emotion: str | None = None, limit: int | None = None) -> dict:
        """真实颂钵音频库（247 条，按 high/down 调节方向分类）。

        支持 `?emotion=love` 按类筛选、`?limit=20` 只取前若干条——
        全量返回约 150KB，C 组画列表时没必要一次拿完。
        """
        catalog = load_catalog()
        items = list(catalog.items.values())
        if emotion:
            items = [i for i in items if i.emotion == emotion]
        total = len(items)
        if limit:
            items = items[: max(1, limit)]
        return {
            "catalogVersion": catalog.catalog_version,
            "audioRoot": catalog.audio_root,
            "emotionVad": {k: list(v) for k, v in catalog.emotion_vad.items()},
            "total": total,
            "returned": len(items),
            "distribution": dict(Counter(i.emotion_zh for i in catalog.items.values())),
            "items": [item.to_dict() for item in items],
            "placeholderWarning": any(i.placeholder for i in catalog.items.values()),
        }

    @app.get("/api/audio/{audio_id}/mobile", include_in_schema=False)
    def mobile_audio(audio_id: str):
        """小程序播放窗口：限制 PCM WAV 解码内存，保留所选拍频素材。

        长素材取前 30 秒供播放器循环；原文件接口仍用于完整素材播放。
        """
        item = catalog.items.get(audio_id)
        if item is None:
            raise HTTPException(status_code=404, detail="音频不存在")
        root = Path(catalog.audio_root).resolve()
        path = (root / item.folder / item.file).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise HTTPException(status_code=404, detail="音频文件不存在")
        if path.suffix.lower() != ".wav":
            return FileResponse(path, media_type=mimetypes.guess_type(path.name)[0])
        try:
            with wave.open(str(path), "rb") as source:
                params = source.getparams()
                bytes_per_second = params.framerate * params.nchannels * params.sampwidth
                # 同时限制时长和字节数，避免高采样率文件仍占用大量内存。
                frames = min(params.nframes, params.framerate * 30,
                             (4 * 1024 * 1024) // (params.nchannels * params.sampwidth))
                if bytes_per_second <= 0:
                    raise ValueError("Invalid sample rate")
                pcm = source.readframes(frames)
            # 部分颂钵原文件峰值很低，混播时会被背景掩盖。
            # 仅对 16 位 PCM 做受限增益，保留相同素材与拍频，不修改原文件。
            if params.sampwidth == 2 and pcm:
                samples = array.array('h', pcm)
                if sys.byteorder != 'little':
                    samples.byteswap()
                peak = max(abs(value) for value in samples)
                gain = min(4.0, 0.65 * 32767 / peak) if peak else 1.0
                if gain > 1:
                    samples = array.array('h', (round(value * gain) for value in samples))
                    if sys.byteorder != 'little':
                        samples.byteswap()
                    pcm = samples.tobytes()
            buffer = io.BytesIO()
            with wave.open(buffer, "wb") as output:
                output.setparams(params)
                output.writeframes(pcm)
            return Response(buffer.getvalue(), media_type="audio/wav",
                            headers={"Cache-Control": "public, max-age=3600"})
        except (wave.Error, ValueError, EOFError) as exc:
            raise HTTPException(status_code=422, detail="音频格式无法用于小程序播放") from exc

    @app.get("/api/audio/{audio_id}/file", include_in_schema=False)
    def audio_file(audio_id: str) -> FileResponse:
        """按编号返回素材文件，供面板的 `<audio>` 直接播放。

        不挂载整个素材目录，只放行 catalog 里登记过的文件：
        分类目录里还有待人工复核的素材，不该被随手枚举出去。

        `FileResponse` 会处理 `Range` 请求头，所以浏览器可以边下边播、
        也能拖动进度，不需要自己实现分段读取。
        """
        item = catalog.items.get(audio_id)
        if item is None:
            raise HTTPException(status_code=404, detail=f"音频 {audio_id} 不存在")

        root = Path(catalog.audio_root).resolve()
        path = (root / item.folder / item.file).resolve()
        # 目录穿越防护：解析掉 .. 和符号链接后必须仍在 audioRoot 之内
        try:
            path.relative_to(root)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="非法的音频路径") from exc
        if not path.is_file():
            raise HTTPException(status_code=404, detail=f"音频文件缺失：{item.file}")

        media = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        # 很多颂钵素材峰值只有满量程的 15%~20%，手机外放几乎听不见。
        # 对偏轻的 WAV 返回归一化后的缓存副本，其余格式保持原样。
        if path.suffix.lower() == ".wav":
            cached = normalized_path(path, audio_id)
            if cached is not None:
                path = cached
                media = "audio/wav"
        return FileResponse(path, media_type=media)

    @app.get("/api/sessions/{session_id}/emotion")
    def session_emotion(session_id: str) -> dict:
        """C 组轮询用：当前情绪 + Top-N 推荐 + 理由；不支持时明确说"不可用"。"""
        try:
            return manager.get(session_id).emotion_view()
        except SessionError as exc:
            raise _http_error(exc) from exc

    @app.get("/api/sessions/{session_id}/outcome")
    def session_outcome(session_id: str) -> dict:
        """本次会话的结果评估：有没有观察到改善，以及能否据此评价该用户。"""
        try:
            return manager.get(session_id).outcome_view()
        except SessionError as exc:
            raise _http_error(exc) from exc

    @app.get("/api/outcomes")
    def outcomes(verdict: str | None = None, followUp: bool = False) -> dict:
        """汇总列表：``?verdict=no_clear_change&followUp=true`` 就是"看看谁没改善"。

        每条都带 ``conclusive``：模拟数据不会被算进 ``needsFollowUp``，
        避免把脚本行为记成"这位用户对颂钵没反应"。
        """
        return manager.outcomes(verdict=verdict, follow_up_only=followUp)

    @app.get("/api/sessions/{session_id}/recommendation")
    def session_recommendation(session_id: str, limit: int = 3) -> dict:
        try:
            session = manager.get(session_id)
        except SessionError as exc:
            raise _http_error(exc) from exc
        if session.emotion is None:
            return {
                "sessionId": session_id,
                "available": False,
                "reason": "基线未建立或数据不可用，不做推荐",
                "disclaimer": disclaimer(),
            }
        result = recommend(
            session.emotion,
            session.settings,
            limit=max(1, min(limit, 10)),
            recently_played=frozenset(session.played_audio),
        )
        payload = result.to_dict()
        payload.update(
            {
                "sessionId": session_id,
                "available": True,
                "emotionDisplay": session.emotion.display,
                "disclaimer": disclaimer(),
            }
        )
        return payload

    # ------------------------------------------------------------------ 会话 ----
    @app.post("/api/sessions", response_model=SessionView)
    def create_session(req: SessionCreateRequest) -> SessionView:
        try:
            return manager.create(req).view()
        except SessionError as exc:
            raise _http_error(exc) from exc

    @app.get("/api/sessions")
    def list_sessions() -> dict:
        return {"items": [v.model_dump(mode="json") for v in manager.views()]}

    @app.get("/api/sessions/{session_id}", response_model=SessionView)
    def get_session(session_id: str) -> SessionView:
        try:
            return manager.get(session_id).view()
        except SessionError as exc:
            raise _http_error(exc) from exc

    @app.post("/api/sessions/{session_id}/start", response_model=SessionView)
    def start_session(session_id: str) -> SessionView:
        try:
            return manager.get(session_id).start()
        except SessionError as exc:
            raise _http_error(exc) from exc

    @app.post("/api/sessions/{session_id}/tick", response_model=SessionView)
    def tick_session(session_id: str, req: TickRequest) -> SessionView:
        """手动推进（回放、联调、自动化验收用）。"""
        try:
            return manager.get(session_id).tick(req.dt)
        except SessionError as exc:
            raise _http_error(exc) from exc

    @app.post("/api/sessions/{session_id}/intervention", response_model=SessionView)
    def intervention(session_id: str, req: InterventionRequest) -> SessionView:
        try:
            return manager.get(session_id).intervention(
                req.action, req.reason, req.elapsedSeconds, req.withVoiceGuide
            )
        except SessionError as exc:
            raise _http_error(exc) from exc

    @app.post("/api/sessions/{session_id}/self-report", response_model=SessionView)
    def self_report(session_id: str, req: SelfReportRequest) -> SessionView:
        try:
            return manager.get(session_id).submit_self_report(req)
        except SessionError as exc:
            raise _http_error(exc) from exc

    @app.post("/api/sessions/{session_id}/baseline-self-report", response_model=SessionView)
    def baseline_self_report(session_id: str, req: BaselineSelfReportRequest) -> SessionView:
        try:
            return manager.get(session_id).submit_baseline_self_report(req)
        except SessionError as exc:
            raise _http_error(exc) from exc

    @app.post("/api/sessions/{session_id}/close", response_model=SessionView)
    def close_session(session_id: str) -> SessionView:
        try:
            return manager.get(session_id).close()
        except SessionError as exc:
            raise _http_error(exc) from exc

    # ------------------------------------------------------------------ 日志 ----
    @app.get("/api/sessions/{session_id}/log")
    def session_log(session_id: str) -> dict:
        events = manager.store.read(session_id)
        if not events:
            raise HTTPException(status_code=404, detail=f"会话日志为空：{session_id}")
        return {"sessionId": session_id, "count": len(events), "events": events}

    @app.get("/api/sessions/{session_id}/trace")
    def session_trace(session_id: str) -> dict:
        try:
            return manager.trace(session_id)
        except SessionError as exc:
            raise _http_error(exc) from exc

    @app.get("/api/sessions/{session_id}/export")
    def export_log(session_id: str) -> StreamingResponse:
        if not manager.store.exists(session_id):
            raise HTTPException(status_code=404, detail=f"会话日志不存在：{session_id}")
        return StreamingResponse((line + "\n" for line in manager.store.iter_lines(session_id)),
            media_type="application/x-ndjson",
            headers={"Content-Disposition": f'attachment; filename="{session_id}.jsonl"'})

    # ------------------------------------------------------------ A 组数据入口 ----
    @app.post("/api/frames", response_model=FrameAccepted)
    def push_frame(frame: VitalFrame) -> FrameAccepted:
        """A 组统一数据流入口（单帧，字段口径见 docs/B组接口与算法说明.md §1）。

        只保留最新一帧（设备级），按 timestamp 去重；不做缓冲重放——
        B 组宁可判"数据不足"，也不用旧值替用户说话。
        """
        accepted = manager.hub.push(frame, time.monotonic())
        source = manager.hub.status()
        return FrameAccepted(
            accepted=accepted,
            duplicate=not accepted,
            reason=None if accepted else "时间戳未递增，按重复包丢弃",
            serverTime=round(time.monotonic(), 3),
            source=source,
        )

    @app.post("/api/frames/batch", response_model=FrameAccepted)
    def push_frames(frames: list[VitalFrame]) -> FrameAccepted:
        """批量补发（断网重连后 A 组可一次性补齐）。只有最后一帧会留下。"""
        if not frames:
            raise HTTPException(status_code=400, detail="空批次")
        if len(frames) > 600:
            raise HTTPException(status_code=413, detail="单批最多 600 帧（约 10 分钟的 1Hz 数据）")
        accepted = 0
        for frame in frames:
            if manager.hub.push(frame, time.monotonic()):
                accepted += 1
        return FrameAccepted(
            accepted=accepted > 0,
            duplicate=accepted == 0,
            reason=None if accepted else "全部为重复包",
            serverTime=round(time.monotonic(), 3),
            source=manager.hub.status(),
        )

    @app.get("/api/devices/ppg")
    def ppg_status() -> dict:
        return device_status(manager.ppg_hub)

    @app.post("/api/ppg/realtime")
    def push_ppg(packet: PPGPacket, request: Request) -> dict:
        import secrets
        token = os.environ.get("SONGBO_PPG_TOKEN", "")
        if token:
            if not secrets.compare_digest(request.headers.get("X-Token", ""), token):
                raise HTTPException(401, "硬件接入令牌不正确")
        elif not request.client or request.client.host not in ("127.0.0.1", "::1", "testclient"):
            raise HTTPException(403, "远程采集端需配置 SONGBO_PPG_TOKEN")
        try:
            frame = to_frame(packet)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        accepted = manager.ppg_hub.push(frame, time.monotonic())
        return {"accepted": accepted, **device_status(manager.ppg_hub)}

    @app.get("/api/source")
    def source_status() -> dict:
        return manager.hub.status()

    # ------------------------------------------------------------- WebSocket ----
    @app.websocket("/ws/sessions/{session_id}")
    async def session_ws(websocket: WebSocket, session_id: str) -> None:
        await websocket.accept()
        try:
            session = manager.get(session_id)
        except SessionError as exc:
            await websocket.send_json({"error": str(exc)})
            await websocket.close()
            return
        try:
            while True:
                await websocket.send_json(session.view().model_dump(mode="json"))
                # 客户端可发任意消息做心跳；不阻塞推送。
                with contextlib.suppress(asyncio.TimeoutError):
                    await asyncio.wait_for(websocket.receive_text(), timeout=0.5)
        except (WebSocketDisconnect, RuntimeError):
            return

    return app


app = create_app()
