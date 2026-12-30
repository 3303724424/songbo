"""颂钵音频接口（播放侧的唯一入口）。

目的：把"选哪首钵音、从哪个地址取、音量多少、几秒后进"从业务代码里抽出来，
     换音源时只改这一层，session / 报告 / 前端都不用动。

三种策略（`BOWL_AUDIO_PROVIDER` 环境变量，默认 auto）：
    auto     有真实录音就用真实录音，没有就用模拟音（当前状态：库空 → 模拟音）
    mock     强制用模拟音（演示、联调、无网环境；结果可复现）
    library  只用真实录音，缺哪个音就回落模拟并标 fallback=true

对外契约（前后端共用，字段改名算破坏性变更）：
    provider         实际来源 mock|library
    policy           请求的策略 auto|mock|library
    trackId          稳定标识（mock-jue / 库内音频 id）
    tone / toneZh    五音键与中文名
    title            曲名
    url              可直接喂给 <audio> 的地址（支持 Range，便于拖动与循环）
    durationSeconds  时长；0 表示未知
    loop             是否应循环
    gainDb           起手音量增益（负数为压低）
    leadInSeconds    进场前静默留白秒数
    placeholder      true = 这不是最终音源，验收可用、上线要换
    fallback         本次是否因缺真实音而回落
    note             给人看的一句话说明

模拟音由 `app/core/bowl_synth.py` 现场合成 5 个音各一版 WAV 并落盘缓存，
不是占位静音，所以音量衰减、循环、进场留白都能真实验收。
"""

from __future__ import annotations

import os
from pathlib import Path

from ..core import bowl_synth as S
from . import audio_lib as A

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
MOCK_DIR = DATA_DIR / "mock_bowl"

POLICY_ENV = "BOWL_AUDIO_PROVIDER"
POLICIES = ("auto", "mock", "library")
DEFAULT_POLICY = "auto"
DEFAULT_SECONDS = S.DEFAULT_SECONDS

# 契约字段（写进 /api/meta，前端与测试据此校验）
CONTRACT_FIELDS = (
    "provider", "policy", "trackId", "tone", "toneZh", "title", "url",
    "durationSeconds", "loop", "gainDb", "leadInSeconds",
    "placeholder", "fallback", "note",
)


def policy() -> str:
    """当前策略；非法值退回 auto。"""
    raw = (os.environ.get(POLICY_ENV) or "").strip().lower()
    return raw if raw in POLICIES else DEFAULT_POLICY


def tones() -> tuple[str, ...]:
    return S.TONES


def _meta(tone: str) -> dict:
    if tone not in S.TONE_META:
        raise ValueError(f"tone 必须是 {S.TONES} 之一，收到 {tone!r}")
    return S.TONE_META[tone]


def _library_track(tone: str, item: dict | None = None) -> dict | None:
    """在音频库里找该音的真实录音；找不到或文件不在盘上就返回 None。"""
    if item is None:
        pool = [i for i in A.list_audio("bowl", True) if i.get("tone") == tone]
        pool = [i for i in pool if (A.UPLOAD_DIR / i.get("file", "")).is_file()]
        if not pool:
            return None
        item = sorted(pool, key=lambda i: str(i.get("id")))[0]
    elif not (A.UPLOAD_DIR / item.get("file", "")).is_file():
        return None
    dur = item.get("duration") or item.get("durationSeconds") or 0
    try:
        dur = round(float(dur), 2)
    except (TypeError, ValueError):
        dur = 0.0
    return {
        "provider": "library",
        "trackId": str(item.get("id")),
        "tone": tone,
        "toneZh": _meta(tone)["ij"],
        "title": item.get("title") or _meta(tone)["track"],
        "url": f"/api/audio/{item['id']}/file",
        "durationSeconds": dur,
        "loop": True,
        "placeholder": False,
        "fallback": False,
        "note": "音频库真实录音",
    }


