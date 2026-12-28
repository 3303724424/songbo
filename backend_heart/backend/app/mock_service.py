"""本地 mock 服务：把 mock 数据集 + 真实 FastAPI 应用接起来。

只做本地联调需要的增强，不替换真实业务：

- 数据集不存在时自动生成（种子动态生成 + 真实状态机驱动），存在时默认复用；
- 提供 ``GET /api/mock/info`` 给前端/测试人员查看账号、令牌、种子会话；
- 当仓库里缺少被 .gitignore 排除的真实音频素材（``音频001_拍频分区`` / ``故事`` /
  ``自然``）时，对音频与背景声接口按需合成确定性 WAV 占位（仅 mock 服务启用，
  响应带 ``X-Mock-Fallback: audio`` 头）；真实素材存在时始终走原接口。
"""

from __future__ import annotations

import io
import json
import math
import struct
import time
import wave
from functools import lru_cache
from pathlib import Path
from urllib.parse import unquote
from typing import Any

from .api import create_app
from .auth import issue_token
from .emotion import load_catalog
from .manager import SessionManager
from .mock_data import (
    DEFAULT_SEED,
    FLOW_SEED,
    MockClock,
    apply_mock_environment,
    generate_mock_dataset,
    hydrate_seeded_sessions,
    load_mock_manifest,
    resolve_mock_paths,
)
from .records_db import SQLiteRecordRepository

BACKEND_ROOT = Path(__file__).resolve().parent.parent
VOICE_GUIDE_FILE = BACKEND_ROOT / "人声引导.mp3"
FIVE_TONE_DIR = Path(__file__).resolve().parent / "data" / "five_tone_audio"
COMPANION_ROOTS = {
    "story": BACKEND_ROOT / "故事",
    "nature": BACKEND_ROOT / "自然",
}
COMPANION_FALLBACK_TITLES = {
    "story": ("模拟故事 · 星夜", "模拟故事 · 山风"),
    "nature": ("模拟自然 · 溪流", "模拟自然 · 雨落"),
}
_COMPANION_FALLBACK_FREQ = {"story": 196.0, "nature": 294.0}


# --------------------------------------------------------------------------- #
# 确定性合成音频
# --------------------------------------------------------------------------- #
@lru_cache(maxsize=128)
def _synth_wav_cached(freq_hz: int, duration_ms: int, sample_rate: int) -> bytes:
    total = max(1, int(sample_rate * duration_ms / 1000))
    fade = max(1, int(sample_rate * 0.06))
    frames = bytearray()
    for index in range(total):
        envelope = min(1.0, index / fade, (total - 1 - index) / fade)
        phase = 2.0 * math.pi * freq_hz * index / sample_rate
        sample = 0.16 * envelope * (
            math.sin(phase) + 0.35 * math.sin(2.01 * phase)
        )
        value = int(max(-1.0, min(1.0, sample)) * 32767)
        frames += struct.pack("<h", value)
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(bytes(frames))
    return buffer.getvalue()


def synth_wav(frequency_hz: float = 432.0, seconds: float = 1.2, sample_rate: int = 8000) -> bytes:
    """生成确定性的 16-bit 单声道 WAV（频率量化到 10Hz、时长毫秒级缓存）。"""
    freq = int(round(max(60.0, min(1400.0, float(frequency_hz))) / 10.0)) * 10
    duration_ms = int(round(max(200.0, min(4000.0, float(seconds) * 1000.0))))
    return _synth_wav_cached(freq, duration_ms, int(sample_rate))


def _asgi_headers(content_type: str, length: int, extra: dict[str, str] | None = None) -> list[tuple[bytes, bytes]]:
    headers = [
        (b"content-type", content_type.encode("latin-1")),
        (b"content-length", str(length).encode("latin-1")),
        (b"cache-control", b"no-store"),
        (b"access-control-allow-origin", b"*"),
    ]
    for key, value in (extra or {}).items():
        headers.append((key.lower().encode("latin-1"), value.encode("latin-1")))
    return headers


async def _send_bytes(
    send: Any,
    status: int,
    content_type: str,
    body: bytes,
    extra_headers: dict[str, str] | None = None,
) -> None:
    await send(
        {
            "type": "http.response.start",
            "status": status,
            "headers": _asgi_headers(content_type, len(body), extra_headers),
        }
    )
    await send({"type": "http.response.body", "body": body, "more_body": False})


async def _send_json(send: Any, payload: dict, extra_headers: dict[str, str] | None = None) -> None:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    await _send_bytes(send, 200, "application/json; charset=utf-8", body, extra_headers)


