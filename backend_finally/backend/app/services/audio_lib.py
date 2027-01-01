"""音频库：内置 + 用户自定义上传（AI 生成颂钵等）。

每条音频带三维标签：
    role      bowl 颂钵主音 | bg 背景音乐 | voice 心理暗示语音
    tone      五音 jue/zhi/gong/shang/yu（仅 bowl 必填）
    timbre    deep_low / bright_harm / nature_mix
    scene     explore/meditate/focus/relax/recharge/sleep（可空 = 通用）
    stage     voice 专用：baseline/arrive/initial_relax/deep_immersion/silence/closing（可空 = 全程）
    text      voice 专用：引导词文稿（暗示词原文，供字幕与合规审阅）
    setNo     voice 专用：套号，同一阶段多套引导词按场次轮换

资产接收位（对齐《颂钵字段与资产表》表 1，收下即可用，不做二次加工）：
    category          类别（五音主曲 / 开场配乐 / 辅助声景…）
    scenes            多场景标签 scene_tag（1–6 个）；scene 保留为第一个，兼容旧检索
    material          材质（手工七合金铜钵 / 陶钵…）
    applicableState   适用状态与特质锚点
    matchRule         匹配规则（木×平缓(本音) / 水×正盛(水克火)…）
    timbreNote        音色标签后的听感描述（起音明亮清朗、起伏鲜明…）
    pitchHz / lufs    主频（Hz）/ 响度（LUFS）

库初始为空：音源数据尚未引进，由 POST /api/admin/audio 上传后即可被推荐。
"""

from __future__ import annotations

