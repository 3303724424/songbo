"""可复现的后端 MOCK 数据、场景驱动与种子生成。

这个模块只做三件事，全部建立在真实业务代码之上：

1. **场景驱动**：``drive_flow`` 通过真实 ``SessionManager`` / ``Session`` 状态机把
   8 个固定场景和 7 个边界流程逐个跑完，并产出结构化检查结果。支持进程内
   ``InProcessAdapter`` 与真实 HTTP ``HttpAdapter``（同一个服务/Docker/局域网都行）。
2. **动态数据生成**：``generate_mock_dataset`` 用注入的种子与时钟（``MockClock``）
   确定性生成用户、问卷方案、体验记录、会话日志与 PDF 报告；记录里的心率/紧绷
   曲线直接来自上面真实驱动出来的 ``SessionView``，不是另一份手写数据。
3. **存储与重置**：默认写到 ``backend/data/mock/``（已加入 .gitignore），
   SQLite 走真实 ``SQLiteRecordRepository``，会话日志走真实 ``SessionLogStore``。
   ``reset_mock_storage`` 只清理 mock 目录，默认拒绝清理不含 mock 的目录。

不依赖 FastAPI 即可生成/驱动；``app.mock_service`` 再把它们接到 FastAPI 和
本地 uvicorn 服务上。
"""

from __future__ import annotations

import hashlib
import json
import os
import random
import shutil
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable, Sequence

from .auth import issue_token
from .emotion import disclaimer, load_catalog, recommend as recommend_audio
from .five_tone import TONE_NAMES, score as score_five_tone
from .manager import SessionManager
from .ppg_adapter import PPGPacket, device_status, to_frame
from .records_db import SQLiteRecordRepository
from .report_template_pdf import render_report
from .scenarios import SCENARIOS
from .schemas import (
    BaselineSelfReportRequest,
    InterventionAction,
    SelfReportRequest,
    SessionCreateRequest,
    VitalFrame,
)

BACKEND_ROOT = Path(__file__).resolve().parent.parent
MOCK_ROOT = BACKEND_ROOT / "data" / "mock"
DEFAULT_REPORTS_SUBDIR = "reports"

# 固定的本地 mock 签名密钥：保证 generate 与 serve 之间令牌可复现、可互认。
MOCK_AUTH_SECRET = "songbo-mock-local-secret"

# 默认种子与时钟。--now 不传时使用生成时刻（相对 now），传入时完全确定性。
DEFAULT_SEED = 20260101
FLOW_SEED = 7
CN_TZ = timezone(timedelta(hours=8))

MOCK_ENV_KEYS = (
    "SONGBO_ENV",
    "SONGBO_DATABASE_BACKEND",
    "SONGBO_AUTH_SECRET",
    "WECHAT_APPID",
    "WECHAT_SECRET",
)


# --------------------------------------------------------------------------- #
# 时钟 / 环境
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class MockClock:
    """注入式时钟：所有生成数据的“现在”都从这里取。"""

    now_ms: int

    def __post_init__(self) -> None:
        if int(self.now_ms) <= 0:
            raise ValueError("now_ms 必须为正整数毫秒时间戳")
        object.__setattr__(self, "now_ms", int(self.now_ms))

    @property
    def now_s(self) -> float:
        return self.now_ms / 1000.0

    @property
    def datetime(self) -> datetime:
        return datetime.fromtimestamp(self.now_s, CN_TZ)

    def at_ms(self, when_ms: int) -> datetime:
        return datetime.fromtimestamp(when_ms / 1000.0, CN_TZ)

    def iso(self) -> str:
        return self.datetime.isoformat(timespec="seconds")


def parse_now_ms(value: str | int | float | None) -> int:
    """把 ``--now`` 解析成毫秒时间戳；支持 epoch 秒/毫秒与 ISO 8601。

    不带时区的 ISO 字符串按本项目使用的 UTC+8 解释，避免不同机器时区导致
    问卷“顺时五行”结果漂移。
    """
    if value is None:
        return int(time.time() * 1000)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        number = float(value)
        return int(number if abs(number) >= 1e11 else number * 1000)
    text = str(value).strip()
    if not text:
        return int(time.time() * 1000)
    try:
        number = float(text)
    except ValueError:
        iso = text.replace("Z", "+00:00")
        dt = datetime.fromisoformat(iso)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=CN_TZ)
        return int(dt.timestamp() * 1000)
    return int(number if abs(number) >= 1e11 else number * 1000)


def apply_mock_environment(
    auth_secret: str | None = None, *, keep_real_wechat: bool = False
) -> dict[str, str | None]:
    """把当前进程切到本地 mock/开发联调环境，并返回旧值用于恢复。

    - 强制 SQLite + 非生产环境（生产凭据/MySQL 不属于 mock 范围）；
    - 默认清掉 ``WECHAT_APPID`` / ``WECHAT_SECRET``，让 ``/api/auth/wechat``
      走与真实小程序一致的 dev 模式分支（同一 deviceId → 同一 userId）；
    - 固定 ``SONGBO_AUTH_SECRET``，使生成出的 token 与 mock 服务互相认可。
    """
    previous = {key: os.environ.get(key) for key in MOCK_ENV_KEYS}
    os.environ["SONGBO_ENV"] = "test"
    os.environ["SONGBO_DATABASE_BACKEND"] = "sqlite"
    os.environ["SONGBO_AUTH_SECRET"] = (
        auth_secret or previous.get("SONGBO_AUTH_SECRET") or MOCK_AUTH_SECRET
    )
    if not keep_real_wechat:
        os.environ.pop("WECHAT_APPID", None)
        os.environ.pop("WECHAT_SECRET", None)
    return previous


def restore_mock_environment(previous: dict[str, str | None]) -> None:
    for key, value in previous.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value


# --------------------------------------------------------------------------- #
# 用户 / 问卷 / 记录配方
# --------------------------------------------------------------------------- #
def _digest(*parts: Any) -> str:
    raw = "|".join(str(part) for part in parts)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:10]


def dev_user_id(code: str, device_id: str | None = None) -> str:
    """与 ``auth.exchange`` 开发模式一致的 userId 推导（deviceId 优先）。"""
    return "wx_" + hashlib.sha256((device_id or code).encode("utf-8")).hexdigest()[:16]


@dataclass(frozen=True)
class MockUser:
    key: str
    device_id: str
    login_code: str
    nickname: str
    user_id: str
    token: str

    def to_dict(self) -> dict:
        return {
            "key": self.key,
            "deviceId": self.device_id,
            "loginCode": self.login_code,
            "nickname": self.nickname,
            "userId": self.user_id,
            "token": self.token,
        }


USER_TEMPLATES: tuple[tuple[str, str], ...] = (
    ("demo", "颂钵体验官"),
    ("tester", "联调测试员"),
    ("guest", "复测访客"),
)


def user_blueprints(count: int = 3) -> list[dict]:
    if count < 1:
        raise ValueError("users 至少为 1")
    out: list[dict] = []
    for index in range(count):
        if index < len(USER_TEMPLATES):
            key, nickname = USER_TEMPLATES[index]
        else:
            key, nickname = f"user{index:02d}", f"测试用户{index:02d}"
        device_id = f"mock-device-{key}"
        out.append(
            {
                "key": key,
                "deviceId": device_id,
                "loginCode": f"mock-code-{key}",
                "nickname": nickname,
                "userId": dev_user_id("", device_id),
            }
        )
    return out


def build_mock_users(clock: MockClock, count: int = 3) -> list[MockUser]:
    return [
        MockUser(
            key=item["key"],
            device_id=item["deviceId"],
            login_code=item["loginCode"],
            nickname=item["nickname"],
            user_id=item["userId"],
            token=issue_token(item["userId"], now=clock.now_s),
        )
        for item in user_blueprints(count)
    ]


QUESTIONNAIRE_VARIANTS: tuple[str, ...] = (
    "explore",
    "meditate",
    "focus",
    "relax",
    "recharge",
    "sleep",
)
_GOAL_CODES = {
    "explore": "A",
    "meditate": "B",
    "focus": "C",
    "relax": "D",
    "recharge": "E",
    "sleep": "F",
}


def build_questionnaire(seed: int, variant: str = "sleep", index: int = 0) -> dict[str, str]:
    """生成一份确定的 Q1-Q8 问卷答案（完整走 ``five_tone.score`` 校验）。"""
    if variant in _GOAL_CODES:
        code = _GOAL_CODES[variant]
    elif variant in tuple("ABCDEF"):
        code = variant
    else:
        raise ValueError(f"未知问卷变体：{variant}")
    rng = random.Random(f"{seed}:questionnaire:{variant}:{index}")
    answers: dict[str, str] = {"Q1": code}
    for number in range(2, 7):
        answers[f"Q{number}"] = rng.choice("ABCDE")
    answers["Q7"] = rng.choice("ABC")
    answers["Q8"] = rng.choice("ABC")
    return answers


def legacy_questionnaire(goal: str = "准备入睡", event: str = "压力事务") -> dict[str, str]:
    """兼容旧版 ``/api/questionnaire-plan`` 的 goal/event 入参。"""
    return {"goal": goal, "event": event}


@dataclass(frozen=True)
class RecordRecipe:
    key: str
    flow: str | None
    data_mode: str
    title: str
    feedback: str
    questionnaire_variant: str | None
    background_kind: str | None
    preview_track: str | None = None


# 体验记录配方：前 4 个来自真实驱动的会话，后 2 个覆盖纯问卷与试听边界。
RECORD_RECIPES: tuple[RecordRecipe, ...] = (
    RecordRecipe(
        "recover-high",
        "high_recover_after_playback",
        "simulated_device",
        "个性化定制颂钵",
        "更放松一些",
        "sleep",
        "nature",
    ),
    RecordRecipe(
        "recover-low",
        "low_recover_after_playback",
        "simulated_device",
        "个性化定制颂钵",
        "没有明显变化",
        "relax",
        "mixed",
    ),
    RecordRecipe(
        "sustained-high",
        "heart_rate_high",
        "simulated_device",
        "个性化定制颂钵",
        "没有明显变化",
        "focus",
        "nature",
    ),
    RecordRecipe(
        "sustained-low",
        "heart_rate_low",
        "simulated_device",
        "个性化定制颂钵",
        "没有明显变化",
        "sleep",
        "story",
    ),
    RecordRecipe(
        "questionnaire-only",
        "questionnaire_only_flow",
        "questionnaire",
        "个性化定制颂钵",
        "更放松一些",
        "recharge",
        "nature",
    ),
    RecordRecipe(
        "preview",
        None,
        "preview",
        "宫音《归心》",
        "",
        None,
        None,
        preview_track="01_gong",
    ),
)


# --------------------------------------------------------------------------- #
# 场景清单（固定 8 场景 + 7 个边界流程）
# --------------------------------------------------------------------------- #
EDGE_FLOW_INFO: dict[str, dict] = {
    "decline_after_suggestion": {
        "title": "建议后拒绝分支",
        "description": "躁动触发建议后用户拒绝 → 回到 steady 并静音；会话不再二次打扰，结束时结论 not_attempted。",
        "scenario": "heart_rate_high",
    },
    "voice_guide_flow": {
        "title": "人声引导分支",
        "description": "确认播放 withVoiceGuide=true → intervention_guiding 不累计颂钵时长 → resume 后开始计时并跑完恢复链路。",
        "scenario": "high_recover_after_playback",
    },
    "pause_resume_stop": {
        "title": "暂停/继续/手动停止",
        "description": "播放中 pause 不推进时长、resume 恢复、stop 进入复测并提交自评结束。",
        "scenario": "high_recover_after_playback",
    },
    "custom_duration_flow": {
        "title": "自定义时长（totalSeconds=600）",
        "description": "非 demo 模式：180s 基线后自动给出建议，播放 180s 进入周期复测，到 600s 自动结束；心率曲线 599 点。",
        "scenario": "heart_rate_high",
    },
    "questionnaire_only_flow": {
        "title": "仅问卷模式（dataMode=questionnaire）",
        "description": "totalSeconds=240：不记录心率点、不生成推荐，只保留紧绷曲线并在 240s 结束。",
        "scenario": "steady",
    },
    "ppg_real_device_flow": {
        "title": "PPG 真实手环链路（mock PPG 包）",
        "description": "通过 /api/ppg/realtime 持续喂入新鲜 PPG 包：180s 基线(HR+HRV) → 建议 → 180s 播放 → 周期复测切换 theta → 停止/自评；验证 conclusive=True 的 followUp 分支。",
        "scenario": "steady",
    },
    "radar_source_flow": {
        "title": "雷达数据入口（radar）",
        "description": "逐帧推送 /api/frames 雷达帧（含重复包被丢弃）驱动 steady 会话；验证 dataIsSimulated=False 与 /api/source。",
        "scenario": "steady",
    },
}
EDGE_FLOWS: tuple[str, ...] = tuple(EDGE_FLOW_INFO)
ALL_FLOWS: tuple[str, ...] = tuple(SCENARIOS) + EDGE_FLOWS