class MockMediaFallbackMiddleware:
    """纯 ASGI 中间件：真实素材缺失时给音频/背景声接口返回确定性占位 WAV。"""

    def __init__(self, app: Any) -> None:
        self.app = app
        self.catalog = load_catalog()
        self.audio_root = Path(self.catalog.audio_root) if self.catalog.audio_root else None

    def _companion_files(self, kind: str) -> list[Path]:
        root = COMPANION_ROOTS.get(kind)
        if root is None or not root.is_dir():
            return []
        return sorted(
            path
            for path in root.iterdir()
            if path.is_file() and path.suffix.lower() in {".mp3", ".wav", ".m4a"}
        )

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        if scope.get("type") != "http" or scope.get("method") != "GET":
            return await self.app(scope, receive, send)
        path = scope.get("path", "")
        segments = [unquote(part) for part in path.strip("/").split("/") if part]

        # /api/audio/{id}/file 与 /api/audio/{id}/mobile
        if (
            len(segments) == 4
            and segments[0] == "api"
            and segments[1] == "audio"
            and segments[3] in ("file", "mobile")
            and segments[2] not in ("guide", "catalog")
        ):
            item = self.catalog.items.get(segments[2])
            if item is not None and self.audio_root is not None:
                real_path = self.audio_root / item.folder / item.file
                if not real_path.is_file():
                    body = synth_wav(item.base_frequency_hz or 424.0, 1.2)
                    return await _send_bytes(send, 200, "audio/wav", body, {"X-Mock-Fallback": "audio"})
            return await self.app(scope, receive, send)

        # /api/audio/guide（根目录人声引导）
        if segments == ["api", "audio", "guide"] and not VOICE_GUIDE_FILE.is_file():
            body = synth_wav(196.0, 1.5)
            return await _send_bytes(send, 200, "audio/wav", body, {"X-Mock-Fallback": "audio"})

        # /api/audio/guide/{guide_id}（五音开场引导）
        if (
            len(segments) == 4
            and segments[:3] == ["api", "audio", "guide"]
            and segments[3] in ("random", "morning", "moon", "fire")
        ):
            prefixes = {"morning": "guide_01", "moon": "guide_02", "fire": "guide_03"}
            guide_id = segments[3]
            if guide_id == "random":
                guide_id = "morning"
            matches = sorted(FIVE_TONE_DIR.glob(prefixes[guide_id] + "*.mp3")) if FIVE_TONE_DIR.is_dir() else []
            if not matches:
                body = synth_wav(220.0, 1.5)
                return await _send_bytes(send, 200, "audio/wav", body, {"X-Mock-Fallback": "audio"})
            return await self.app(scope, receive, send)

        # /api/companion/{kind} 与 /api/companion/{kind}/{index}/file
        if len(segments) >= 3 and segments[:2] == ["api", "companion"]:
            kind = segments[2]
            if kind in COMPANION_ROOTS and not self._companion_files(kind):
                titles = COMPANION_FALLBACK_TITLES[kind]
                if len(segments) == 3:
                    base_freq = _COMPANION_FALLBACK_FREQ[kind]
                    items = []
                    for index, title in enumerate(titles):
                        body = synth_wav(base_freq + index * 64.0, 2.0)
                        items.append(
                            {
                                "id": f"{kind}-{index}",
                                "title": title,
                                "index": index,
                                "sizeBytes": len(body),
                                "fileUrl": f"/api/companion/{kind}/{index}/file",
                            }
                        )
                    return await _send_json(
                        send,
                        {"kind": kind, "items": items, "fallback": True},
                        {"X-Mock-Fallback": "audio"},
                    )
                if len(segments) == 5 and segments[4] == "file":
                    try:
                        index = int(segments[3])
                    except ValueError:
                        index = -1
                    if 0 <= index < len(titles):
                        body = synth_wav(_COMPANION_FALLBACK_FREQ[kind] + index * 64.0, 2.0)
                        return await _send_bytes(
                            send, 200, "audio/wav", body, {"X-Mock-Fallback": "audio"}
                        )
            return await self.app(scope, receive, send)

        return await self.app(scope, receive, send)