def _mock_track(tone: str, seconds: float = DEFAULT_SECONDS, *, fallback: bool = False,
                reason: str = "") -> dict:
    meta = _meta(tone)
    note = "模拟钵音（合成，非最终音源）"
    if fallback:
        note = f"库里没有{meta['ij']}音真实录音，暂用模拟钵音"
        if reason:
            note += f"（{reason}）"
    return {
        "provider": "mock",
        "trackId": f"mock-{tone}",
        "tone": tone,
        "toneZh": meta["ij"],
        "title": f"{meta['track']}·模拟钵音",
        "url": f"/api/bowl/audio/mock-{tone}",
        "durationSeconds": round(float(seconds), 2),
        "loop": True,
        "placeholder": True,
        "fallback": fallback,
        "note": note,
    }


def resolve(
    tone: str,
    *,
    gain_db: float = 0.0,
    lead_in: int = 0,
    seconds: float = DEFAULT_SECONDS,
    library_item: dict | None = None,
) -> dict:
    """按当前策略给出这次要播的钵音（含音量与进场参数）。"""
    pol = policy()
    track: dict | None = None
    if pol in ("auto", "library"):
        track = _library_track(tone, library_item)
        if track is None:
            track = _mock_track(
                tone, seconds,
                fallback=(pol == "library"),
                reason="" if pol == "library" else "",
            )
    else:
        track = _mock_track(tone, seconds)
    track["policy"] = pol
    try:
        track["gainDb"] = round(float(gain_db), 1)
    except (TypeError, ValueError):
        track["gainDb"] = 0.0
    try:
        track["leadInSeconds"] = int(max(0, lead_in))
    except (TypeError, ValueError):
        track["leadInSeconds"] = 0
    return track


def catalog(seconds: float = DEFAULT_SECONDS) -> dict:
    """五个音各一条可播条目（前端试听、管理页自检用）。"""
    tones = []
    for tone in S.TONES:
        meta = _meta(tone)
        real = _library_track(tone)
        tones.append({
            "tone": tone,
            "toneZh": meta["ij"],
            "track": meta["track"],
            "pitchHz": meta["pitch"],
            "element": meta["element"],
            "hasReal": real is not None,
            "preview": real or _mock_track(tone, seconds),
        })
    return {
        "policy": policy(),
        "provider": "library" if any(t["hasReal"] for t in tones) and policy() != "mock" else "mock",
        "sampleRate": S.SAMPLE_RATE,
        "defaultSeconds": round(float(seconds), 2),
        "maxSeconds": S.MAX_SECONDS,
        "tones": tones,
    }


def mock_file(track_id: str, seconds: float = DEFAULT_SECONDS) -> Path:
    """mock-<tone> → 合成好的 WAV 路径（首次访问时生成，之后复用缓存）。"""
    tid = (track_id or "").strip()
    if tid.startswith("mock-"):
        tid = tid[5:]
    if tid not in S.TONE_META:
        raise KeyError(track_id)
    seconds = float(min(S.MAX_SECONDS, max(S.MIN_SECONDS, seconds)))
    path = MOCK_DIR / f"{tid}_{int(round(seconds))}s.wav"
    return S.write_wav(path, tid, seconds)


def describe() -> dict:
    """写进 /api/meta 的能力描述（前端与验收脚本读这里，不读源码）。"""
    return {
        "policy": policy(),
        "policies": list(POLICIES),
        "env": POLICY_ENV,
        "tones": {t: {"toneZh": m["ij"], "track": m["track"], "pitchHz": m["pitch"]}
                  for t, m in S.TONE_META.items()},
        "sampleRate": S.SAMPLE_RATE,
        "defaultSeconds": DEFAULT_SECONDS,
        "maxSeconds": S.MAX_SECONDS,
        "contract": list(CONTRACT_FIELDS),
        "endpoints": {
            "catalog": "GET /api/bowl/catalog",
            "file": "GET /api/bowl/audio/{trackId}?seconds=60（支持 Range）",
        },
        "doc": "docs/颂钵音频接口.md",
        "note": "库空时自动使用模拟钵音；上传真实录音后 auto 策略会自动切过去",
    }