def flow_info(key: str) -> dict:
    if key in SCENARIOS:
        scenario = SCENARIOS[key]
        return {
            "key": key,
            "kind": "scenario",
            "title": scenario.title,
            "description": f"{scenario.description} 预期：{scenario.expected}",
            "expected": scenario.expected,
            "expectedEmotions": list(scenario.expected_emotions),
            "dataNote": scenario.data_note,
            "judgementName": scenario.judgement_name,
            "ratingMessage": scenario.rating_message,
            "baselineHeartRateBpm": scenario.baseline_heart_rate_bpm,
            "hasRecoveryPhase": scenario.has_recovery_phase,
            "playbackCoupled": scenario.playback_coupled,
            "continuousPlaybackUntilStopped": scenario.continuous_playback_until_stopped,
            "medicalAlert": scenario.medical_alert,
        }
    if key in EDGE_FLOW_INFO:
        info = EDGE_FLOW_INFO[key]
        return {
            "key": key,
            "kind": "edge",
            "title": info["title"],
            "description": info["description"],
            "scenario": info["scenario"],
        }
    raise KeyError(f"未知 mock 流程：{key}，可选：{', '.join(ALL_FLOWS)}")


def list_mock_scenarios() -> list[dict]:
    return [flow_info(key) for key in ALL_FLOWS]


# --------------------------------------------------------------------------- #
# 驱动适配器：进程内 / HTTP 共用一套流程脚本
# --------------------------------------------------------------------------- #
class MockDriveError(RuntimeError):
    """场景驱动或 mock 数据集操作失败。"""