import json
import shutil
import threading
import uuid
import zlib
import math
import wave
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
    track_tier: str | None = None,
    title: str | None = None,
    audio_id: str | None = None,
    tone: str | None = None,
    timbre: str | None = None,
    scene: str | None = None,
    scenes: list[str] | None = None,
    category: str | None = None,
    material: str | None = None,
    applicable_state: str | None = None,
    match_rule: str | None = None,
    timbre_note: str | None = None,
    pitch_hz: float | str | None = None,
    lufs: float | str | None = None,
    wuxing_element: str | None = None,
    reference_note: str | None = None,
    strike_count: int | str | None = None,
    rel_path: str | None = None,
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

    scenes/category/material/applicable_state/match_rule/timbre_note/pitch_hz/lufs
    是《颂钵字段与资产表》表 1 的接收位：原样收下，检索只用 tone/scene(s)/timbre。
    """
    if track_tier is not None and track_tier not in ("main", "low_stim", "deep_tail", "fade_out"):
        raise ValueError("无效的 trackTier")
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
    clean_scenes: list[str] = []
    for s in list(scenes or []) + ([scene] if scene else []):
        s = str(s or "").strip().lower()
        if not s:
            continue
        if s not in SCENES:
            raise ValueError(f"scene_tag「{s}」无效，应为 {SCENES} 之一")
        if s not in clean_scenes:
            clean_scenes.append(s)
    scene = scene or (clean_scenes[0] if clean_scenes else None)
    if role == "voice" and stage and stage not in VOICE_STAGES:
        raise ValueError(f"stage 必须是 {VOICE_STAGES} 之一")
    pitch_hz = _optional_float(pitch_hz, "主频 hz")
    lufs = _optional_float(lufs, "响度 lufs")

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
            "trackTier": track_tier,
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
            # ---- 表 1 资产接收位 ----
            "scenes": clean_scenes,
            "category": category,
            "material": material,
            "applicableState": applicable_state,
            "matchRule": match_rule,
            "timbreNote": timbre_note,
            "pitchHz": pitch_hz,
            "lufs": lufs,
            "wuxingElement": wuxing_element,
            "referenceNote": reference_note,
            "strikeCount": _optional_int(strike_count),
            "relPath": rel_path,
        }
        lib["items"].append(item)
        save_library(lib)
        return item


def _optional_float(value: float | str | None, label: str) -> float | None:
    """可空数值字段：空值给 None，非数字报错（导入时能定位到行）。"""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    try:
        return round(float(value), 3)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label}「{value}」不是数字") from exc


def _optional_int(value: int | str | None) -> int | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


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


def item_scenes(item: dict) -> list[str]:
    """条目可命中的场景标签：优先多值 scenes，旧数据回落到单值 scene。"""
    scenes = item.get("scenes") or []
    if scenes:
        return list(scenes)
    return [item["scene"]] if item.get("scene") else []


def pick_bowl(
    tone: str,
    scene: str,
    timbre: str | None,
    backup_tone: str | None = None,
    exclude: set[str] | None = None,
    size: int = 4,
) -> dict:
    """按三维标签挑颂钵，逐级放宽；返回主推/备选与命中级别。

    场景按表 1 的 scene_tag 多值匹配：一个音可以同时属于 explore/relax/recharge。
    `pool` 是服务端保留的备选池（含当前主推，默认 3–4 首），不下发前端。
    """
    exclude = exclude or set()
    pool = [i for i in list_audio("bowl", True) if i["id"] not in exclude]

    def _scene_ok(it: dict) -> bool:
        return scene in item_scenes(it)

    def _score(it: dict) -> tuple[int, int, int]:
        return (
            1 if it.get("tone") == tone else 0,
            1 if _scene_ok(it) else 0,
            1 if timbre and it.get("timbre") == timbre else 0,
        )

    def _matches(title: str, check) -> list[dict]:
        return [i for i in pool if check(i)]

    candidates = _matches("tone+scene+timbre", lambda i: i.get("tone") == tone and _scene_ok(i) and i.get("timbre") == timbre)
    level = "tone+scene+timbre"
    if not candidates:
        candidates = _matches("tone+scene", lambda i: i.get("tone") == tone and _scene_ok(i))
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
    ranked = sorted(pool, key=lambda i: (_score(i), -len(i["id"])), reverse=True)
    if primary:
        ranked = [primary] + [i for i in ranked if i["id"] != primary["id"]]
    backup = next((i for i in ranked if primary is None or i["id"] != primary["id"]), None)
    return {
        "primary": primary,
        "backup": backup,
        "matchLevel": level,
        "candidates": len(pool),
        "pool": ranked[:max(1, int(size))],
    }


def pick_background(scene: str | None = None, exclude: set[str] | None = None) -> dict | None:
    """开场/背景配乐：优先命中该场景开场（G01–G03），没有就取最早登记的。"""
    exclude = exclude or set()
    pool = [i for i in list_audio("bg", True) if i["id"] not in exclude]
    if not pool:
        return None
    matched = [i for i in pool if scene and scene in item_scenes(i)]
    return (matched or pool)[0]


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


def baseline_voice_queue(seed: str, seconds: float) -> list[dict]:
    """Keep the existing seeded first choice; each eligible clip occurs once.

    Measure the actual file, rounding duration upward. Unknown durations are
    excluded rather than risk cutting off a guide at the baseline deadline.
    """
    if seconds <= 0:
        return []
    pool = voice_sets("baseline") or [i for i in list_audio("voice", True) if not i.get("stage")]
    first = pick_voice("baseline", seed=seed)
    if first:
        pool = [first] + [i for i in pool if i["id"] != first["id"]]
    result = []
    remaining = float(seconds)
    seen = set()
    for item in pool:
        if item["id"] in seen:
            continue
        seen.add(item["id"])
        path = UPLOAD_DIR / item["file"]
        try:
            if path.suffix.lower() == ".wav":
                with wave.open(str(path), "rb") as audio:
                    duration = audio.getnframes() / audio.getframerate()
            else:
                import soundfile
                duration = soundfile.info(str(path)).duration
            if not math.isfinite(duration) or duration <= 0:
                continue
            duration = math.ceil(duration * 1000) / 1000
        except Exception:
            continue
        cost = duration + (10 if result else 0)
        if cost > remaining:
            break
        result.append({**item, "durationSeconds": duration})
        remaining -= cost
    return result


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
