"""音频库：内置 + 用户自定义上传（AI 生成颂钵等）。

每条音频带三维标签：
    role      bowl 颂钵主音 | bg 背景音乐 | voice 心理暗示语音
    tone      五音 jue/zhi/gong/shang/yu（仅 bowl 必填）
    timbre    deep_low / bright_harm / nature_mix
    scene     explore/meditate/focus/relax/recharge/sleep（可空 = 通用）
    stage     voice 专用：baseline/arrive/initial_relax/deep_immersion/silence/closing（可空 = 全程）
    text      voice 专用：引导词文稿（暗示词原文，供字幕与合规审阅）
    setNo     voice 专用：套号，同一阶段多套引导词按场次轮换

库初始为空：音源数据尚未引进，由 POST /api/admin/audio 上传后即可被推荐。
"""

from __future__ import annotations

import json
import shutil
import threading
import uuid
import zlib
from datetime import datetime
from pathlib import Path

from ..core.config import BASE

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
LIB_FILE = DATA_DIR / "audio_library.json"
UPLOAD_DIR = DATA_DIR / "uploads"

ROLES = ("bowl", "bg", "voice")
TONES = ("jue", "zhi", "gong", "shang", "yu")
TIMBRES = ("deep_low", "bright_harm", "nature_mix")
SCENES = ("explore", "meditate", "focus", "relax", "recharge", "sleep")

# 进阶阶段：进场→初松→深浸→静默→收束（播放期）
STAGES = ("arrive", "initial_relax", "deep_immersion", "silence", "closing")
# 引导词阶段：多一个 baseline，对应 180 秒基线采集期的引导（工作梳理行 9）
VOICE_STAGES = ("baseline",) + STAGES
STAGE_LABELS = {
    "baseline": "基线（180 秒采集）",
    "arrive": "进场",
    "initial_relax": "初松",
    "deep_immersion": "深浸",
    "silence": "静默",
    "closing": "收束",
    "": "全程通用",
}
ALLOWED_EXT = (".mp3", ".wav", ".m4a", ".ogg", ".flac")

_lock = threading.Lock()