class InProcessAdapter:
    """直接在 ``SessionManager`` 上驱动真实会话（不经过 HTTP）。"""

    def __init__(self, manager: SessionManager) -> None:
        self.manager = manager

    def create_session(self, payload: dict, session_id: str | None = None) -> dict:
        request = SessionCreateRequest.model_validate(payload)
        return self.manager.create(request, session_id=session_id).view().model_dump(mode="json")

    def start(self, session_id: str) -> dict:
        return self.manager.get(session_id).start().model_dump(mode="json")

    def tick(self, session_id: str, dt: float = 1.0) -> dict:
        return self.manager.get(session_id).tick(dt).model_dump(mode="json")

    def get(self, session_id: str) -> dict:
        return self.manager.get(session_id).view().model_dump(mode="json")

    def intervention(
        self,
        session_id: str,
        action: str,
        *,
        reason: str | None = None,
        elapsed_seconds: float | None = None,
        with_voice_guide: bool = False,
    ) -> dict:
        view = self.manager.get(session_id).intervention(
            InterventionAction(action),
            reason=reason,
            elapsed_seconds=elapsed_seconds,
            with_voice_guide=with_voice_guide,
        )
        return view.model_dump(mode="json")

    def baseline_self_report(self, session_id: str, payload: dict) -> dict:
        request = BaselineSelfReportRequest.model_validate(payload)
        return self.manager.get(session_id).submit_baseline_self_report(request).model_dump(mode="json")

    def self_report(self, session_id: str, payload: dict) -> dict:
        request = SelfReportRequest.model_validate(payload)
        return self.manager.get(session_id).submit_self_report(request).model_dump(mode="json")

    def close(self, session_id: str) -> dict:
        return self.manager.get(session_id).close().model_dump(mode="json")

    def emotion(self, session_id: str) -> dict:
        return self.manager.get(session_id).emotion_view()

    def recommendation(self, session_id: str, limit: int = 3) -> dict:
        session = self.manager.get(session_id)
        if session.emotion is None:
            return {
                "sessionId": session_id,
                "available": False,
                "reason": "基线未建立或数据不可用，不做推荐",
                "disclaimer": disclaimer(),
            }
        result = recommend_audio(
            session.emotion,
            session.settings,
            limit=max(1, min(int(limit), 10)),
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

    def outcome(self, session_id: str) -> dict:
        return self.manager.get(session_id).outcome_view()

    def log(self, session_id: str) -> dict:
        events = self.manager.store.read(session_id)
        if not events:
            raise MockDriveError(f"会话日志为空：{session_id}")
        return {"sessionId": session_id, "count": len(events), "events": events}

    def trace(self, session_id: str) -> dict:
        return self.manager.trace(session_id)

    def push_ppg(self, packet: dict) -> dict:
        frame = to_frame(PPGPacket.model_validate(packet))
        accepted = self.manager.ppg_hub.push(frame, time.monotonic())
        return {"accepted": accepted, **device_status(self.manager.ppg_hub)}

    def ppg_status(self) -> dict:
        return device_status(self.manager.ppg_hub)

    def push_frame(self, frame: dict) -> dict:
        request = VitalFrame.model_validate(frame)
        accepted = self.manager.hub.push(request, time.monotonic())
        return {
            "accepted": accepted,
            "duplicate": not accepted,
            "reason": None if accepted else "时间戳未递增，按重复包丢弃",
            "serverTime": round(time.monotonic(), 3),
            "source": self.manager.hub.status(),
        }

    def source_status(self) -> dict:
        return self.manager.hub.status()


class HttpAdapter:
    """通过真实 HTTP 路由驱动（TestClient / httpx.Client / 已启动的 uvicorn）。"""

    def __init__(self, client: Any, *, token: str | None = None, timeout: float = 30.0) -> None:
        self.client = client
        self.token = token
        self.timeout = timeout

    def _request(self, method: str, path: str, *, expect_status: int = 200, **kwargs: Any):
        headers = dict(kwargs.pop("headers", None) or {})
        if self.token:
            headers.setdefault("Authorization", f"Bearer {self.token}")
        request_kwargs: dict[str, Any] = {"headers": headers or None, **kwargs}
        # Starlette TestClient 不接受/会警告 timeout 参数；真实 httpx.Client 才传。
        if self.timeout is not None and type(self.client).__name__ != "TestClient":
            request_kwargs["timeout"] = self.timeout
        response = self.client.request(method, path, **request_kwargs)
        if response.status_code != expect_status:
            body = getattr(response, "text", "")
            raise MockDriveError(f"{method} {path} -> {response.status_code}: {body[:300]}")
        return response

    def _json(self, method: str, path: str, **kwargs: Any) -> Any:
        return self._request(method, path, **kwargs).json()

    def create_session(self, payload: dict, session_id: str | None = None) -> dict:
        return self._json("POST", "/api/sessions", json=payload)

    def start(self, session_id: str) -> dict:
        return self._json("POST", f"/api/sessions/{session_id}/start")

    def tick(self, session_id: str, dt: float = 1.0) -> dict:
        return self._json("POST", f"/api/sessions/{session_id}/tick", json={"dt": dt})

    def get(self, session_id: str) -> dict:
        return self._json("GET", f"/api/sessions/{session_id}")

    def intervention(
        self,
        session_id: str,
        action: str,
        *,
        reason: str | None = None,
        elapsed_seconds: float | None = None,
        with_voice_guide: bool = False,
    ) -> dict:
        payload: dict[str, Any] = {"action": action, "withVoiceGuide": with_voice_guide}
        if reason is not None:
            payload["reason"] = reason
        if elapsed_seconds is not None:
            payload["elapsedSeconds"] = elapsed_seconds
        return self._json("POST", f"/api/sessions/{session_id}/intervention", json=payload)

    def baseline_self_report(self, session_id: str, payload: dict) -> dict:
        return self._json(
            "POST", f"/api/sessions/{session_id}/baseline-self-report", json=payload
        )

    def self_report(self, session_id: str, payload: dict) -> dict:
        return self._json("POST", f"/api/sessions/{session_id}/self-report", json=payload)

    def close(self, session_id: str) -> dict:
        return self._json("POST", f"/api/sessions/{session_id}/close")

    def emotion(self, session_id: str) -> dict:
        return self._json("GET", f"/api/sessions/{session_id}/emotion")

    def recommendation(self, session_id: str, limit: int = 3) -> dict:
        return self._json(
            "GET", f"/api/sessions/{session_id}/recommendation", params={"limit": limit}
        )

    def outcome(self, session_id: str) -> dict:
        return self._json("GET", f"/api/sessions/{session_id}/outcome")

    def log(self, session_id: str) -> dict:
        return self._json("GET", f"/api/sessions/{session_id}/log")

    def trace(self, session_id: str) -> dict:
        return self._json("GET", f"/api/sessions/{session_id}/trace")

    def push_ppg(self, packet: dict) -> dict:
        return self._json("POST", "/api/ppg/realtime", json=packet)

    def ppg_status(self) -> dict:
        return self._json("GET", "/api/devices/ppg")

    def push_frame(self, frame: dict) -> dict:
        return self._json("POST", "/api/frames", json=frame)

    def push_frames(self, frames: list[dict]) -> dict:
        return self._json("POST", "/api/frames/batch", json=frames)

    def source_status(self) -> dict:
        return self._json("GET", "/api/source")

    # ---- 其余前端接口（smoke / 脚本可用） ----
    def health(self) -> dict:
        return self._json("GET", "/api/health")

    def scenarios(self) -> list[dict]:
        return self._json("GET", "/api/scenarios")["items"]

    def login(self, code: str, nickname: str | None = None, device_id: str | None = None) -> dict:
        return self._json(
            "POST",
            "/api/auth/wechat",
            json={"code": code, "nickname": nickname, "deviceId": device_id},
        )

    def records(self, token: str | None = None) -> list[dict]:
        old = self.token
        if token is not None:
            self.token = token
        try:
            return self._json("GET", "/api/records")["items"]
        finally:
            self.token = old

    def save_record(self, record: dict, token: str | None = None) -> dict:
        old = self.token
        if token is not None:
            self.token = token
        try:
            return self._json("POST", "/api/records", json=record)
        finally:
            self.token = old

    def questionnaire_plan(self, answers: dict) -> dict:
        return self._json("POST", "/api/questionnaire-plan", json=answers)

    def report_pdf(self, record: dict) -> bytes:
        return self._request("POST", "/api/reports/pdf", json=record).content


# --------------------------------------------------------------------------- #
# 流程脚本
# --------------------------------------------------------------------------- #
@dataclass
class Check:
    name: str
    ok: bool
    detail: str = ""

    def to_dict(self) -> dict:
        return {"name": self.name, "ok": self.ok, "detail": self.detail}


@dataclass
class FlowOutcome:
    key: str
    title: str
    kind: str
    description: str
    session_id: str | None
    state: str | None
    clock: float | None
    emotion: str | None
    recommendation_audio_id: str | None
    trend: str | None
    outcome_verdict: str | None
    outcome_conclusive: bool | None
    checks: list[Check]
    played_audio: list[dict] = field(default_factory=list)
    view: dict | None = None

    @property
    def passed(self) -> bool:
        return all(check.ok for check in self.checks)

    @property
    def failed(self) -> list[str]:
        return [
            f"{check.name}: {check.detail}" if check.detail else check.name
            for check in self.checks
            if not check.ok
        ]

    def summary(self, *, include_checks: bool = True) -> dict:
        data = {
            "key": self.key,
            "kind": self.kind,
            "title": self.title,
            "description": self.description,
            "sessionId": self.session_id,
            "state": self.state,
            "clock": self.clock,
            "emotion": self.emotion,
            "recommendationAudioId": self.recommendation_audio_id,
            "trend": self.trend,
            "outcomeVerdict": self.outcome_verdict,
            "outcomeConclusive": self.outcome_conclusive,
            "passed": self.passed,
            "failed": self.failed,
            "checkCount": len(self.checks),
        }
        if include_checks:
            data["checks"] = [check.to_dict() for check in self.checks]
        return data


def _base_payload(scenario: str, **overrides: Any) -> dict:
    payload: dict[str, Any] = {
        "scenario": scenario,
        "demoMode": True,
        "sourceMode": "simulation",
        "dataMode": "simulated_device",
        "seed": FLOW_SEED,
        "soundscapeId": "mock-scene",
        "soundscapeVersion": "mock-v1",
        "operator": "mock-tool",
        "backgroundKind": "nature",
        "backgroundVolume": 0.22,
    }
    payload.update(overrides)
    return payload


class _Flow:
    """单个流程的薄封装：记录检查点、最终视图与已播放音频。"""

    def __init__(
        self,
        adapter: Any,
        key: str,
        seed: int,
        session_id: str | None = None,
        payload_overrides: dict | None = None,
        record_mode: bool = False,
    ) -> None:
        self.a = adapter
        self.key = key
        self.seed = seed
        self.sid = session_id
        self.overrides = dict(payload_overrides or {})
        # record_mode=True 时按小程序真实调用方式驱动（demoMode=False + totalSeconds），
        # 这样体验记录里才有 heartRateTimeline / tensionTimeline 曲线。
        self.record_mode = record_mode
        self.view: dict | None = None
        self.checks: list[Check] = []
        self.played_audio: list[dict] = []
        self._ppg_ts = time.time() - 1.0
        self._frame_base_ms = int(time.time() * 1000)
        self._frame_seq = 0

    # ---- 断言 ----
    def check(self, name: str, condition: Any, detail: Any = "") -> bool:
        ok = bool(condition)
        self.checks.append(Check(name, ok, "" if ok else str(detail)))
        return ok

    # ---- 会话操作 ----
    def create(self, payload: dict, **overrides: Any) -> dict:
        data = {**payload, **self.overrides, **overrides}
        data["seed"] = self.seed
        view = self.a.create_session(data, session_id=self.sid)
        self.sid = view["id"]
        self.view = view
        return view

    def start(self) -> dict:
        self.view = self.a.start(self.sid)
        return self.view

    def tick(self, dt: float = 1.0) -> dict:
        self.view = self.a.tick(self.sid, dt)
        return self.view

    def ticks(self, count: int, dt: float = 1.0) -> dict:
        view = self.view
        for _ in range(max(0, int(count))):
            view = self.a.tick(self.sid, dt)
        self.view = view
        return view

    def until(self, predicate, limit: int = 240, dt: float = 1.0) -> tuple[dict, bool]:
        view = self.view
        for _ in range(limit):
            view = self.a.tick(self.sid, dt)
            self.view = view
            if predicate(view):
                return view, True
        return view, False

    def _remember_played(self, view: dict) -> None:
        audio_id = view.get("recommendedAudioId")
        if not audio_id or any(item.get("audioId") == audio_id for item in self.played_audio):
            return
        title = None
        try:
            item = load_catalog().items.get(audio_id)
            if item is not None:
                title = item.title
        except Exception:  # pragma: no cover - 目录缺失时退回编号
            title = None
        if not title:
            for candidate in view.get("recommendations") or []:
                if candidate.get("audioId") == audio_id:
                    title = candidate.get("title")
                    break
        self.played_audio.append(
            {
                "audioId": audio_id,
                "title": title or audio_id,
                "audioVersion": view.get("recommendedAudioVersion"),
                "at": round(float(view.get("clock") or 0.0), 2),
            }
        )

    def action(self, action: str, **kwargs: Any) -> dict:
        self.view = self.a.intervention(self.sid, action, **kwargs)
        return self.view

    def accept(self, **kwargs: Any) -> dict:
        view = self.action("accept", **kwargs)
        self._remember_played(view)
        return view

    def baseline_self_report(self, payload: dict) -> dict:
        self.view = self.a.baseline_self_report(self.sid, payload)
        return self.view

    def self_report(self, payload: dict) -> dict:
        self.view = self.a.self_report(self.sid, payload)
        return self.view

    def close(self) -> dict:
        self.view = self.a.close(self.sid)
        return self.view

    def emotion(self) -> dict:
        return self.a.emotion(self.sid)

    def recommendation(self, limit: int = 3) -> dict:
        return self.a.recommendation(self.sid, limit=limit)

    def outcome(self) -> dict:
        return self.a.outcome(self.sid)

    # ---- PPG / 雷达辅助 ----
    def ppg_packet(
        self,
        *,
        hr: float = 72.0,
        hrv: float = 40.0,
        quality: float = 95.0,
        spo2: float = 98.0,
        state: str = "ok",
    ) -> dict:
        # 保持严格递增且不超前于真实时钟 2 秒以上（适配快速驱动）。
        self._ppg_ts = max(time.time(), self._ppg_ts + 0.001)
        return {
            "ts": self._ppg_ts,
            "state": state,
            "hr": hr,
            "hrv": {"rmssd": hrv, "window_sec": 60, "beats": 65},
            "signal": {"quality": quality},
            "device": {"hr": hr, "spo2": spo2},
        }

    def push_ppg(self, **kwargs: Any) -> dict:
        return self.a.push_ppg(self.ppg_packet(**kwargs))

    def radar_frame(self, heart_rate: float = 70.0, **overrides: Any) -> dict:
        self._frame_seq += 1
        frame: dict[str, Any] = {
            "timestamp": self._frame_base_ms + self._frame_seq * 1000,
            "sourceMode": "radar",
            "heartRateBpm": heart_rate,
            "motionLevel": 0.05,
            "signalQuality": 95.0,
            "deviceStatus": "connected",
            "fieldSources": {"heartRateBpm": "radar"},
        }
        frame.update(overrides)
        return frame


def _check_suggested(
    f: _Flow,
    view: dict,
    emotion: str,
    folder: str,
    beat_band: str,
) -> None:
    """校验建议时刻的情绪与推荐。

    说明：当前 ``audio_catalog.json`` 的 ``emotion`` 字段与拍频分区是交叉命名的
    （13-30Hz=beta 标为 down、0.5-4Hz=delta 标为 high），推荐在会话中按
    ``targetBeatBand`` 过滤，所以这里断言对前端可见且稳定的 ``folder`` /
    ``beatBand`` / 可播放字段，不断言目录的 ``emotion`` 标签含义。
    """
    f.check("emotion at suggestion", view.get("emotionLabel") == emotion, view.get("emotionLabel"))
    f.check("emotion needs sound", view.get("emotionPlaySound") is True, view.get("emotionPlaySound"))
    f.check("suggest reason present", bool(view.get("suggestReason")), view.get("suggestReason"))
    locked = view.get("recommendations") or []
    f.check("view recommendations locked", len(locked) >= 1, len(locked))
    f.check("view recommendedAudioId", bool(view.get("recommendedAudioId")), view.get("recommendedAudioId"))
    if locked:
        top = locked[0]
        f.check("locked recommendation folder", top.get("folder") == folder, top.get("folder"))
        f.check("locked recommendation beatBand", top.get("beatBand") == beat_band, top.get("beatBand"))
        if len(locked) >= 2:
            f.check(
                "locked recommendation items are distinct audio",
                locked[0].get("audioId") != locked[1].get("audioId"),
                [item.get("audioId") for item in locked[:2]],
            )
        playback = top.get("playback") or {}
        f.check(
            "locked recommendation playable",
            bool(top.get("fileUrl")) and playback.get("volume", 0) > 0,
            f"fileUrl={top.get('fileUrl')} playback={playback}",
        )
        f.check(
            "view recommendedAudioId matches top item",
            view.get("recommendedAudioId") == top.get("audioId"),
            f"{view.get('recommendedAudioId')} vs {top.get('audioId')}",
        )
    rec = f.recommendation(limit=2)
    f.check("recommendation endpoint available", rec.get("available") is True, rec.get("available"))
    endpoint_items = rec.get("items") or []
    f.check("recommendation endpoint items non-empty", len(endpoint_items) >= 1, len(endpoint_items))
    if len(endpoint_items) >= 2:
        f.check(
            "recommendation endpoint items are distinct audio",
            endpoint_items[0].get("audioId") != endpoint_items[1].get("audioId"),
            [item.get("audioId") for item in endpoint_items[:2]],
        )


def _flow_steady(f: _Flow) -> None:
    view = f.create(_base_payload("steady"))
    f.check("created idle", view["state"] == "idle", view["state"])
    view = f.start()
    f.check("started baseline_collecting", view["state"] == "baseline_collecting", view["state"])
    view = f.baseline_self_report({"tension": 5, "comfort": 4})
    f.check(
        "baseline self report stored",
        (view.get("baselineSelfReport") or {}).get("tension") == 5,
        view.get("baselineSelfReport"),
    )
    suggested = False
    for _ in range(50):
        view = f.tick(1.0)
        if view["state"] == "relaxation_suggested":
            suggested = True
    f.check("never suggests", not suggested and view["suggestionCount"] == 0, view["suggestionCount"])
    f.check("baseline ready", view["baselineReady"] is True, view["baselineReady"])
    f.check("in steady state", view["state"] == "steady", view["state"])
    f.check("emotion calm", view["emotionLabel"] == "calm", view["emotionLabel"])
    f.check("calm does not play sound", view["emotionPlaySound"] is False, view["emotionPlaySound"])
    f.check(
        "no recommendation for calm",
        not view["recommendations"] and view["recommendedAudioId"] is None,
        view.get("recommendedAudioId"),
    )
    f.check("quality gate ok", view["qualityGate"] == "ok", view["qualityGate"])
    emo = f.emotion()
    f.check("emotion endpoint available", emo.get("available") is True, emo.get("available"))
    f.check("emotion endpoint calm", (emo.get("emotion") or {}).get("label") == "calm", emo.get("emotion"))
    rec = f.recommendation()
    f.check(
        "recommendation endpoint empty for calm",
        rec.get("available") is True and rec.get("items") == [],
        rec,
    )
    view = f.close()
    f.check("closed ended", view["state"] == "ended", view["state"])
    f.check(
        "closed without playback -> not_attempted",
        view["outcomeVerdict"] == "not_attempted",
        view.get("outcomeVerdict"),
    )


def _record_total_seconds_flow(
    f: _Flow,
    scenario_key: str,
    final_emotion: str,
    stop_after: int,
) -> None:
    """按小程序 ``createSession`` 的入参（demoMode=False + totalSeconds）完整跑一场。

    用途：生成带完整 ``heartRateTimeline`` / ``tensionTimeline`` 的体验记录。
    行为完全由真实状态机产生：180s 基线结束即给建议（此时心率仍平稳，推荐
    calm 的 8-13Hz 拍频音频）→ accept → 播放 ``stop_after`` 秒 → 用户 stop →
    30s 复测 → 自评结束。
    """
    view = f.create(_base_payload(scenario_key, demoMode=False, totalSeconds=780))
    f.check("record: totalSeconds stored", view.get("totalSeconds") == 780, view.get("totalSeconds"))
    view = f.start()
    view = f.ticks(180)
    f.check(
        "record: 180s baseline -> relaxation_suggested",
        view["state"] == "relaxation_suggested" and view["baselineReady"] is True,
        f"{view['state']}/{view['baselineReady']}",
    )
    f.check("record: suggestion at baseline completion", view["suggestionCount"] == 1, view.get("suggestionCount"))
    f.check(
        "record: heartRateTimeline samples during baseline",
        len(view.get("heartRateTimeline") or []) == 180,
        len(view.get("heartRateTimeline") or []),
    )
    f.check("record: initial recommendation playable", bool(view.get("recommendedAudioId")), view.get("recommendedAudioId"))
    view = f.baseline_self_report({"tension": 7, "comfort": 3})
    f.check(
        "record: baseline self report stored",
        (view.get("baselineSelfReport") or {}).get("tension") == 7,
        view.get("baselineSelfReport"),
    )
    view = f.accept()
    f.check("record: accepted -> intervention_running", view["state"] == "intervention_running", view["state"])
    f.check("record: accepted audio remembered", bool(f.played_audio), f.played_audio)
    view = f.ticks(stop_after)
    f.check(
        "record: playback keeps recording heart rate",
        view["state"] == "intervention_running"
        and len(view.get("heartRateTimeline") or []) >= 180 + stop_after,
        f"{view['state']}/{len(view.get('heartRateTimeline') or [])}",
    )
    view = f.action("stop", reason="mock: 用户主动停止")
    f.check("record: stop -> post_session", view["state"] == "post_session", view["state"])
    view, trended = f.until(lambda item: item.get("trend") is not None, limit=60)
    f.check(
        "record: post-session retest computes trend",
        trended and view.get("trend") == "未观察到明显变化",
        f"trend={view.get('trend')} clock={view.get('clock')}",
    )
    view = f.self_report({"tension": 4, "comfort": 6, "willingness": 7})
    f.check("record: self report -> ended", view["state"] == "ended", view["state"])
    f.check("record: outcome computed", view.get("outcomeVerdict") == "no_clear_change", view.get("outcomeVerdict"))
    f.check("record: final emotion in scenario band", view.get("emotionLabel") == final_emotion, view.get("emotionLabel"))
    f.check(
        "record: experience timelines populated for records/PDF",
        len(view.get("heartRateTimeline") or []) >= 250 and len(view.get("tensionTimeline") or []) >= 4,
        f"hr={len(view.get('heartRateTimeline') or [])} tension={len(view.get('tensionTimeline') or [])}",
    )


def _flow_sustained(
    f: _Flow,
    scenario_key: str,
    emotion: str,
    folder: str,
    beat_band: str,
    alert_text: str,
) -> None:
    if f.record_mode:
        _record_total_seconds_flow(f, scenario_key, final_emotion=emotion, stop_after=100)
        return
    view = f.create(_base_payload(scenario_key))
    view = f.start()
    view = f.baseline_self_report({"tension": 7, "comfort": 3})
    f.check(
        "baseline self report stored",
        (view.get("baselineSelfReport") or {}).get("tension") == 7,
        view.get("baselineSelfReport"),
    )
    view, ok = f.until(lambda item: item["state"] == "relaxation_suggested", limit=240)
    f.check("reached relaxation_suggested", ok, f"state={view['state']} clock={view['clock']}")
    if ok:
        _check_suggested(f, view, emotion, folder, beat_band)
    view = f.accept()
    f.check("accepted -> intervention_running", view["state"] == "intervention_running", view["state"])
    f.check(
        "continuousPlaybackUntilStopped exposed",
        view["continuousPlaybackUntilStopped"] is True,
        view["continuousPlaybackUntilStopped"],
    )
    f.check("played audio remembered", bool(f.played_audio), f.played_audio)
    view = f.ticks(70)
    f.check("still running after 70s", view["state"] == "intervention_running", view["state"])
    f.check(
        "medical alert active after threshold",
        view["medicalAlertActive"] is True and view["medicalAlertText"] == alert_text,
        f"active={view['medicalAlertActive']} text={view['medicalAlertText']} elapsed={view['medicalAlertElapsed']}",
    )
    f.check(
        "medical alert elapsed reaches threshold",
        (view.get("medicalAlertElapsed") or 0) >= (view.get("medicalAlertSeconds") or 0),
        view.get("medicalAlertElapsed"),
    )
    view, retesting = f.until(lambda item: item["state"] == "intervention_retesting", limit=150)
    f.check("periodic retest entered at 180s", retesting, f"state={view['state']} clock={view['clock']}")
    f.check("continuousRetestSeconds exposed", view.get("continuousRetestSeconds") == 10.0, view.get("continuousRetestSeconds"))
    view, resumed = f.until(lambda item: item["state"] == "intervention_running", limit=30)
    f.check("returns to intervention_running after retest", resumed, view["state"])
    f.check(
        "continuous retest sampled heart rate",
        (view.get("continuousRetestSamples") or 0) > 0,
        view.get("continuousRetestSamples"),
    )
    f.check("does not auto-finish", view["suggestionCount"] == 1, view.get("suggestionCount"))
    view = f.action("stop", reason="mock: 用户主动停止")
    f.check("stop -> post_session", view["state"] == "post_session", view["state"])
    before = f.outcome()
    f.check("outcome pending before self-report", before.get("outcome") is None, before.get("outcome"))
    view, trended = f.until(lambda item: item.get("trend") is not None, limit=30)
    f.check(
        "trend computed after retest window",
        trended and view.get("trend") == "未观察到明显变化",
        f"trend={view.get('trend')} clock={view['clock']}",
    )
    view = f.self_report({"tension": 4, "comfort": 6, "willingness": 7, "discomfort": ""})
    f.check("self report -> ended", view["state"] == "ended", view["state"])
    f.check("outcome no_clear_change", view["outcomeVerdict"] == "no_clear_change", view.get("outcomeVerdict"))
    f.check("simulated outcome inconclusive", view["outcomeConclusive"] is False, view.get("outcomeConclusive"))
    f.check("simulated outcome needsFollowUp false", view["needsFollowUp"] is False, view.get("needsFollowUp"))
    f.check("outcome reasons present", bool(view.get("outcomeReasons")), view.get("outcomeReasons"))
    comparison = view.get("selfReportComparison") or {}
    f.check(
        "self report comparison computed",
        comparison.get("available") is True
        and comparison.get("tensionChange") == -3
        and comparison.get("comfortChange") == 3,
        comparison,
    )
    detail = f.outcome()
    f.check(
        "outcome endpoint verdict",
        (detail.get("outcome") or {}).get("verdict") == "no_clear_change",
        detail.get("outcome"),
    )
    f.check(
        "persistent negative flagged",
        (detail.get("outcome") or {}).get("persistentNegative") is True,
        (detail.get("outcome") or {}).get("persistentNegative"),
    )


def _flow_high_recover(f: _Flow) -> None:
    if f.record_mode:
        _record_total_seconds_flow(f, "high_recover_after_playback", final_emotion="calm", stop_after=60)
        return
    view = f.create(_base_payload("high_recover_after_playback"))
    view = f.start()
    view = f.baseline_self_report({"tension": 8, "comfort": 2})
    view, ok = f.until(lambda item: item["state"] == "relaxation_suggested", limit=240)
    f.check("reached relaxation_suggested", ok, f"state={view['state']} clock={view['clock']}")
    if ok:
        _check_suggested(f, view, "agitated", "13-30Hz拍频", "beta")
    view = f.accept()
    f.check("accepted -> intervention_running", view["state"] == "intervention_running", view["state"])
    view, ended_play = f.until(lambda item: item["state"] == "post_session", limit=80)
    f.check("auto playback finished -> post_session", ended_play, f"state={view['state']} clock={view['clock']}")
    view, steadier = f.until(lambda item: item.get("trend") == "趋势更平稳", limit=200)
    f.check("recovery reaches trend 趋势更平稳", steadier, f"trend={view.get('trend')} clock={view['clock']}")
    f.check("emotion calm after recovery", view.get("emotionLabel") == "calm", view.get("emotionLabel"))
    latest = view.get("latestFrame") or {}
    bpm = latest.get("heartRateBpm")
    f.check(
        "heart rate back in 60-100 band",
        isinstance(bpm, (int, float)) and 60 <= bpm <= 100,
        bpm,
    )
    view = f.self_report({"tension": 3, "comfort": 7, "willingness": 8})
    f.check("self report -> ended", view["state"] == "ended", view["state"])
    f.check("outcome improved", view["outcomeVerdict"] == "improved", view.get("outcomeVerdict"))
    f.check(
        "simulated improved is inconclusive and no follow-up",
        view["outcomeConclusive"] is False and view["needsFollowUp"] is False,
        f"{view.get('outcomeConclusive')}/{view.get('needsFollowUp')}",
    )


def _flow_low_recover(f: _Flow) -> None:
    if f.record_mode:
        _record_total_seconds_flow(f, "low_recover_after_playback", final_emotion="calm", stop_after=80)
        return
    view = f.create(_base_payload("low_recover_after_playback"))
    view = f.start()
    view = f.baseline_self_report({"tension": 4, "comfort": 5})
    view, ok = f.until(lambda item: item["state"] == "relaxation_suggested", limit=240)
    f.check("reached relaxation_suggested", ok, f"state={view['state']} clock={view['clock']}")
    if ok:
        _check_suggested(f, view, "low", "0.5-4Hz拍频", "delta")
    view = f.accept()
    f.check("accepted -> intervention_running", view["state"] == "intervention_running", view["state"])
    view, ended_play = f.until(lambda item: item["state"] == "post_session", limit=80)
    f.check("auto playback finished -> post_session", ended_play, f"state={view['state']} clock={view['clock']}")
    view, trended = f.until(lambda item: item.get("trend") is not None, limit=60)
    f.check("trend computed after retest window", trended, f"clock={view['clock']}")
    view = f.ticks(90)
    f.check("emotion calm after recovery", view.get("emotionLabel") == "calm", view.get("emotionLabel"))
    latest = view.get("latestFrame") or {}
    bpm = latest.get("heartRateBpm")
    f.check(
        "heart rate back in 60-100 band",
        isinstance(bpm, (int, float)) and 60 <= bpm <= 100,
        bpm,
    )
    f.check(
        "trend is an allowed label",
        view.get("trend") in ("趋势更平稳", "未观察到明显变化"),
        view.get("trend"),
    )
    view = f.self_report({"tension": 3, "comfort": 7, "willingness": 8})
    f.check("self report -> ended", view["state"] == "ended", view["state"])
    f.check(
        "outcome verdict computed for low recovery",
        view["outcomeVerdict"] in ("improved", "no_clear_change"),
        view.get("outcomeVerdict"),
    )
    f.check(
        "simulated outcome inconclusive and no follow-up",
        view["outcomeConclusive"] is False and view["needsFollowUp"] is False,
        f"{view.get('outcomeConclusive')}/{view.get('needsFollowUp')}",
    )


def _flow_unavailable(
    f: _Flow,
    scenario_key: str,
    gate: str,
    gate_title: str,
    rating_message: str | None,
) -> None:
    view = f.create(_base_payload(scenario_key))
    view = f.start()
    view, unavailable = f.until(lambda item: item["state"] == "data_unavailable", limit=140)
    f.check("reached data_unavailable", unavailable, f"state={view['state']} clock={view['clock']}")
    view = f.ticks(20)
    f.check("stays data_unavailable", view["state"] == "data_unavailable", view["state"])
    f.check("qualityGate", view["qualityGate"] == gate, view["qualityGate"])
    f.check("qualityGateTitle", view["qualityGateTitle"] == gate_title, view["qualityGateTitle"])
    if rating_message is not None:
        f.check("judgementName", view["judgementName"] == "不可判定场景", view["judgementName"])
        f.check("ratingMessage exact", view["ratingMessage"] == rating_message, view["ratingMessage"])
        f.check("qualityReason exact", view["qualityReason"] == rating_message, view["qualityReason"])
    else:
        f.check("motion scenario keeps judgementName empty", view["judgementName"] is None, view["judgementName"])
        f.check("motion scenario keeps ratingMessage empty", view["ratingMessage"] is None, view["ratingMessage"])
    f.check(
        "no emotion or recommendation when unavailable",
        view["emotionLabel"] is None and not view["recommendations"],
        f"{view['emotionLabel']}/{view['recommendations']}",
    )
    f.check("no suggestion", view["suggestionCount"] == 0, view["suggestionCount"])
    emo = f.emotion()
    f.check(
        "emotion endpoint unavailable",
        emo.get("available") is False and emo.get("emotion") is None,
        emo.get("available"),
    )
    rec = f.recommendation()
    f.check("recommendation endpoint unavailable", rec.get("available") is False, rec.get("available"))
    view = f.close()
    f.check("closed ended", view["state"] == "ended", view["state"])
    f.check("closed outcome not_attempted", view["outcomeVerdict"] == "not_attempted", view.get("outcomeVerdict"))


def _flow_decline(f: _Flow) -> None:
    view = f.create(_base_payload("heart_rate_high"))
    view = f.start()
    view, ok = f.until(lambda item: item["state"] == "relaxation_suggested", limit=240)
    f.check("reached relaxation_suggested", ok, f"state={view['state']} clock={view['clock']}")
    if ok:
        _check_suggested(f, view, "agitated", "13-30Hz拍频", "beta")
    view = f.action("decline", reason="mock: 暂不播放")
    f.check("decline -> steady", view["state"] == "steady", view["state"])
    f.check("suggestionCount stays 1", view["suggestionCount"] == 1, view["suggestionCount"])
    view = f.ticks(80)
    f.check(
        "silenced: no second suggestion",
        view["suggestionCount"] == 1 and view["state"] == "steady",
        f"{view['suggestionCount']}/{view['state']}",
    )
    view = f.close()
    f.check("closed ended", view["state"] == "ended", view["state"])
    f.check("declined -> not_attempted", view["outcomeVerdict"] == "not_attempted", view.get("outcomeVerdict"))
    detail = f.outcome()
    f.check("outcome played=false", detail.get("played") is False, detail.get("played"))


def _flow_voice_guide(f: _Flow) -> None:
    view = f.create(_base_payload("high_recover_after_playback"))
    view = f.start()
    view, ok = f.until(lambda item: item["state"] == "relaxation_suggested", limit=240)
    f.check("reached relaxation_suggested", ok, f"state={view['state']}")
    if ok:
        _check_suggested(f, view, "agitated", "13-30Hz拍频", "beta")
    view = f.accept(with_voice_guide=True)
    f.check(
        "accept withVoiceGuide -> intervention_guiding",
        view["state"] == "intervention_guiding",
        view["state"],
    )
    view = f.ticks(30)
    f.check(
        "voice guide does not advance bowl clock",
        view["state"] == "intervention_guiding" and view["interventionElapsed"] == 0.0,
        f"{view['state']}/{view.get('interventionElapsed')}",
    )
    view = f.action("resume")
    f.check("resume -> intervention_running", view["state"] == "intervention_running", view["state"])
    view = f.tick(1.0)
    f.check("bowl clock starts after guide", view["interventionElapsed"] == 1.0, view.get("interventionElapsed"))
    view, ended_play = f.until(lambda item: item["state"] == "post_session", limit=80)
    f.check("playback finishes after guide", ended_play, f"state={view['state']} clock={view['clock']}")
    view, steadier = f.until(lambda item: item.get("trend") == "趋势更平稳", limit=240)
    f.check("recovery reaches 趋势更平稳", steadier, f"trend={view.get('trend')} clock={view['clock']}")
    view = f.self_report({"tension": 3, "comfort": 7})
    f.check("self report -> ended", view["state"] == "ended", view["state"])
    f.check("outcome improved", view["outcomeVerdict"] == "improved", view.get("outcomeVerdict"))


def _flow_pause_resume_stop(f: _Flow) -> None:
    view = f.create(_base_payload("high_recover_after_playback"))
    view = f.start()
    view, ok = f.until(lambda item: item["state"] == "relaxation_suggested", limit=240)
    f.check("reached relaxation_suggested", ok, f"state={view['state']}")
    if ok:
        _check_suggested(f, view, "agitated", "13-30Hz拍频", "beta")
    view = f.accept()
    f.check("accepted -> intervention_running", view["state"] == "intervention_running", view["state"])
    view = f.ticks(5)
    f.check("elapsed advances while playing", view["interventionElapsed"] == 5.0, view.get("interventionElapsed"))
    view = f.action("pause")
    f.check("pause keeps running state", view["state"] == "intervention_running", view["state"])
    view = f.ticks(6)
    f.check("paused does not advance elapsed", view["interventionElapsed"] == 5.0, view.get("interventionElapsed"))
    view = f.action("resume")
    view = f.ticks(2)
    f.check("resume advances elapsed", view["interventionElapsed"] == 7.0, view.get("interventionElapsed"))
    view = f.action("stop", reason="mock: 手动停止")
    f.check("stop -> post_session", view["state"] == "post_session", view["state"])
    view, trended = f.until(lambda item: item.get("trend") is not None, limit=40)
    f.check("trend computed after manual stop", trended, f"clock={view['clock']}")
    view = f.self_report({"tension": 4, "comfort": 6})
    f.check("self report -> ended", view["state"] == "ended", view["state"])
    f.check(
        "outcome computed & inconclusive",
        view["outcomeVerdict"] in ("improved", "no_clear_change")
        and view["outcomeConclusive"] is False
        and view["needsFollowUp"] is False,
        f"{view.get('outcomeVerdict')}/{view.get('outcomeConclusive')}/{view.get('needsFollowUp')}",
    )


def _flow_custom_duration(f: _Flow) -> None:
    view = f.create(_base_payload("heart_rate_high", demoMode=False, totalSeconds=600))
    f.check("totalSeconds stored", view.get("totalSeconds") == 600, view.get("totalSeconds"))
    view = f.start()
    view = f.ticks(179)
    f.check("baseline not ready before 180s", view["baselineReady"] is False, view["baselineReady"])
    points = view.get("heartRateTimeline") or []
    f.check("heart rate sampling in progress", len(points) == 179, len(points))
    first = points[0] if points else {}
    f.check(
        "timeline starts at 1s with dataMode source",
        first.get("at") == 1 and first.get("source") == "simulated_device",
        first,
    )
    view = f.tick(1.0)
    f.check(
        "180s baseline -> relaxation_suggested",
        view["state"] == "relaxation_suggested" and view["baselineReady"] is True,
        f"{view['state']}/{view['baselineReady']}",
    )
    f.check("suggestion generated at baseline completion", view["suggestionCount"] == 1, view["suggestionCount"])
    view = f.accept()
    f.check("accepted -> intervention_running", view["state"] == "intervention_running", view["state"])
    view, retesting = f.until(lambda item: item["state"] == "intervention_retesting", limit=200)
    f.check(
        "180s playback -> intervention_retesting",
        retesting and 360 <= float(view["clock"]) <= 400,
        f"{view['state']}/clock={view.get('clock')}",
    )
    view, ended = f.until(lambda item: item["state"] == "ended", limit=300)
    f.check("custom duration ends session", ended, view["state"])
    f.check("ends at totalSeconds (ticker tolerant)", 600 <= float(view["clock"]) <= 640, view["clock"])
    pts = view.get("heartRateTimeline") or []
    f.check(
        "heartRateTimeline stops before 600",
        len(pts) == 599 and all(point.get("at", 0) < 600 for point in pts),
        len(pts),
    )
    f.check("tension timeline populated", bool(view.get("tensionTimeline")), len(view.get("tensionTimeline") or []))


def _flow_questionnaire_only(f: _Flow) -> None:
    view = f.create(
        _base_payload("steady", demoMode=False, dataMode="questionnaire", totalSeconds=240)
    )
    f.check("dataMode questionnaire stored", view.get("dataMode") == "questionnaire", view.get("dataMode"))
    view = f.start()
    view, suggested = f.until(lambda item: item["state"] == "relaxation_suggested", limit=200)
    f.check(
        "baseline completes at 180s under totalSeconds",
        suggested and float(view["clock"]) == 180.0,
        f"{view['state']}/{view['clock']}",
    )
    f.check(
        "no heart rate points in questionnaire mode",
        (view.get("heartRateTimeline") or []) == [],
        len(view.get("heartRateTimeline") or []),
    )
    view, ended = f.until(lambda item: item["state"] == "ended", limit=100)
    f.check("ends at totalSeconds 240", ended and 240 <= float(view["clock"]) <= 260, f"{view['state']}/{view['clock']}")
    f.check("tension timeline exists", bool(view.get("tensionTimeline")), len(view.get("tensionTimeline") or []))
    f.check("questionnaire stored on session", view.get("questionnaire") == f.overrides.get("questionnaire", {}), view.get("questionnaire"))


def _flow_ppg_real_device(f: _Flow) -> None:
    result = f.push_ppg(hr=72, hrv=40, quality=95)
    f.check("initial ppg packet accepted", result.get("accepted") is True, result.get("accepted"))
    status = f.a.ppg_status()
    f.check("ppg device online", status.get("connected") is True, status)
    f.check(
        "ppg signal usable & hrv ready",
        status.get("signalUsable") is True and status.get("hrvReady") is True,
        status,
    )
    f.check(
        "ppg status source fields",
        status.get("sourceMode") == "ppg" and status.get("dataMode") == "real_device",
        f"{status.get('sourceMode')}/{status.get('dataMode')}",
    )
    last = status.get("lastFrame") or {}
    f.check(
        "ppg lastFrame marked ppg",
        last.get("sourceMode") == "ppg"
        and (last.get("fieldSources") or {}).get("heartRateBpm") == "ppg",
        last.get("fieldSources"),
    )
    view = f.create(
        _base_payload(
            "steady",
            demoMode=False,
            sourceMode="ppg",
            dataMode="real_device",
            totalSeconds=600,
        )
    )
    f.check(
        "real_device ppg session created",
        view["sourceMode"] == "ppg" and view["dataMode"] == "real_device" and view["scenario"] == "steady",
        f"{view['sourceMode']}/{view['dataMode']}/{view['scenario']}",
    )
    f.check("real_device not marked simulated", view["dataIsSimulated"] is False, view["dataIsSimulated"])
    view = f.start()

    def ppg_tick(hr: float, hrv: float) -> dict:
        f.push_ppg(hr=hr, hrv=hrv, quality=95)
        return f.tick(1.0)

    for _ in range(180):
        view = ppg_tick(72, 40)
    f.check(
        "180s ppg baseline -> relaxation_suggested",
        view["state"] == "relaxation_suggested" and view["baselineReady"] is True,
        f"{view['state']}/{view['baselineReady']}",
    )
    center = view.get("baselineCenter") or {}
    f.check(
        "ppg baseline centers heart rate & hrv",
        "heartRateBpm" in center and "hrvRmssd" in center,
        center,
    )
    view = f.accept()
    f.check("accepted ppg playback", view["state"] == "intervention_running", view["state"])
    for _ in range(180):
        view = ppg_tick(90, 25)
    f.check(
        "periodic retest at 180s playback",
        view["state"] == "intervention_retesting",
        f"{view['state']} clock={view['clock']}",
    )
    for _ in range(40):
        view = ppg_tick(90, 25)
        if view["state"] == "intervention_running":
            break
    f.check("retest finishes -> intervention_running", view["state"] == "intervention_running", view["state"])
    emo = f.emotion()
    rec = emo.get("recommendation") or {}
    f.check("ppg retest updates target band to theta", rec.get("targetBeatBand") == "theta", rec.get("targetBeatBand"))
    view = f.action("stop", reason="mock: 停止播放")
    f.check("stop -> post_session", view["state"] == "post_session", view["state"])
    for _ in range(34):
        view = ppg_tick(90, 25)
    f.check(
        "post playback retest completes",
        view["state"] == "post_session" and view.get("trend") is not None,
        f"{view['state']}/{view.get('trend')}",
    )
    f.check("ppg retest trend computed", view.get("trend") == "未观察到明显变化", view.get("trend"))
    view = f.self_report({"tension": 4, "comfort": 6})
    f.check("self report -> ended", view["state"] == "ended", view["state"])
    f.check(
        "ppg outcome conclusive (backend treats ppg as real data)",
        view["outcomeVerdict"] == "no_clear_change" and view["outcomeConclusive"] is True,
        f"{view.get('outcomeVerdict')}/{view.get('outcomeConclusive')}",
    )
    f.check("ppg no-clear-change needs follow-up", view["needsFollowUp"] is True, view.get("needsFollowUp"))


def _flow_radar_source(f: _Flow) -> None:
    view = f.create(_base_payload("steady", sourceMode="radar"))
    f.check("radar source stored", view["sourceMode"] == "radar", view["sourceMode"])
    view = f.start()
    last_frame: dict | None = None
    for index in range(1, 31):
        frame = f.radar_frame(70.0)
        result = f.a.push_frame(frame)
        last_frame = frame
        if index == 1:
            f.check(
                "radar frame accepted",
                result.get("accepted") is True and (result.get("source") or {}).get("hasFrame") is True,
                result,
            )
        view = f.tick(1.0)
        if index == 5 and last_frame is not None:
            duplicate = f.a.push_frame(dict(last_frame))
            f.check(
                "duplicate radar frame rejected",
                duplicate.get("accepted") is False
                and duplicate.get("duplicate") is True
                and "重复" in (duplicate.get("reason") or ""),
                duplicate,
            )
    f.check(
        "radar session steady & calm",
        view["state"] == "steady" and view["emotionLabel"] == "calm",
        f"{view['state']}/{view['emotionLabel']}",
    )
    f.check("radar session not marked simulated", view["dataIsSimulated"] is False, view["dataIsSimulated"])
    latest = view.get("latestFrame") or {}
    f.check(
        "latestFrame is radar with radar source",
        latest.get("sourceMode") == "radar"
        and (latest.get("fieldSources") or {}).get("heartRateBpm") == "radar",
        latest.get("fieldSources"),
    )
    source = f.a.source_status()
    f.check(
        "source status tracks radar frames",
        source.get("hasFrame") is True
        and source.get("sourceMode") == "radar"
        and (source.get("received") or 0) >= 30,
        f"{source.get('sourceMode')}/{source.get('received')}/{source.get('droppedDuplicates')}",
    )
    f.check("duplicate frame counted", (source.get("droppedDuplicates") or 0) >= 1, source.get("droppedDuplicates"))
    view = f.close()
    f.check("closed ended", view["state"] == "ended", view["state"])


def _flow_generic_scenario(f: _Flow) -> None:
    """新增固定场景但尚未写专门脚本时的兜底：至少完整推进并校验基础字段。"""
    scenario = SCENARIOS[f.key]
    view = f.create(_base_payload(f.key))
    view = f.start()
    states: list[str] = []
    for _ in range(160):
        view = f.tick(1.0)
        if not states or states[-1] != view["state"]:
            states.append(view["state"])
        if view["state"] == "relaxation_suggested":
            if scenario.expected_emotions and view.get("emotionLabel"):
                f.check(
                    "emotion matches scenario expectation",
                    view["emotionLabel"] in scenario.expected_emotions,
                    view["emotionLabel"],
                )
            break
    f.check("session progressed", len(states) >= 2 and float(view["clock"]) > 0, f"states={states}")
    if scenario.judgement_name:
        f.check(
            "unjudgeable scenario reached data_unavailable",
            "data_unavailable" in states and view.get("judgementName") == scenario.judgement_name,
            f"states={states}",
        )
        if scenario.rating_message:
            f.check(
                "rating message preserved",
                view.get("ratingMessage") == scenario.rating_message,
                view.get("ratingMessage"),
            )
    view = f.close()
    f.check("closed ended", view["state"] == "ended", view["state"])


_FLOW_HANDLERS = {
    "steady": _flow_steady,
    "heart_rate_high": lambda f: _flow_sustained(
        f, "heart_rate_high", "agitated", "13-30Hz拍频", "beta", "心率偏高，请注意"
    ),
    "heart_rate_low": lambda f: _flow_sustained(
        f, "heart_rate_low", "low", "0.5-4Hz拍频", "delta", "心率偏低，请注意"
    ),
    "high_recover_after_playback": _flow_high_recover,
    "low_recover_after_playback": _flow_low_recover,
    "motion_artifact": lambda f: _flow_unavailable(f, "motion_artifact", "motion_artifact", "体动过强", None),
    "low_quality": lambda f: _flow_unavailable(
        f, "low_quality", "low_signal_quality", "不可判定场景", "本次评级未生成：输入信号不足"
    ),
    "disconnect": lambda f: _flow_unavailable(
        f, "disconnect", "device_not_connected", "不可判定场景", "本次评级未生成：数据没取全"
    ),
    "decline_after_suggestion": _flow_decline,
    "voice_guide_flow": _flow_voice_guide,
    "pause_resume_stop": _flow_pause_resume_stop,
    "custom_duration_flow": _flow_custom_duration,
    "questionnaire_only_flow": _flow_questionnaire_only,
    "ppg_real_device_flow": _flow_ppg_real_device,
    "radar_source_flow": _flow_radar_source,
}


def drive_flow(
    adapter: Any,
    flow_key: str,
    *,
    seed: int = FLOW_SEED,
    session_id: str | None = None,
    payload_overrides: dict | None = None,
    record_mode: bool = False,
) -> FlowOutcome:
    """驱动一个 mock 流程并返回结构化检查；不会因单项检查失败抛异常。"""
    if flow_key not in ALL_FLOWS and flow_key not in SCENARIOS:
        raise MockDriveError(f"未知 mock 流程：{flow_key}，可选：{', '.join(ALL_FLOWS)}")
    handler = _FLOW_HANDLERS.get(flow_key)
    if handler is None:
        handler = _flow_generic_scenario
    info = flow_info(flow_key)
    flow = _Flow(
        adapter,
        flow_key,
        seed,
        session_id=session_id,
        payload_overrides=payload_overrides,
        record_mode=record_mode,
    )
    try:
        handler(flow)
    except Exception as exc:  # noqa: BLE001 - 记录为失败检查，便于 CLI 报告
        flow.check("flow completed without error", False, f"{type(exc).__name__}: {exc}")
    view = flow.view or {}
    return FlowOutcome(
        key=flow_key,
        title=info["title"],
        kind=info["kind"],
        description=info["description"],
        session_id=flow.sid,
        state=view.get("state"),
        clock=view.get("clock"),
        emotion=view.get("emotionLabel"),
        recommendation_audio_id=view.get("recommendedAudioId"),
        trend=view.get("trend"),
        outcome_verdict=view.get("outcomeVerdict"),
        outcome_conclusive=view.get("outcomeConclusive"),
        checks=flow.checks,
        played_audio=flow.played_audio,
        view=flow.view,
    )


def drive_all_flows(
    adapter: Any,
    *,
    seed: int = FLOW_SEED,
    run_keys: Sequence[str] | None = None,
    session_id_factory=None,
) -> list[FlowOutcome]:
    keys = list(run_keys) if run_keys is not None else list(ALL_FLOWS)
    outcomes: list[FlowOutcome] = []
    for key in keys:
        session_id = session_id_factory(key) if session_id_factory else None
        outcomes.append(drive_flow(adapter, key, seed=seed, session_id=session_id))
    return outcomes


def format_flow_outcomes(outcomes: Iterable[FlowOutcome]) -> str:
    lines = []
    for outcome in outcomes:
        status = "PASS" if outcome.passed else "FAIL"
        lines.append(
            f"[{status}] {outcome.key:<30} state={outcome.state or '-':<22} "
            f"clock={outcome.clock if outcome.clock is not None else '-':<6} "
            f"emotion={outcome.emotion or '-':<8} checks={len(outcome.checks)}"
        )
        for failed in outcome.failed:
            lines.append(f"        - {failed}")
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# 种子计划 / 记录组装
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class MockRecordSpec:
    record_id: str
    user_key: str
    index: int
    recipe: RecordRecipe
    at_ms: int
    offset_ms: int
    questionnaire: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "recordId": self.record_id,
            "userKey": self.user_key,
            "index": self.index,
            "recipe": self.recipe.key,
            "dataMode": self.recipe.data_mode,
            "at": self.at_ms,
            "offsetMs": self.offset_ms,
            "flow": self.recipe.flow,
            "questionnaire": self.questionnaire,
        }