# --------------------------------------------------------------------------- #
# 创建 mock FastAPI 应用
# --------------------------------------------------------------------------- #
def create_mock_app(
    *,
    out_dir: str | Path | None = None,
    db_path: str | Path | None = None,
    sessions_dir: str | Path | None = None,
    reports_dir: str | Path | None = None,
    auth_secret: str | None = None,
    seed: int | None = None,
    now_ms: int | None = None,
    users_count: int | None = None,
    records_per_user: int | None = None,
    reset: bool = False,
    ensure_dataset: bool = True,
    hydrate: bool = True,
    audio_fallback: bool = True,
    flow_seed: int = FLOW_SEED,
    write_reports: bool = True,
) -> Any:
    """构造带 mock 数据/媒体回退的 FastAPI 应用（供 TestClient、uvicorn、CLI 使用）。"""
    apply_mock_environment(auth_secret)
    paths = resolve_mock_paths(out_dir, db_path, sessions_dir, reports_dir)
    out, db, sessions, reports = paths["out"], paths["db"], paths["sessions"], paths["reports"]
    dataset_file = out / "dataset.json"
    need_generate = reset or (ensure_dataset and (not dataset_file.is_file() or not db.is_file()))
    if need_generate:
        generate_mock_dataset(
            out_dir=out,
            db_path=db,
            sessions_dir=sessions,
            reports_dir=reports,
            seed=DEFAULT_SEED if seed is None else int(seed),
            now_ms=int(time.time() * 1000) if now_ms is None else int(now_ms),
            users_count=3 if users_count is None else int(users_count),
            records_per_user=4 if records_per_user is None else int(records_per_user),
            write_reports=write_reports,
            flow_seed=flow_seed,
            fresh=True,
        )
    manifest = load_mock_manifest(out) if dataset_file.is_file() else None

    manager = SessionManager(log_dir=sessions)
    repository = SQLiteRecordRepository(db)
    hydrated_sessions: list[str] = []
    if hydrate and manifest is not None:
        hydrated_sessions = hydrate_seeded_sessions(manager, manifest, out_dir=out)

    app = create_app(manager=manager, records_repository=repository)
    if audio_fallback:
        app.add_middleware(MockMediaFallbackMiddleware)
    app.state.mock_manifest = manifest
    app.state.mock_paths = {key: str(value) for key, value in paths.items()}
    app.state.mock_audio_fallback = audio_fallback
    app.state.mock_hydrated_sessions = hydrated_sessions

    @app.get("/api/mock/info")
    def mock_info() -> dict:
        current_manifest = app.state.mock_manifest or {}
        users_out = []
        for user in current_manifest.get("users", []):
            records = repository.list(user["userId"])
            users_out.append(
                {
                    **user,
                    # 重新按当前时间签发，避免旧数据集里 30 天有效期过期。
                    "token": issue_token(user["userId"]),
                    "recordCount": len(records),
                    "recordIds": [record.get("id") for record in records],
                }
            )
        session_items = []
        for session_id, session in manager.sessions.items():
            session_items.append(
                {
                    "id": session_id,
                    "state": session.state.value,
                    "scenario": session.scenario.key,
                    "seeded": session_id in hydrated_sessions,
                }
            )
        return {
            "mock": True,
            "seed": current_manifest.get("seed"),
            "flowSeed": current_manifest.get("flowSeed"),
            "nowMs": current_manifest.get("nowMs"),
            "counts": {
                **current_manifest.get("counts", {}),
                "liveSessions": len(manager.sessions),
            },
            "users": users_out,
            "runs": current_manifest.get("runs", []),
            "flows": current_manifest.get("flows", []),
            "sessions": session_items,
            "audioFallback": audio_fallback,
            "databaseFile": str(db),
            "sessionsDir": str(sessions),
            "loginHint": (
                "dev 模式：POST /api/auth/wechat {code, deviceId}；"
                "小程序可 wx.setStorageSync('songbo_device_id', '<users[].deviceId>') 后点微信登录复用预置账号"
            ),
        }

    return app


# --------------------------------------------------------------------------- #
# 供 CLI 展示的账号 / 会话摘要
# --------------------------------------------------------------------------- #
def fresh_accounts(manifest: dict) -> list[dict]:
    """按当前时间刷新 manifest 中每个账号的 token，便于直接复制给前端使用。"""
    accounts = []
    for user in manifest.get("users", []):
        accounts.append({**user, "token": issue_token(user["userId"])})
    return accounts


def mock_banner(manifest: dict, *, host: str, port: int, audio_fallback: bool, hydrated: int = 0) -> str:
    clock = MockClock(int(manifest["nowMs"])) if manifest.get("nowMs") else None
    lines = [
        "=" * 78,
        "颂钵后端 MOCK 服务",
        f"  地址: http://{host}:{port}    文档: /docs    观测面板: /    账号: /api/mock/info",
        f"  数据集: seed={manifest.get('seed')}  now={clock.iso() if clock else '-'}  "
        f"记录={manifest.get('counts', {}).get('records')}  流程={manifest.get('counts', {}).get('flows')}  "
        f"内存种子会话={hydrated}",
        f"  合成音频回退: {'开启（仅真实素材缺失时生效）' if audio_fallback else '关闭'}",
        "  预置账号（开发模式登录；小程序可先 wx.setStorageSync('songbo_device_id', deviceId)）:",
    ]
    for account in fresh_accounts(manifest):
        titles = len(account.get("recordIds") or [])
        lines.append(
            f"    - [{account['key']}] {account['nickname']}  deviceId={account['deviceId']}  "
            f"loginCode={account['loginCode']}  记录={titles}"
        )
        lines.append(f"      userId={account['userId']}")
        lines.append(f"      token={account['token']}")
    flows = manifest.get("flows", [])
    if flows:
        lines.append(
            "  预置会话: "
            + ", ".join(
                f"{flow.get('key')}={flow.get('sessionId')}({flow.get('state')})" for flow in flows[:6]
            )
            + (f" ... 共 {len(flows)} 个" if len(flows) > 6 else "")
        )
    lines.append("  快速体验: python -m scripts.mock_data drive --scenario all   # 进程内自测全部场景")
    lines.append("=" * 78)
    return "\n".join(lines)