def _ensure() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    if not LIB_FILE.is_file():
        LIB_FILE.write_text(
            json.dumps({"version": 1, "items": []}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )


def load_library() -> dict:
    _ensure()
    return json.loads(LIB_FILE.read_text(encoding="utf-8"))


def save_library(lib: dict) -> None:
    _ensure()
    LIB_FILE.write_text(json.dumps(lib, ensure_ascii=False, indent=2), encoding="utf-8")


def list_audio(role: str | None = None, enabled_only: bool = True) -> list[dict]:
    items = load_library()["items"]
    if role:
        items = [i for i in items if i["role"] == role]
    if enabled_only:
        items = [i for i in items if i.get("enabled", True)]
    return items


def get_audio(audio_id: str) -> dict | None:
    for it in load_library()["items"]:
        if it["id"] == audio_id:
            return it
    return None


def add_audio(
    file_path: str | Path,
    *,
    role: str,
    title: str | None = None,
    audio_id: str | None = None,
    tone: str | None = None,
    timbre: str | None = None,
    scene: str | None = None,
    stage: str | None = None,
    source: str = "upload",
    tags: list[str] | None = None,
    duration: float | None = None,
    text: str | None = None,
    set_no: int | None = None,
    enabled: bool = True,
) -> dict:
    """登记一段音频。文件复制进 data/uploads，返回新条目。

    text/set_no 为引导词专用：文稿（暗示词原文，供字幕与合规审阅）与套号
    （同一阶段的多套引导词，按场次轮换）。
    """
    if role not in ROLES:
        raise ValueError(f"role 必须是 {ROLES} 之一")
    src = Path(file_path)
    if not src.is_file():
        raise FileNotFoundError(str(src))
    ext = src.suffix.lower()
    if ext not in ALLOWED_EXT:
        raise ValueError(f"不支持的音频格式 {ext}，允许 {ALLOWED_EXT}")
    if tone and tone not in TONES:
        raise ValueError(f"tone 必须是 {TONES} 之一")
    if timbre and timbre not in TIMBRES:
        raise ValueError(f"timbre 必须是 {TIMBRES} 之一")
    if scene and scene not in SCENES:
        raise ValueError(f"scene 必须是 {SCENES} 之一")
    if role == "voice" and stage and stage not in VOICE_STAGES:
        raise ValueError(f"stage 必须是 {VOICE_STAGES} 之一")

    with _lock:
        lib = load_library()
        existing = {i["id"] for i in lib["items"]}
        if audio_id and audio_id in existing:
            raise ValueError(f"音频编号重复：{audio_id}")
        aid = audio_id or f"au-{uuid.uuid4().hex[:8]}"
        dst = UPLOAD_DIR / f"{aid}{ext}"
        if src.resolve() != dst.resolve():
            shutil.copy2(src, dst)
        item = {
            "id": aid,
            "role": role,
            "title": title or src.stem,
            "file": dst.name,
            "tone": tone,
            "timbre": timbre,
            "scene": scene,
            "stage": stage,
            "setNo": set_no,
            "text": text,
            "source": source,
            "tags": tags or [],
            "durationSeconds": round(float(duration), 1) if duration else None,
            "enabled": bool(enabled),
            "createdAt": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        lib["items"].append(item)
        save_library(lib)
        return item


def remove_audio(audio_id: str, delete_file: bool = True) -> bool:
    with _lock:
        lib = load_library()
        item = next((i for i in lib["items"] if i["id"] == audio_id), None)
        if item is None:
            return False
        lib["items"] = [i for i in lib["items"] if i["id"] != audio_id]
        save_library(lib)
        if delete_file:
            p = UPLOAD_DIR / item["file"]
            if p.is_file():
                p.unlink()
        return True


def set_enabled(audio_id: str, enabled: bool) -> dict | None:
    with _lock:
        lib = load_library()
        for i in lib["items"]:
            if i["id"] == audio_id:
                i["enabled"] = bool(enabled)
                save_library(lib)
                return i
        return None


def audio_path(item: dict) -> Path:
    return UPLOAD_DIR / item["file"]


def pick_bowl(
    tone: str,
    scene: str,
    timbre: str,
    backup_tone: str | None = None,
    exclude: set[str] | None = None,
) -> dict:
    """按三维标签挑颂钵，逐级放宽；返回主推/备选与命中级别。"""
    exclude = exclude or set()
    pool = [i for i in list_audio("bowl", True) if i["id"] not in exclude]

    def _score(it: dict) -> tuple[int, int, int]:
        return (
            1 if it.get("tone") == tone else 0,
            1 if it.get("scene") == scene else 0,
            1 if it.get("timbre") == timbre else 0,
        )

    def _matches(title: str, check) -> list[dict]:
        return [i for i in pool if check(i)]

    candidates = _matches("tone+scene+timbre", lambda i: i.get("tone") == tone and i.get("scene") == scene and i.get("timbre") == timbre)
    level = "tone+scene+timbre"
    if not candidates:
        candidates = _matches("tone+scene", lambda i: i.get("tone") == tone and i.get("scene") == scene)
        level = "tone+scene"
    if not candidates:
        candidates = _matches("tone+timbre", lambda i: i.get("tone") == tone and i.get("timbre") == timbre)
        level = "tone+timbre"
    if not candidates:
        candidates = _matches("tone", lambda i: i.get("tone") == tone)
        level = "tone"
    if not candidates and backup_tone:
        candidates = _matches("backup_tone", lambda i: i.get("tone") == backup_tone)
        level = "backup_tone"
    if not candidates:
        candidates = pool
        level = "any_bowl"

    primary = max(candidates, key=lambda i: (_score(i), -len(i["id"]))) if candidates else None
    backup = None
    for it in sorted(candidates, key=lambda i: _score(i), reverse=True):
        if primary and it["id"] == primary["id"]:
            continue
        backup = it
        break
    return {"primary": primary, "backup": backup, "matchLevel": level, "candidates": len(pool)}


def pick_background(exclude: set[str] | None = None) -> dict | None:
    exclude = exclude or set()
    pool = [i for i in list_audio("bg", True) if i["id"] not in exclude]
    if not pool:
        return None
    # 简单轮转：取最早登记的未用背景
    return pool[0]


def voice_sets(stage: str) -> list[dict]:
    """某一阶段下已启用的全部引导词，按（套号, 编号）排序。"""
    pool = [i for i in list_audio("voice", True) if (i.get("stage") or "") == stage]
    return sorted(pool, key=lambda i: (i.get("setNo") or 0, str(i.get("id"))))


def pick_voice(stage: str, seed: str | None = None) -> dict | None:
    """心理暗示语音：某阶段有多套时按 seed 稳定轮换。

    seed 用会话 id：同一场体验固定同一套（不会中途换人声），不同场次错开。
    该阶段没有素材时退回「通用」引导词（stage 为空）。
    """
    sets = voice_sets(stage)
    if sets:
        if seed is None:
            return sets[0]
        idx = zlib.crc32(f"{seed}|{stage}".encode("utf-8")) % len(sets)
        return sets[idx]
    generic = [i for i in list_audio("voice", True) if not i.get("stage")]
    if not generic:
        return None
    idx = zlib.crc32(f"{seed or ''}|generic".encode("utf-8")) % len(generic)
    return generic[idx]


def voice_catalog() -> dict:
    """引导词总览（管理页/接口用）：每个阶段有几套、文稿是否齐、音频是否落地。"""
    groups: dict[str, list[dict]] = {s: [] for s in VOICE_STAGES}
    groups[""] = []
    for item in list_audio("voice", enabled_only=False):
        groups.setdefault(item.get("stage") or "", []).append({
            "id": item["id"],
            "title": item.get("title"),
            "setNo": item.get("setNo"),
            "text": item.get("text"),
            "enabled": item.get("enabled", True),
            "fileUrl": f"/api/audio/{item['id']}/file",
            "hasText": bool(item.get("text")),
            "hasFile": (UPLOAD_DIR / item["file"]).is_file(),
        })
    out = []
    for stage, items in groups.items():
        items.sort(key=lambda i: (i.get("setNo") or 0, str(i["id"])))
        if not items and stage == "":
            continue
        out.append({
            "stage": stage,
            "stageZh": STAGE_LABELS.get(stage, stage),
            "count": len(items),
            "sets": items,
        })
    return {"stages": out, "total": sum(g["count"] for g in out)}