@dataclass(frozen=True)
class MockRunSpec:
    run_id: str
    flow_key: str
    session_id: str
    source: str  # "record" | "flow"
    record_id: str | None = None
    user_key: str | None = None
    payload_overrides: dict = field(default_factory=dict)
    record_mode: bool = False

    def to_dict(self) -> dict:
        return {
            "runId": self.run_id,
            "flowKey": self.flow_key,
            "sessionId": self.session_id,
            "source": self.source,
            "recordId": self.record_id,
            "userKey": self.user_key,
            "payloadOverrides": self.payload_overrides,
            "recordMode": self.record_mode,
        }


@dataclass
class MockSeedPlan:
    seed: int
    flow_seed: int
    now_ms: int
    user_defs: list[dict]
    records: list[MockRecordSpec]
    runs: list[MockRunSpec]


def make_seed_plan(
    seed: int,
    now_ms: int,
    users_count: int = 3,
    records_per_user: int = 4,
    flow_seed: int = FLOW_SEED,
) -> MockSeedPlan:
    if users_count < 1:
        raise ValueError("users 至少为 1")
    if records_per_user < 0:
        raise ValueError("records_per_user 不能为负")
    user_defs = user_blueprints(users_count)
    records: list[MockRecordSpec] = []
    runs: list[MockRunSpec] = []
    used_flow_keys: set[str] = set()
    day_ms = 86_400_000
    for user_index, user in enumerate(user_defs):
        for record_index in range(records_per_user):
            recipe = RECORD_RECIPES[(user_index + record_index) % len(RECORD_RECIPES)]
            record_id = f"mock-{seed}-{user['key']}-{record_index:02d}-{recipe.key}"
            offset_ms = (record_index + 1) * day_ms + user_index * 3_600_000 + (record_index + 1) * 7_000
            at_ms = int(now_ms) - offset_ms
            questionnaire = (
                build_questionnaire(seed, recipe.questionnaire_variant, record_index)
                if recipe.questionnaire_variant
                else {}
            )
            spec = MockRecordSpec(
                record_id=record_id,
                user_key=user["key"],
                index=record_index,
                recipe=recipe,
                at_ms=at_ms,
                offset_ms=offset_ms,
                questionnaire=questionnaire,
            )
            records.append(spec)
            if recipe.flow:
                session_id = "mock-" + _digest(seed, "record", user["key"], record_index, recipe.flow)
                overrides: dict[str, Any] = {
                    "questionnaire": questionnaire,
                    "backgroundKind": recipe.background_kind or "nature",
                }
                runs.append(
                    MockRunSpec(
                        run_id=f"record:{user['key']}:{record_index:02d}",
                        flow_key=recipe.flow,
                        session_id=session_id,
                        source="record",
                        record_id=record_id,
                        user_key=user["key"],
                        payload_overrides=overrides,
                        record_mode=recipe.flow not in (None, "questionnaire_only_flow"),
                    )
                )
                used_flow_keys.add(recipe.flow)
    for flow_key in ALL_FLOWS:
        if flow_key in used_flow_keys:
            continue
        session_id = "mock-" + _digest(seed, "flow", flow_key)
        runs.append(
            MockRunSpec(
                run_id=f"flow:{flow_key}",
                flow_key=flow_key,
                session_id=session_id,
                source="flow",
                payload_overrides={},
            )
        )
    return MockSeedPlan(
        seed=int(seed),
        flow_seed=int(flow_seed),
        now_ms=int(now_ms),
        user_defs=user_defs,
        records=records,
        runs=runs,
    )


