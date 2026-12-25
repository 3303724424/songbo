"""FastAPI 应用：REST + WebSocket + 观测面板。

- ``/``              观测面板（app/static/index.html），没有前端构建步骤
- ``/docs``          交互式 API 文档
- ``/ws/sessions/id``给 C 组的实时状态推送
- ``POST /api/frames``给 A 组的统一数据流入口
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import time
from collections import Counter
from pathlib import Path

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import ALGORITHM_VERSION, __version__
from .config import DEFAULT, DEMO
from .emotion import (
    EMOTION_LABEL_ORDER,
    contraindications,
    disclaimer,
    load_background,
    load_catalog,
    load_guide,
    load_rules,
    recommend,
    validate_rules,
)
from .manager import SessionManager
from .scenarios import PROFILES, listing
from .schemas import (
    FrameAccepted,
    InterventionRequest,
    SelfReportRequest,
    SubjectSelfReportRequest,
    SessionCreateRequest,
    SessionView,
    TickRequest,
    VitalFrame,
)
from .session import SessionError

TICK_SECONDS = 1.0

# 观测面板静态资源目录（纯静态，无构建步骤）
STATIC_DIR = Path(__file__).resolve().parent / "static"
INDEX_FILE = STATIC_DIR / "index.html"
SELF_REPORT_FILE = STATIC_DIR / "self_report.html"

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
        "profiles": "/api/profiles",
        "settings": "/api/settings",
        "emotionLabels": "/api/emotion/labels",
        "audioCatalog": "/api/audio/catalog",
        "audioFile": "/api/audio/{audioId}/file",
        "createSession": "POST /api/sessions",
        "listSessions": "/api/sessions",
        "sessionRelaxation": "/api/sessions/{id}/relaxation",
        "relaxationLevels": "/api/relaxation/levels",
        "sessionRecommendation": "/api/sessions/{id}/recommendation",
        "alarmAck": "POST /api/sessions/{id}/alarm/ack",
        "sessionOutcome": "/api/sessions/{id}/outcome",
        "outcomes": "/api/outcomes?verdict=no_clear_change&followUp=true",
        "frameInlet": "POST /api/frames",
        "frameBatch": "POST /api/frames/batch",
        "source": "/api/source",
        "selfReportPage": "/self-report/{token}",
        "selfReportApi": "/api/self-report/{token}",
        "websocket": "/ws/sessions/{sessionId}",
        "note": "仅用于放松辅助演示，不做医疗诊断，不承诺疗效。",
    }


def create_app(manager: SessionManager | None = None, log_dir: Path | str | None = None) -> FastAPI:
    manager = manager or SessionManager(log_dir)
    # 启动即自检规则表与音频清单：编号写错、淡出超时这类问题不该等到演示现场才发现。
    catalog = load_catalog()
    rules = load_rules()
    rule_problems = validate_rules(rules, catalog)
    # 素材缺失只在启动时扫一次：223 次 stat 约 10ms，但不能每次 health 都做。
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
    app.state.ticker = None

    if STATIC_DIR.is_dir():
        app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    # ---------------------------------------------------- 受试者自评（专属链接）----
    def _self_report_session(token: str):
        try:
            return manager.find_by_self_report_token(token)
        except SessionError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/self-report/{token}", include_in_schema=False)
    def self_report_page(token: str):
        """受试者自评页。页面只取 token，不暴露会话 ID 与算法结果。"""
        _self_report_session(token)
        if not SELF_REPORT_FILE.is_file():
            raise HTTPException(status_code=500, detail="自评页资源缺失")
        return FileResponse(
            SELF_REPORT_FILE,
            media_type="text/html; charset=utf-8",
            headers=_NO_STORE,
        )

    @app.get("/api/self-report/{token}")
    def self_report_meta(token: str) -> dict:
        """自评页元信息：是否可填、题目文案；不含任何算法结论。"""
        return _self_report_session(token).self_report_meta()

    @app.post("/api/self-report/{token}")
    def self_report_submit(token: str, req: SubjectSelfReportRequest) -> dict:
        """受试者提交自评。只允许提交一次，提交后会话结束。"""
        session = _self_report_session(token)
        try:
            session.submit_self_report(req)
        except SessionError as exc:
            raise _http_error(exc) from exc
        return {
            "submitted": True,
            "message": "感谢反馈，可以关闭此页面。",
            **session.self_report_meta(),
        }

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

    @app.get("/api/profiles")
    def profiles() -> dict:
        return {
            "items": [
                {
                    "id": p.id,
                    "title": p.title,
                    "respBpm": p.resp_bpm,
                    "heartRateBpm": p.heart_rate_bpm,
                    "hrvRmssd": p.hrv_rmssd,
                    "edaUs": p.eda_us,
                }
                for p in PROFILES.values()
            ]
        }

    @app.get("/api/settings")
    def settings() -> dict:
        return {"default": DEFAULT.to_dict(), "demo": DEMO.to_dict(), "tickSeconds": TICK_SECONDS}

    # -------------------------------------------------------------- 情绪与推荐 ----
    @app.get("/api/relaxation/levels")
    def relaxation_levels() -> dict:
        """四档放松程度：判定条件、目标镇静度、是否主动提示。

        `suggest` 为 false 的档位（平和/放松）只给候选、不弹窗——
        已经放松了还打断用户是没有意义的打扰。
        """
        rules = load_rules()
        return {
            "rulesVersion": rules.rules_version,
            "levels": [
                {
                    "key": lb.key,
                    "level": lb.level,
                    "zh": lb.zh,
                    "display": lb.display,
                    "rule": lb.rule,
                    "summary": lb.summary,
                    "targetCalmness": lb.target_calmness,
                    "playSound": lb.play_sound,
                    "suggest": lb.suggest,
                }
                for lb in sorted(rules.labels.values(), key=lambda x: x.level)
            ],
            "formula": (
                "relaxation = -(0.65·z_HRV + 0.35·z_HR)，"
                "z 为「不利方向为正」的稳健 z 分数；正值表示比基线更放松"
            ),
            # 注意别写成 settings.xxx：settings 是下面那个路由函数的名字，
            # 在这里会被解析成函数对象，运行时 AttributeError。
            "cuts": {
                "tenseMax": DEFAULT.relaxation_tense_max,
                "slightMax": DEFAULT.relaxation_slight_max,
                "calmMin": DEFAULT.relaxation_calm_min,
            },
            # 基频推荐（v3.2.0）：C 组可用它解释"为什么这一段更低沉/更清亮"
            "frequency": {
                "lowHz": DEFAULT.emotion_frequency_low_hz,
                "highHz": DEFAULT.emotion_frequency_high_hz,
                "toleranceOctaves": DEFAULT.emotion_frequency_tolerance_octaves,
                "formula": (
                    "targetHz = low·(high/low)^(1−targetCalmness)；"
                    "fit = 1 − |log2(f0/targetHz)| / tolerance"
                ),
                "note": "紧张时目标基频更低、放松时更高；同档内按基频贴合度细分",
            },
            "disclaimer": disclaimer(),
            "contraindications": contraindications(),
        }

    # 兼容旧路径：C 组之前按 /api/emotion/labels 取文案
    @app.get("/api/emotion/labels", include_in_schema=False)
    def emotion_labels_alias() -> dict:
        return relaxation_levels()

    @app.get("/api/audio/catalog")
    def audio_catalog(level: int | None = None, limit: int | None = None) -> dict:
        """音频库（223 条真实素材，按镇静深度分四档）。

        支持 `?level=3` 按档筛选、`?limit=20` 只取前若干条——
        全量返回约 150KB，C 组画列表时没必要一次拿完。
        """
        catalog = load_catalog()
        items = list(catalog.items.values())
        if level is not None:
            items = [i for i in items if i.level == level]
        total = len(items)
        if limit:
            items = items[: max(1, limit)]
        return {
            "catalogVersion": catalog.catalog_version,
            "audioRoot": catalog.audio_root,
            "cuts": list(catalog.cuts),
            "total": total,
            "returned": len(items),
            "distribution": dict(Counter(i.level_zh for i in catalog.items.values())),
            "items": [item.to_dict() for item in items],
            "placeholderWarning": any(i.placeholder for i in catalog.items.values()),
        }

    # 这两个必须注册在 `/api/audio/{audio_id}/file` 之前：
    # 通配路由会把 "guide" 当成 audio_id，导致新路由永远不命中。
    @app.get("/api/audio/guide/file", include_in_schema=False)
    def guide_file() -> FileResponse:
        """前置人声引导，播完才开始计颂钵时长。"""
        item = load_guide()
        if not item:
            raise HTTPException(status_code=404, detail="未配置引导音频")
        root = Path(item["_root"]).resolve()
        path = (root / item.get("file", "")).resolve()
        try:
            path.relative_to(root)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="非法的引导路径") from exc
        if not path.is_file():
            raise HTTPException(status_code=404, detail="引导音频文件缺失")
        return FileResponse(path, media_type="audio/mpeg")

    @app.get("/api/audio/background/{audio_id}/file", include_in_schema=False)
    def background_file(audio_id: str) -> FileResponse:
        """背景音（故事/自然声），与主音轨叠加播放。"""
        bg = load_background()
        item = next((i for i in bg["items"] if i["id"] == audio_id), None)
        if item is None:
            raise HTTPException(status_code=404, detail=f"背景音 {audio_id} 不存在")
        root = Path(bg["root"]).resolve()
        path = (root / item["folder"] / item["file"]).resolve()
        try:
            path.relative_to(root)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="非法的音频路径") from exc
        if not path.is_file():
            raise HTTPException(status_code=404, detail=f"背景音文件缺失：{item['file']}")
        media = "audio/mpeg" if path.suffix.lower() == ".mp3" else "audio/wav"
        return FileResponse(path, media_type=media)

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

        media = "audio/mpeg" if path.suffix.lower() == ".mp3" else "audio/wav"
        return FileResponse(path, media_type=media)

    @app.get("/api/sessions/{session_id}/relaxation")
    def session_relaxation(session_id: str) -> dict:
        """C 组轮询用：当前放松档位 + Top-N 推荐 + 理由；不支持时明确说"不可用"。"""
        try:
            return manager.get(session_id).emotion_view()
        except SessionError as exc:
            raise _http_error(exc) from exc

    # 兼容旧路径
    @app.get("/api/sessions/{session_id}/emotion", include_in_schema=False)
    def session_emotion_alias(session_id: str) -> dict:
        return session_relaxation(session_id)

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
                "relaxationLabel": session.emotion.display,
                "relaxationLevel": session.emotion.level,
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
            return manager.get(session_id).intervention(req.action, req.reason, req.elapsedSeconds)
        except SessionError as exc:
            raise _http_error(exc) from exc

    @app.post("/api/sessions/{session_id}/alarm/ack", response_model=SessionView)
    def acknowledge_alarm(session_id: str) -> SessionView:
        """确认生命体征报警：只关闭声音与重复提示，不解除报警本身。

        报警必须由"指标回到安全范围并稳定"来解除，不能靠点按钮消掉。
        """
        try:
            return manager.get(session_id).acknowledge_alarm()
        except SessionError as exc:
            raise _http_error(exc) from exc

    @app.post("/api/sessions/{session_id}/self-report", response_model=SessionView)
    def self_report_rejected(session_id: str, req: SelfReportRequest) -> SessionView:
        """操作端不再接受自评。

        自评必须由受试者通过专属链接提交：操作者代填会让"主观报告"
        变成"操作者的猜测"，后续算法与主观的一致性分析全部失效。
        """
        raise HTTPException(
            status_code=403,
            detail="自评必须由受试者通过专属链接提交，操作端不能代填",
        )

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
    def export_log(session_id: str) -> FileResponse:
        path = manager.store.path(session_id)
        if not path.exists():
            raise HTTPException(status_code=404, detail=f"会话日志不存在：{session_id}")
        return FileResponse(path, media_type="application/x-ndjson", filename=f"{session_id}.jsonl")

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