def build_five_tone_plan(questionnaire: dict, at_ms: int) -> dict:
    at = datetime.fromtimestamp(at_ms / 1000.0, CN_TZ)
    plan = score_five_tone(questionnaire, at=at)
    return {**plan, "audioId": plan["trackId"], "title": plan["trackTitle"], "source": "questionnaire_v3_1"}


def build_record(spec: MockRecordSpec, outcome: FlowOutcome | None) -> dict:
    """把驱动结果组装成前端 ``/api/records`` 使用的体验记录。"""
    recipe = spec.recipe
    if recipe.flow is None:
        # 试听 / 独立记录：没有后端会话，也没有生理曲线。
        return {
            "id": spec.record_id,
            "sessionId": None,
            "at": spec.at_ms,
            "durationSeconds": 180.0,
            "timeline": [],
            "heartRateTimeline": [],
            "dataMode": recipe.data_mode,
            "title": TONE_NAMES.get(recipe.preview_track or "01_gong", "声音体验"),
            "fiveTonePlan": None,
            "playedAudioHistory": [],
            "questionnaire": {},
            "backgroundKind": None,
            "feedback": recipe.feedback,
            "mock": True,
        }
    if outcome is None or outcome.view is None:
        raise MockDriveError(f"记录 {spec.record_id} 缺少会话驱动结果（{recipe.flow}）")
    view = outcome.view
    plan = build_five_tone_plan(spec.questionnaire, spec.at_ms) if spec.questionnaire else None
    return {
        "id": spec.record_id,
        "sessionId": outcome.session_id,
        "at": spec.at_ms,
        "durationSeconds": round(float(view.get("clock") or 0.0), 1),
        "timeline": view.get("tensionTimeline") or [],
        "heartRateTimeline": view.get("heartRateTimeline") or [],
        "dataMode": recipe.data_mode,
        "title": recipe.title,
        "fiveTonePlan": plan,
        "playedAudioHistory": [dict(item) for item in outcome.played_audio],
        "questionnaire": dict(spec.questionnaire),
        "backgroundKind": recipe.background_kind or "nature",
        "feedback": recipe.feedback,
        "sourceMode": view.get("sourceMode"),
        "mock": True,
    }


# --------------------------------------------------------------------------- #
# 路径 / 重置 / 生成 / 恢复
# --------------------------------------------------------------------------- #
def resolve_mock_paths(
    out_dir: str | Path | None = None,
    db_path: str | Path | None = None,
    sessions_dir: str | Path | None = None,
    reports_dir: str | Path | None = None,
) -> dict[str, Path]:
    out = Path(out_dir).expanduser().resolve() if out_dir else MOCK_ROOT.resolve()
    db = Path(db_path).expanduser().resolve() if db_path else out / "mock.sqlite3"
    sessions = Path(sessions_dir).expanduser().resolve() if sessions_dir else out / "sessions"
    reports = Path(reports_dir).expanduser().resolve() if reports_dir else out / DEFAULT_REPORTS_SUBDIR
    return {"out": out, "db": db, "sessions": sessions, "reports": reports}


def reset_mock_storage(
    *,
    out_dir: str | Path | None = None,
    db_path: str | Path | None = None,
    sessions_dir: str | Path | None = None,
    reports_dir: str | Path | None = None,
    force: bool = False,
) -> list[str]:
    """清空 mock 数据库、会话日志、JSON 与报告；默认只允许含 mock 的目录。"""
    paths = resolve_mock_paths(out_dir, db_path, sessions_dir, reports_dir)
    out, db, sessions, reports = paths["out"], paths["db"], paths["sessions"], paths["reports"]
    protected = {
        Path.home().resolve(),
        BACKEND_ROOT.resolve(),
        BACKEND_ROOT.parent.resolve(),
    }
    if out.parent == out or out in protected or out in Path(BACKEND_ROOT).resolve().parents:
        raise ValueError(f"拒绝对受保护目录执行 mock 重置：{out}")
    if not force and "mock" not in out.name.lower():
        raise ValueError(f"重置目录 {out} 名称不含 mock；确认要清理请显式加 --force")
    removed: list[str] = []

    def remove_file(path: Path) -> None:
        if path.is_file() or path.is_symlink():
            path.unlink()
            removed.append(str(path))

    for suffix in ("", "-wal", "-shm"):
        remove_file(Path(str(db) + suffix))
    for name in ("dataset.json", "records.json", "accounts.json"):
        remove_file(out / name)
    for directory in (sessions, reports, out / "records", out / ".hydrate"):
        resolved = directory.resolve()
        if not directory.exists():
            continue
        if (
            resolved.parent == resolved
            or resolved == out
            or resolved in protected
            or resolved in Path(BACKEND_ROOT).resolve().parents
        ):
            raise ValueError(f"拒绝清理受保护目录：{directory}")
        shutil.rmtree(directory)
        removed.append(str(directory))
    return removed


def _relative_or_name(path: Path, base: Path) -> str:
    try:
        return str(path.resolve().relative_to(base.resolve()))
    except ValueError:
        return str(path)


@dataclass
class GeneratedMockDataset:
    manifest: dict
    records_by_user: dict[str, list[dict]]
    records: list[dict]  # [{"userId":..., "userKey":..., "record": {...}}]
    users: list[dict]


def generate_mock_dataset(
    *,
    out_dir: str | Path | None = None,
    db_path: str | Path | None = None,
    sessions_dir: str | Path | None = None,
    reports_dir: str | Path | None = None,
    seed: int = DEFAULT_SEED,
    now_ms: int | None = None,
    users_count: int = 3,
    records_per_user: int = 4,
    write_reports: bool = True,
    flow_seed: int = FLOW_SEED,
    fresh: bool = True,
) -> GeneratedMockDataset:
    """动态生成完整 mock 数据集（真实状态机驱动 + 真实 SQLite/JSONL 落盘）。"""
    apply_mock_environment()
    paths = resolve_mock_paths(out_dir, db_path, sessions_dir, reports_dir)
    out, db, sessions, reports = paths["out"], paths["db"], paths["sessions"], paths["reports"]
    out.mkdir(parents=True, exist_ok=True)
    if fresh:
        reset_mock_storage(out_dir=out, db_path=db, sessions_dir=sessions, reports_dir=reports, force=True)
    clock = MockClock(int(now_ms) if now_ms is not None else int(time.time() * 1000))
    plan = make_seed_plan(
        seed, clock.now_ms, users_count=users_count, records_per_user=records_per_user, flow_seed=flow_seed
    )
    users = build_mock_users(clock, users_count)
    manager = SessionManager(log_dir=sessions)
    adapter = InProcessAdapter(manager)

    outcomes_by_run: dict[str, FlowOutcome] = {}
    flow_summaries: list[dict] = []
    for run in plan.runs:
        outcome = drive_flow(
            adapter,
            run.flow_key,
            seed=flow_seed,
            session_id=run.session_id,
            payload_overrides=run.payload_overrides,
            record_mode=run.record_mode,
        )
        outcomes_by_run[run.run_id] = outcome
        if not outcome.passed:
            raise MockDriveError(
                f"mock 流程 {run.run_id} ({run.flow_key}) 校验失败: " + "; ".join(outcome.failed)
            )
        flow_summaries.append(
            {
                **outcome.summary(include_checks=False),
                "runId": run.run_id,
                "source": run.source,
                "recordId": run.record_id,
                "userKey": run.user_key,
            }
        )

    run_by_record = {run.record_id: run for run in plan.runs if run.record_id}
    user_id_by_key = {item["key"]: item["userId"] for item in plan.user_defs}
    records_by_user: dict[str, list[dict]] = {item["key"]: [] for item in plan.user_defs}
    records_flat: list[dict] = []
    for spec in plan.records:
        run = run_by_record.get(spec.record_id)
        outcome = outcomes_by_run.get(run.run_id) if run else None
        record = build_record(spec, outcome)
        records_by_user[spec.user_key].append(record)
        records_flat.append(
            {"userId": user_id_by_key[spec.user_key], "userKey": spec.user_key, "record": record}
        )

    repository = SQLiteRecordRepository(db)
    for entry in records_flat:
        repository.save(entry["userId"], entry["record"])
    for user in users:
        persisted = repository.list(user.user_id)
        expected = len(records_by_user.get(user.key, []))
        if len(persisted) != expected:
            raise MockDriveError(
                f"用户 {user.key} 记录落盘数量不一致：db={len(persisted)} expected={expected}"
            )

    report_names: list[str] = []
    if write_reports and records_flat:
        reports.mkdir(parents=True, exist_ok=True)
        for user in users:
            user_records = records_by_user.get(user.key) or []
            if not user_records:
                continue
            latest = max(user_records, key=lambda item: (item["at"], item["id"]))
            filename = f"{user.key}-latest.pdf"
            (reports / filename).write_bytes(render_report(latest))
            report_names.append(filename)

    records_dir = out / "records"
    records_dir.mkdir(parents=True, exist_ok=True)
    for user in users:
        (records_dir / f"{user.key}.json").write_text(
            json.dumps(records_by_user.get(user.key, []), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    manifest = {
        "generator": "app.mock_data",
        "formatVersion": 1,
        "seed": plan.seed,
        "flowSeed": plan.flow_seed,
        "nowMs": clock.now_ms,
        "now": clock.iso(),
        "usersCount": users_count,
        "recordsPerUser": records_per_user,
        "users": [
            {
                **user.to_dict(),
                "recordIds": [record["id"] for record in records_by_user.get(user.key, [])],
            }
            for user in users
        ],
        "counts": {
            "users": len(users),
            "records": len(records_flat),
            "flows": len(flow_summaries),
            "sessions": len(manager.sessions),
        },
        "runs": [run.to_dict() for run in plan.runs],
        "flows": flow_summaries,
        "recordIndex": [
            {
                "id": entry["record"]["id"],
                "userId": entry["userId"],
                "userKey": entry["userKey"],
                "at": entry["record"]["at"],
                "dataMode": entry["record"]["dataMode"],
                "title": entry["record"]["title"],
                "sessionId": entry["record"].get("sessionId"),
            }
            for entry in records_flat
        ],
        "reportFiles": report_names,
        "databaseFile": _relative_or_name(db, out),
        "sessionsDir": _relative_or_name(sessions, out),
        "files": {
            "dataset": "dataset.json",
            "records": "records.json",
            "recordsDir": "records/",
            "reportsDir": f"{_relative_or_name(reports, out)}/",
        },
    }
    (out / "dataset.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (out / "records.json").write_text(
        json.dumps(
            {"seed": plan.seed, "nowMs": clock.now_ms, "items": records_flat},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return GeneratedMockDataset(
        manifest=manifest,
        records_by_user=records_by_user,
        records=records_flat,
        users=[user.to_dict() for user in users],
    )


def load_mock_manifest(out_dir: str | Path | None = None) -> dict:
    out = Path(out_dir).expanduser().resolve() if out_dir else MOCK_ROOT.resolve()
    path = out / "dataset.json"
    if not path.is_file():
        raise MockDriveError(f"mock 数据集不存在：{path}，请先运行 generate 或 serve")
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise MockDriveError(f"mock 数据集无法读取：{path}: {exc}") from exc
    for key in ("seed", "flowSeed", "nowMs", "users", "runs", "flows"):
        if key not in manifest:
            raise MockDriveError(f"mock 数据集缺少字段 {key}：{path}")
    return manifest


def hydrate_seeded_sessions(
    manager: SessionManager, manifest: dict, *, out_dir: str | Path | None = None
) -> list[str]:
    """把种子数据集里的流程回放到内存 ``manager.sessions``（已结束的会话）。

    回放写在 ``<out>/.hydrate``，不污染 ``sessions/`` 下由 generate 生成的日志。
    """
    out = Path(out_dir).expanduser().resolve() if out_dir else MOCK_ROOT.resolve()
    hydrate_dir = out / ".hydrate"
    if hydrate_dir.exists():
        shutil.rmtree(hydrate_dir)
    temporary_manager = SessionManager(log_dir=hydrate_dir / "sessions")
    adapter = InProcessAdapter(temporary_manager)
    flow_seed = int(manifest.get("flowSeed", FLOW_SEED))
    for run in manifest.get("runs", []):
        outcome = drive_flow(
            adapter,
            run["flowKey"],
            seed=flow_seed,
            session_id=run["sessionId"],
            payload_overrides=run.get("payloadOverrides") or {},
            record_mode=bool(run.get("recordMode", False)),
        )
        if not outcome.passed:
            raise MockDriveError(
                f"hydrate 流程 {run.get('runId')} 失败: " + "; ".join(outcome.failed)
            )
    manager.sessions.update(temporary_manager.sessions)
    return list(temporary_manager.sessions)


# --------------------------------------------------------------------------- #
# API 冒烟检查（TestClient 或真实服务共用）
# --------------------------------------------------------------------------- #
def _is_uri_download_ok(response: Any) -> bool:
    return getattr(response, "status_code", 0) == 200 and len(getattr(response, "content", b"")) > 0


def smoke_test_client(
    client: Any,
    *,
    token: str | None = None,
    manifest: dict | None = None,
    audio_fallback: bool = True,
    user_key: str = "demo",
) -> list[Check]:
    """按前端真实调用链检查 mock 服务；返回检查列表，不抛异常。"""
    checks: list[Check] = []

    def check(name: str, condition: Any, detail: Any = "") -> bool:
        ok = bool(condition)
        checks.append(Check(name, ok, "" if ok else str(detail)[:400]))
        return ok

    def get_json(path: str, **kwargs: Any) -> tuple[int, dict]:
        response = client.get(path, **kwargs)
        try:
            body = response.json()
        except Exception:  # noqa: BLE001
            body = {}
        return response.status_code, body if isinstance(body, dict) else {}

    # ---- 基础信息 ----
    status_code, health = get_json("/api/health")
    check("health ok", status_code == 200 and health.get("status") == "ok", f"{status_code} {health}")
    check(
        "health versions & rules",
        bool(health.get("algorithmVersion"))
        and bool(health.get("rulesVersion"))
        and health.get("ruleProblems") == [],
        health.get("ruleProblems"),
    )
    status_code, scenarios = get_json("/api/scenarios")
    items = scenarios.get("items") or []
    check(
        "scenarios list matches registry",
        status_code == 200 and [item.get("key") for item in items] == list(SCENARIOS),
        [item.get("key") for item in items],
    )
    status_code, labels = get_json("/api/emotion/labels")
    label_items = labels.get("labels") or []
    check(
        "emotion labels: 3 labels, calm silent",
        status_code == 200
        and [item.get("key") for item in label_items] == ["agitated", "calm", "low"]
        and [item.get("key") for item in label_items if not item.get("playSound")] == ["calm"],
        label_items,
    )
    status_code, settings = get_json("/api/settings")
    check(
        "settings default/demo/tick",
        status_code == 200
        and isinstance(settings.get("default"), dict)
        and isinstance(settings.get("demo"), dict)
        and settings.get("tickSeconds", 0) > 0,
        list(settings.keys()),
    )
    status_code, calibration = get_json("/api/heart-rate/calibration")
    thresholds = calibration.get("thresholds") or {}
    check(
        "calibration thresholds",
        status_code == 200
        and thresholds.get("lowBelowBpm") == 60.0
        and thresholds.get("agitatedAboveBpm") == 100.0,
        thresholds,
    )

    # ---- 音频目录与问卷 ----
    catalog = load_catalog()
    expected_total = len(catalog.items)
    status_code, audio_catalog = get_json("/api/audio/catalog", params={"limit": 5})
    catalog_items = audio_catalog.get("items") or []
    check(
        "audio catalog total/limit",
        status_code == 200
        and audio_catalog.get("total") == expected_total
        and audio_catalog.get("returned") == 5
        and len(catalog_items) == 5,
        f"status={status_code} total={audio_catalog.get('total')} expected={expected_total}",
    )
    check(
        "audio catalog item fields",
        all(
            item.get("fileUrl") == f"/api/audio/{item.get('id')}/file"
            and bool(item.get("file"))
            and item.get("durationSeconds", 0) > 0
            for item in catalog_items
        ),
        catalog_items[0] if catalog_items else None,
    )
    status_code, high_catalog = get_json("/api/audio/catalog", params={"emotion": "high", "limit": 2})
    check(
        "audio catalog emotion filter",
        status_code == 200
        and high_catalog.get("returned") == 2
        and all(item.get("emotion") == "high" for item in high_catalog.get("items") or []),
        high_catalog.get("returned"),
    )

    answers = build_questionnaire(FLOW_SEED, "sleep", 0)
    plan_response = client.post("/api/questionnaire-plan", json=answers)
    try:
        plan = plan_response.json()
    except Exception:  # noqa: BLE001
        plan = {}
    check(
        "questionnaire-plan v3.1",
        plan_response.status_code == 200
        and plan.get("source") == "questionnaire_v3_1"
        and plan.get("trackId") in TONE_NAMES
        and plan.get("audioId") == plan.get("trackId")
        and plan.get("title") == TONE_NAMES.get(plan.get("trackId")),
        f"{plan_response.status_code} {plan}",
    )
    bad_plan = client.post("/api/questionnaire-plan", json={**answers, "Q1": "Z"})
    check("questionnaire-plan rejects invalid answers", bad_plan.status_code == 422, bad_plan.status_code)
    legacy_response = client.post(
        "/api/questionnaire-plan", json=legacy_questionnaire("准备入睡", "压力事务")
    )
    try:
        legacy = legacy_response.json()
    except Exception:  # noqa: BLE001
        legacy = {}
    # 旧版 goal/event 分支需要本机真实音频库（被 .gitignore 排除，干净 clone 不存在），
    # 在干净环境返回 503 是后端既有行为；有真实素材时应返回 200 + theta 拍频。
    legacy_audio_root = Path(catalog.audio_root) if catalog.audio_root else None
    legacy_available = bool(
        legacy_audio_root is not None
        and any(
            item.beat_band == "theta"
            and "颂钵" in item.title
            and (legacy_audio_root / item.folder / item.file).is_file()
            for item in catalog.items.values()
        )
    )
    if legacy_available:
        legacy_ok = (
            legacy_response.status_code == 200
            and legacy.get("source") == "questionnaire"
            and legacy.get("beatBand") == "theta"
            and bool(legacy.get("audioId"))
        )
    else:
        legacy_ok = (
            legacy_response.status_code == 503
            and "暂无音频" in str(legacy.get("detail", ""))
        )
    check(
        "questionnaire-plan legacy goal/event (200 with real audio, documented 503 without it)",
        legacy_ok,
        f"{legacy_response.status_code} {legacy}",
    )

    # ---- 登录 / 记录 / PDF ----
    login_response = client.post(
        "/api/auth/wechat",
        json={
            "code": f"mock-code-{user_key}",
            "deviceId": f"mock-device-{user_key}",
            "nickname": "颂钵体验官",
        },
    )
    try:
        login = login_response.json()
    except Exception:  # noqa: BLE001
        login = {}
    expected_user_id = dev_user_id(f"mock-code-{user_key}", f"mock-device-{user_key}")
    check(
        "wechat dev login returns stable userId & token",
        login_response.status_code == 200
        and login.get("mode") == "dev"
        and login.get("userId") == expected_user_id
        and bool(login.get("token")),
        f"{login_response.status_code} {login.get('mode')} {login.get('userId')}",
    )
    auth_token = token or login.get("token")
    check("records rejects missing token", client.get("/api/records").status_code == 401, "expected 401")
    headers = {"Authorization": f"Bearer {auth_token}"}
    status_code, records_body = get_json("/api/records", headers=headers)
    record_items = records_body.get("items") or []
    check("records list returns 200 with token", status_code == 200, status_code)
    if manifest is not None:
        matched = next(
            (u for u in manifest.get("users", []) if u.get("userId") == login.get("userId")), None
        )
        expected_count = len(matched.get("recordIds") or []) if matched is not None else None
        check(
            "seeded records visible for demo user",
            len(record_items) >= 1 and (expected_count is None or len(record_items) == expected_count),
            f"count={len(record_items)} expected={expected_count}",
        )

    new_record = {
        "id": f"smoke-{int(time.time() * 1000)}",
        "sessionId": None,
        "at": int(time.time() * 1000),
        "durationSeconds": 60.0,
        "timeline": [{"at": 1, "tension": 4.0, "event": "steady", "source": "simulated_device"}],
        "heartRateTimeline": [{"at": 1, "bpm": 72.0, "source": "simulated_device"}],
        "dataMode": "simulated_device",
        "title": "联调烟雾测试记录",
        "fiveTonePlan": plan,
        "playedAudioHistory": [],
        "questionnaire": answers,
        "backgroundKind": "nature",
        "feedback": "更放松一些",
    }
    save_response = client.post("/api/records", json=new_record, headers=headers)
    check("records save succeeds", save_response.status_code == 200, save_response.status_code)
    status_code, records_after = get_json("/api/records", headers=headers)
    check(
        "records list contains saved record",
        status_code == 200 and any(item.get("id") == new_record["id"] for item in records_after.get("items") or []),
        len(records_after.get("items") or []),
    )
    invalid_record = dict(new_record, id="smoke-invalid", at=0)
    check(
        "records rejects invalid at",
        client.post("/api/records", json=invalid_record, headers=headers).status_code == 422,
        "expected 422",
    )
    pdf_response = client.post("/api/reports/pdf", json=new_record)
    check(
        "reports/pdf returns a PDF",
        pdf_response.status_code == 200
        and pdf_response.content[:4] == b"%PDF"
        and "application/pdf" in (pdf_response.headers.get("content-type") or "")
        and len(pdf_response.content) > 2000,
        f"status={pdf_response.status_code} type={pdf_response.headers.get('content-type')} bytes={len(pdf_response.content)}",
    )
    bad_pdf = client.post("/api/reports/pdf", json={"heartRateTimeline": "bad", "timeline": []})
    check("reports/pdf rejects bad curves", bad_pdf.status_code == 422, bad_pdf.status_code)

    # ---- 音频 / 引导 / 背景（缺素材时由 mock_service 合成回退） ----
    five_tone = client.get("/api/five-tone/01_gong/file")
    check(
        "five-tone audio file served",
        five_tone.status_code == 200
        and len(five_tone.content) > 1000
        and "audio" in (five_tone.headers.get("content-type") or ""),
        f"{five_tone.status_code} {five_tone.headers.get('content-type')}",
    )
    missing_tone = client.get("/api/five-tone/99_none/file")
    check("five-tone unknown track 404", missing_tone.status_code == 404, missing_tone.status_code)
    guide = client.get("/api/audio/guide")
    check(
        "voice guide served",
        guide.status_code == 200 and len(guide.content) > 1000 and "audio" in (guide.headers.get("content-type") or ""),
        f"{guide.status_code} {guide.headers.get('content-type')}",
    )
    guide_morning = client.get("/api/audio/guide/morning")
    check("selected voice guide served", guide_morning.status_code == 200, guide_morning.status_code)
    check("unknown guide 404", client.get("/api/audio/guide/unknown").status_code == 404, "expected 404")

    if audio_fallback and catalog_items:
        audio_id = catalog_items[0].get("id")
        file_response = client.get(f"/api/audio/{audio_id}/file")
        mobile_response = client.get(f"/api/audio/{audio_id}/mobile")
        check(
            "audio file fallback wav",
            file_response.status_code == 200
            and file_response.content[:4] == b"RIFF"
            and "audio/wav" in (file_response.headers.get("content-type") or ""),
            f"{file_response.status_code} {file_response.headers.get('content-type')}",
        )
        check(
            "audio mobile fallback wav",
            mobile_response.status_code == 200
            and mobile_response.content[:4] == b"RIFF"
            and mobile_response.content == file_response.content,
            f"{mobile_response.status_code} {len(mobile_response.content)}",
        )
        companion_status, companion = get_json("/api/companion/nature")
        companion_items = companion.get("items") or []
        check(
            "companion catalog fallback items",
            companion_status == 200 and len(companion_items) >= 2 and companion_items[0].get("fileUrl"),
            companion,
        )
        if companion_items:
            companion_file = client.get(companion_items[0]["fileUrl"])
            check(
                "companion file fallback wav",
                companion_file.status_code == 200 and companion_file.content[:4] == b"RIFF",
                companion_file.status_code,
            )
        check("unknown companion kind 404", client.get("/api/companion/unknown").status_code == 404, "expected 404")
        check("unknown audio id 404", client.get("/api/audio/NOPE/file").status_code == 404, "expected 404")

    # ---- 会话状态机（真实 API 链路） ----
    adapter = HttpAdapter(client, token=auth_token)
    created = adapter.create_session(
        {
            "scenario": "steady",
            "demoMode": True,
            "sourceMode": "simulation",
            "dataMode": "simulated_device",
            "seed": FLOW_SEED,
        }
    )
    session_id = created.get("id")
    check("session created idle", bool(session_id) and created.get("state") == "idle", created.get("state"))
    started = adapter.start(session_id)
    check("session started", started.get("state") == "baseline_collecting", started.get("state"))
    reported = adapter.baseline_self_report(session_id, {"tension": 5, "comfort": 4})
    check(
        "baseline self report stored on session",
        (reported.get("baselineSelfReport") or {}).get("tension") == 5,
        reported.get("baselineSelfReport"),
    )
    view = started
    for _ in range(20):
        view = adapter.tick(session_id, 1.0)
        # 基线刚完成的那一帧只切到 steady，下一条帧才计算情绪，因此等情绪出现再断言。
        if view.get("state") == "steady" and view.get("emotionLabel") is not None:
            break
    check("steady after baseline", view.get("state") == "steady" and view.get("baselineReady") is True, f"{view.get('state')}/{view.get('baselineReady')}")
    check(
        "calm & silent on steady",
        view.get("emotionLabel") == "calm" and view.get("emotionPlaySound") is False,
        view.get("emotionLabel"),
    )
    emotion = adapter.emotion(session_id)
    check(
        "session emotion endpoint",
        emotion.get("available") is True and (emotion.get("emotion") or {}).get("label") == "calm",
        emotion.get("available"),
    )
    recommendation = adapter.recommendation(session_id)
    check(
        "session recommendation endpoint empty for calm",
        recommendation.get("available") is True and recommendation.get("items") == [],
        recommendation.get("items"),
    )
    outcome = adapter.outcome(session_id)
    check("session outcome endpoint pending", outcome.get("outcome") is None, outcome.get("outcome"))
    log = adapter.log(session_id)
    check(
        "session log endpoint",
        log.get("count", 0) >= 3
        and any(event.get("type") == "session_started" for event in log.get("events") or []),
        log.get("count"),
    )
    trace = adapter.trace(session_id)
    check("session trace endpoint", (trace.get("dataSource") or {}).get("scenario") == "steady", trace.get("dataSource"))
    export = client.get(f"/api/sessions/{session_id}/export")
    check(
        "session export endpoint",
        export.status_code == 200
        and "session_started" in export.text
        and "application/x-ndjson" in (export.headers.get("content-type") or ""),
        export.status_code,
    )
    status_code, listed = get_json("/api/sessions")
    check(
        "session listed",
        status_code == 200 and any(item.get("id") == session_id for item in listed.get("items") or []),
        status_code,
    )
    status_code, fetched = get_json(f"/api/sessions/{session_id}")
    check("session fetched by id", status_code == 200 and fetched.get("id") == session_id, status_code)
    check("unknown session returns 404", client.get("/api/sessions/nope/emotion").status_code == 404, "expected 404")
    closed = adapter.close(session_id)
    check("session close -> ended", closed.get("state") == "ended", closed.get("state"))
    check("close marks outcome not_attempted", closed.get("outcomeVerdict") == "not_attempted", closed.get("outcomeVerdict"))

    status_code, outcomes = get_json("/api/outcomes")
    check(
        "outcomes summary endpoint",
        status_code == 200 and "items" in outcomes and isinstance(outcomes.get("summary"), dict),
        status_code,
    )
    status_code, improved_filter = get_json("/api/outcomes", params={"verdict": "improved"})
    check(
        "outcomes verdict filter",
        status_code == 200
        and all((item.get("outcome") or {}).get("verdict") == "improved" for item in improved_filter.get("items") or []),
        status_code,
    )
    status_code, follow_up = get_json("/api/outcomes", params={"verdict": "no_clear_change", "followUp": "true"})
    follow_up_items = follow_up.get("items") or []
    check(
        "outcomes followUp filter keeps only conclusive non-improvement",
        status_code == 200
        and all(
            (item.get("outcome") or {}).get("verdict") == "no_clear_change"
            and (item.get("outcome") or {}).get("needsFollowUp") is True
            and (item.get("outcome") or {}).get("conclusive") is True
            for item in follow_up_items
        ),
        len(follow_up_items),
    )
    if manifest is not None and any(
        flow.get("key") == "ppg_real_device_flow" and flow.get("source") == "flow"
        for flow in manifest.get("flows", [])
    ):
        check(
            "mock ppg flow contributes a conclusive followUp row",
            len(follow_up_items) >= 1,
            len(follow_up_items),
        )

    # ---- 统一数据入口 & PPG 设备接口 ----
    base_ts = int(time.time() * 1000) + 500_000
    frame = {
        "timestamp": base_ts,
        "sourceMode": "radar_plus_simulation",
        "heartRateBpm": 70.0,
        "motionLevel": 0.05,
        "signalQuality": 95.0,
        "deviceStatus": "connected",
        "fieldSources": {"heartRateBpm": "radar"},
    }
    first = client.post("/api/frames", json=frame)
    check("frames accepts first frame", first.status_code == 200 and first.json().get("accepted") is True, first.status_code)
    second = client.post("/api/frames", json=frame)
    check(
        "frames rejects duplicate timestamp",
        second.status_code == 200
        and second.json().get("accepted") is False
        and second.json().get("duplicate") is True,
        second.status_code,
    )
    batch = [dict(frame, timestamp=base_ts + 10_000 + i * 1000) for i in range(3)]
    batch_response = client.post("/api/frames/batch", json=batch)
    check(
        "frames batch accepts frames",
        batch_response.status_code == 200 and batch_response.json().get("accepted") is True,
        batch_response.status_code,
    )
    check("frames batch rejects empty", client.post("/api/frames/batch", json=[]).status_code == 400, "expected 400")
    status_code, source = get_json("/api/source")
    check(
        "source status reflects incoming frames",
        status_code == 200
        and source.get("hasFrame") is True
        and source.get("sourceMode") == "radar_plus_simulation",
        source.get("sourceMode"),
    )

    status_code, device = get_json("/api/devices/ppg")
    check(
        "devices/ppg status shape",
        status_code == 200
        and {"connected", "dataMode", "sourceMode", "signalUsable", "hrvReady", "lastFrame", "message"}.issubset(device),
        sorted(device.keys()),
    )
    ppg_token = os.environ.get("SONGBO_PPG_TOKEN", "")
    ppg_headers = {"X-Token": ppg_token} if ppg_token else None
    packet = {
        "ts": time.time(),
        "state": "ok",
        "hr": 72.0,
        "hrv": {"rmssd": 40.0, "window_sec": 60, "beats": 65},
        "signal": {"quality": 95.0},
        "device": {"hr": 72.0, "spo2": 98.0},
    }
    ppg_push = client.post("/api/ppg/realtime", json=packet, headers=ppg_headers)
    check(
        "ppg realtime accepts fresh packet",
        ppg_push.status_code == 200
        and ppg_push.json().get("accepted") is True
        and ppg_push.json().get("connected") is True,
        f"{ppg_push.status_code} {ppg_push.text[:120]}",
    )
    ppg_duplicate = client.post("/api/ppg/realtime", json=packet, headers=ppg_headers)
    check(
        "ppg realtime rejects duplicate packet",
        ppg_duplicate.status_code == 200 and ppg_duplicate.json().get("accepted") is False,
        ppg_duplicate.status_code,
    )
    status_code, device_after = get_json("/api/devices/ppg")
    check(
        "devices/ppg connected after fresh packet",
        status_code == 200
        and device_after.get("connected") is True
        and device_after.get("signalUsable") is True
        and device_after.get("hrvReady") is True,
        device_after.get("message"),
    )
    stale = dict(packet, ts=time.time() - 20)
    check("ppg realtime rejects stale packet", client.post("/api/ppg/realtime", json=stale, headers=ppg_headers).status_code == 422, "expected 422")

    return checks


def format_checks(checks: Sequence[Check]) -> str:
    lines = []
    for check in checks:
        status = "PASS" if check.ok else "FAIL"
        suffix = f" :: {check.detail}" if (not check.ok and check.detail) else ""
        lines.append(f"[{status}] {check.name}{suffix}")
    return "\n".join(lines)
