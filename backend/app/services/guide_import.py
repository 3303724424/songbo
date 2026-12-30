"""引导词（心理暗示语音）批量导入：表格 + 音频文件 → 音频库条目。

为什么单独一层：
    《颂钵项目工作梳理》行 9 要求「心理暗示语音/引导词：可用 AI 生成，基线 180 秒
    引导词准备几套」。一场体验只用一套，但要按场次轮换；健康学院交付的是
    「一张表 + 一个素材文件夹」，逐条手动上传不可维护，因此这里做表格驱动导入。

支持的表格：
    .csv（内置，utf-8 / gbk 自动识别）、.xlsx（需 openpyxl，缺失时给出明确提示）

表头中英文均可，别名见 HEADER_ALIAS；未知列忽略，缺列按默认值补齐。
必填：file（音频文件名）。建议填：stage、setNo、title、text、id。
"""

from __future__ import annotations

import csv
import io
import re
from pathlib import Path

from . import audio_lib as A

# ---------------------------------------------------------------- 表头别名 ----
# 兼容《颂钵字段与资产表》表 1 的写法：表头带换行与英文括号（编号\n(asset_id)），
# 一格多值（匹配规则与场景标签、主频 / 响度）在 normalize_row 里再拆。
HEADER_ALIAS: dict[str, tuple[str, ...]] = {
    "id": ("id", "audioId", "audio_id", "asset_id", "编号", "资产编号", "音频编号", "序号"),
    "role": ("role", "角色", "类型"),
    "category": ("category", "cat", "cat_en", "类别", "资产类别", "分类"),
    "stage": ("stage", "阶段", "环节"),
    "setNo": ("setNo", "set_no", "set", "套号", "套", "第几套"),
    "title": ("title", "标题", "名称", "曲名", "sound_name", "声音名称"),
    "file": ("file", "filename", "file_name", "文件名", "文件", "音频文件", "素材"),
    "rel_path": ("rel_path", "相对路径", "路径"),
    "text": ("text", "transcript", "script", "文稿", "文字", "文本", "暗示词", "引导词", "台词"),
    "source": ("source", "来源"),
    "enabled": ("enabled", "启用", "是否启用"),
    "tone": ("tone", "tone_tag", "五音", "五音归属", "音"),
    "wuxing_element": ("wuxing_element", "wuxing", "五行", "所属五行"),
    "timbre": ("timbre", "timbre_tag", "timbre_desc", "音色", "音色标签与听感"),
    "scene": ("scene", "场景"),
    "scenes": ("scenes", "scene_tag", "场景标签"),
    "match_scene": ("匹配规则与场景标签",),
    "match_rule": ("match_rule", "匹配规则"),
    "applicable_state": ("applicable_state", "适用状态与特质锚点", "适用状态", "特质锚点"),
    "material": ("material", "材质", "钵体材质"),
    "duration_sec": ("duration_sec", "duration", "时长", "时长秒"),
    "hz": ("hz", "pitch", "pitchHz", "pitch_hz", "fundamental_hz", "fundamental", "主频", "频率"),
    "hz_lufs": ("主频/响度", "hz/lufs"),
    "lufs": ("lufs", "loudness_lufs", "loudness", "响度"),
    "reference_note": ("reference_note", "note", "音名", "参考音"),
    "strike_count": ("strike_count", "strikes", "击数"),
}

# 类别 → 三音轨角色（表 1 用「五音主曲 / 开场配乐」，工作台 JSON 用 main_bowl / guide_bowl）
CATEGORY_ROLE = {
    "五音主曲": "bowl", "主曲": "bowl", "颂钵主曲": "bowl", "颂钵": "bowl",
    "main_bowl": "bowl", "mainbowl": "bowl", "main": "bowl",
    "开场配乐": "bg", "开场": "bg", "背景": "bg", "背景音乐": "bg",
    "guide_bowl": "bg", "guidebowl": "bg", "guide": "bg",
    "辅助声景": "bg", "辅助声音": "bg", "自然融音": "bg",
}

ROLE_ZH = {"颂钵": "bowl", "颂钵主音": "bowl", "背景": "bg", "背景音乐": "bg",
           "语音": "voice", "引导词": "voice", "暗示词": "voice", "人声": "voice"}
TONE_ZH = {"角": "jue", "徵": "zhi", "宫": "gong", "商": "shang", "羽": "yu"}
TIMBRE_ZH = {"低沉浑厚": "deep_low", "低沉": "deep_low",
             "清脆空灵": "bright_harm", "清脆": "bright_harm",
             "自然融音": "nature_mix", "自然": "nature_mix"}
SCENE_ZH = {"探索": "explore", "冥想": "meditate", "专注": "focus",
            "减压": "relax", "修复": "recharge", "助眠": "sleep"}
STAGE_ZH = {"基线": "baseline", "基线采集": "baseline", "采集": "baseline",
            "进场": "arrive", "入場": "arrive",
            "初松": "initial_relax", "深浸": "deep_immersion",
            "静默": "silence", "收束": "closing", "结束": "closing",
            "全程": "", "通用": "", "不限": ""}
STAGE_LABEL = {"baseline": "基线（180 秒采集）", "arrive": "进场",
               "initial_relax": "初松", "deep_immersion": "深浸",
               "silence": "静默", "closing": "收束", "": "全程通用"}
SOURCE_ZH = {"ai": "ai", "AI": "ai", "ai生成": "ai", "AI生成": "ai",
             "录制": "record", "人工": "record", "upload": "upload", "上传": "upload"}
TRUE_WORDS = {"1", "true", "yes", "y", "是", "启用", "开", "on"}


def _key(s: object) -> str:
    """把表头压成可比较的键：去空格、下划线、连字符并转小写。"""
    return str(s).strip().lower().replace(" ", "").replace("_", "").replace("-", "")


ALIAS_LOOKUP: dict[str, str] = {}
for _canon, _aliases in HEADER_ALIAS.items():
    for _a in _aliases:
        ALIAS_LOOKUP[_key(_a)] = _canon

# 表头里常见的分隔：换行、中英文括号、斜杠、竖线、逗号（编号\n(asset_id) / 主频 / 响度）
_HEADER_SPLIT = re.compile(r"[\n\r()（）/｜|,，]+")


def _header_candidates(header: object) -> list[str]:
    """一列表头可能带换行与英文括号：整串与每个片段都当候选键。"""
    raw = str(header or "")
    out = [raw]
    for piece in _HEADER_SPLIT.split(raw):
        if piece.strip():
            out.append(piece)
    return [_key(x) for x in out]


# ------------------------------------------------------------ 单元格取值 ----
def _tone_of(text: str) -> str:
    """五音归属：支持「角 · 木（肝）(jue)」，通用/不限 → 空。"""
    raw = str(text or "")
    low = raw.lower()
    for key in A.TONES:
        if re.search(rf"\b{key}\b", low):
            return key
    for zh, key in TONE_ZH.items():
        if zh in raw:
            return key
    if "universal" in low or "通用" in raw or "不限" in raw:
        return ""
    return low.strip()


def _timbre_of(text: str) -> str:
    """音色标签：支持「bright_harm（清脆空灵）｜起音明亮清朗」。"""
    raw = str(text or "")
    low = raw.lower()
    for key in A.TIMBRES:
        if key in low:
            return key
    for zh, key in TIMBRE_ZH.items():
        if zh in raw:
            return key
    return low.strip()


def _note_of(text: str) -> str:
    """音色标签后的听感描述（｜之后的部分）。"""
    raw = str(text or "")
    for sep in ("｜", "|"):
        if sep in raw:
            return raw.split(sep, 1)[1].strip()
    return ""


def _scenes_of_text(text: str) -> list[str]:
    """从一格文本里认出全部 scene_tag（[scene_tag: explore, relax] 或中文），保持表内顺序。"""
    raw = str(text or "")
    low = raw.lower()
    hits: list[tuple[int, str]] = []
    for key in A.SCENES:
        m = re.search(rf"\b{key}\b", low)
        if m:
            hits.append((m.start(), key))
    for zh, key in SCENE_ZH.items():
        idx = raw.find(zh)
        if idx >= 0:
            hits.append((idx, key))
    out: list[str] = []
    for _, key in sorted(hits):
        if key not in out:
            out.append(key)
    return out


def _match_rule_of(text: str) -> str:
    """匹配规则：去掉 [scene_tag: …] 尾巴，保留「木×平缓(本音) / …」。"""
    raw = str(text or "").strip()
    idx = raw.lower().find("[scene_tag")
    if idx >= 0:
        raw = raw[:idx]
    if "[" in raw:
        raw = raw.split("[", 1)[0]
    return " ".join(raw.split())


def _hz_lufs_of(text: str) -> tuple[float | None, float | None]:
    """主频/响度：支持「164.8 Hz / -19.0 LUFS」同一格，也支持纯数字。"""
    raw = str(text or "")
    pitch = lufs = None
    m_hz = re.search(r"(\d+(?:\.\d+)?)\s*(?:hz|赫兹)", raw, re.I)
    if m_hz:
        pitch = float(m_hz.group(1))
    m_lu = re.search(r"(-?\d+(?:\.\d+)?)\s*lufs", raw, re.I)
    if m_lu:
        lufs = float(m_lu.group(1))
    if pitch is None and lufs is None and raw.strip():
        plain = re.fullmatch(r"\s*(-?\d+(?:\.\d+)?)\s*", raw)
        if plain:
            pitch = float(plain.group(1))
    return pitch, lufs


# ------------------------------------------------------------------ 读表格 ----
def read_table(data: bytes, filename: str) -> list[dict]:
    """把表格字节流解析成字典列表（保留原始表头，供别名映射）。"""
    suffix = Path(filename or "").suffix.lower()
    if suffix in (".csv", ".txt", ""):
        return _read_csv(data)
    if suffix == ".xlsx":
        return _read_xlsx(data)
    if suffix == ".json":
        return _read_json(data)
    if suffix == ".xls":
        raise ValueError("不支持旧版 .xls，请另存为 .xlsx 或 .csv")
    raise ValueError(f"不支持的表格格式 {suffix}，请用 .csv / .xlsx / .json")


def _read_json(data: bytes) -> list[dict]:
    """规则工作台导出的建库 JSON：取 assets 资产数组（也接受裸数组）。"""
    import json  # noqa: WPS433

    try:
        obj = json.loads(data.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("JSON 解析失败，请确认是工作台导出的建库配置") from exc
    rows = obj.get("assets") if isinstance(obj, dict) else obj
    if not isinstance(rows, list) or not rows:
        raise ValueError("JSON 里没有 assets 资产数组")
    return [r for r in rows if isinstance(r, dict)]


def _read_csv(data: bytes) -> list[dict]:
    text = None
    for enc in ("utf-8-sig", "utf-8", "gbk", "gb18030"):
        try:
            text = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise ValueError("CSV 编码无法识别，请另存为 UTF-8")
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValueError("CSV 缺少表头行")
    return [{k: v for k, v in row.items() if k is not None} for row in reader]


def _read_xlsx(data: bytes) -> list[dict]:
    try:
        from openpyxl import load_workbook  # noqa: WPS433
    except ImportError as exc:  # pragma: no cover - 依赖缺失时才触发
        raise ValueError("解析 .xlsx 需要 openpyxl：pip install openpyxl（或改用 .csv）") from exc
    wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    ws = wb.worksheets[0]
    rows = list(ws.iter_rows(values_only=True))
    wb.close()
    if not rows:
        raise ValueError("表格为空")
    header = [("" if c is None else str(c)) for c in rows[0]]
    out: list[dict] = []
    for raw in rows[1:]:
        if all(c is None or str(c).strip() == "" for c in raw):
            continue
        out.append({header[i]: raw[i] for i in range(min(len(header), len(raw)))})
    return out


# ------------------------------------------------------------------ 规整行 ----
def map_row(raw: dict) -> dict[str, str]:
    """原始表头 → 规范字段名。重复列以先出现者为准。"""
    out: dict[str, str] = {}
    for k, v in raw.items():
        canon = next((ALIAS_LOOKUP[c] for c in _header_candidates(k) if c in ALIAS_LOOKUP), None)
        if not canon or canon in out:
            continue
        if isinstance(v, (list, tuple)):        # JSON 的 scene_tag 是数组
            out[canon] = ",".join(str(x) for x in v)
        else:
            out[canon] = "" if v is None else str(v).strip()
    return out


def normalize_row(raw: dict, default_role: str = "voice") -> dict:
    """一行原始表格 → add_audio 需要的字段。枚举非法时抛 ValueError。"""
    m = map_row(raw)

    category = m.get("category", "").strip()
    role_raw = m.get("role", "").strip()
    role = (ROLE_ZH.get(role_raw, role_raw.lower())
            or CATEGORY_ROLE.get(category)
            or CATEGORY_ROLE.get(category.lower())
            or default_role)
    if role not in A.ROLES:
        raise ValueError(f"role「{role_raw or category}」无效，应为 bowl / bg / voice")

    tone_raw = m.get("tone", "")
    tone = _tone_of(tone_raw)
    if tone and tone not in A.TONES:
        raise ValueError(f"五音「{tone_raw}」无效，应为 角/徵/宫/商/羽")

    timbre_raw = m.get("timbre", "")
    timbre = _timbre_of(timbre_raw)
    if timbre and timbre not in A.TIMBRES:
        raise ValueError(f"音色「{timbre_raw}」无效，应为 低沉浑厚/清脆空灵/自然融音")
    timbre_note = _note_of(timbre_raw)

    # 场景标签：一格可多个；「匹配规则与场景标签」里同时带规则与 scene_tag
    scene_text = " ".join(
        x for x in (m.get("scene", ""), m.get("scenes", ""), m.get("match_scene", "")) if x
    )
    scenes = _scenes_of_text(scene_text)
    scene_columns = f"{m.get('scene', '')} {m.get('scenes', '')}".strip()
    if scene_columns and not scenes:
        raise ValueError(f"场景「{scene_columns}」无效，应为 探索/冥想/专注/减压/修复/助眠")

    match_rule = _match_rule_of(m.get("match_rule", "") or m.get("match_scene", ""))

    stage_raw = m.get("stage", "")
    stage = STAGE_ZH.get(stage_raw, stage_raw.lower())
    if stage and role == "voice" and stage not in A.VOICE_STAGES:
        raise ValueError(f"阶段「{stage_raw}」无效，应为 基线/进场/初松/深浸/静默/收束")

    set_raw = m.get("setNo", "")
    set_no = None
    if set_raw:
        try:
            set_no = int(float(set_raw))
        except ValueError as exc:
            raise ValueError(f"套号「{set_raw}」不是数字") from exc

    enabled_raw = m.get("enabled", "")
    enabled = True if not enabled_raw else enabled_raw.lower() in TRUE_WORDS

    duration_sec = None
    dur_raw = m.get("duration_sec", "")
    if dur_raw:
        m_dur = re.search(r"\d+(?:\.\d+)?", dur_raw)
        if not m_dur:
            raise ValueError(f"时长「{dur_raw}」不是数字")
        duration_sec = float(m_dur.group(0))

    pitch_hz, lufs = _hz_lufs_of(m.get("hz_lufs", "") or m.get("hz", ""))
    if m.get("lufs", "").strip():
        m_lu = re.search(r"-?\d+(?:\.\d+)?", m["lufs"])
        if not m_lu:
            raise ValueError(f"响度「{m['lufs']}」不是数字")
        lufs = float(m_lu.group(0))

    file_name = Path(m.get("file", "")).name
    if not file_name:
        raise ValueError("缺少文件名（file 列）")

    source_raw = m.get("source", "")
    source = (SOURCE_ZH.get(source_raw)
              or SOURCE_ZH.get(source_raw.replace(" ", ""))
              or source_raw.lower()
              or "upload")

    return {
        "file": file_name,
        "role": role,
        "audio_id": m.get("id", "") or Path(file_name).stem,
        "title": m.get("title", "") or Path(file_name).stem,
        "tone": tone or None,
        "timbre": timbre or None,
        "scene": scenes[0] if scenes else None,
        "scenes": scenes,
        "stage": stage if role == "voice" else (stage or None),
        "set_no": set_no,
        "text": m.get("text", "") or None,
        "source": source,
        "enabled": enabled,
        # ---- 表 1 资产接收位 ----
        "category": category or None,
        "material": m.get("material", "") or None,
        "applicable_state": m.get("applicable_state", "") or None,
        "match_rule": match_rule or None,
        "timbre_note": timbre_note or None,
        "pitch_hz": pitch_hz,
        "lufs": lufs,
        "duration_sec": duration_sec,
        # ---- 工作台建库 JSON 的附加字段 ----
        "wuxing_element": m.get("wuxing_element", "") or None,
        "reference_note": m.get("reference_note", "") or None,
        "strike_count": _int_or_none(m.get("strike_count", "")),
        "rel_path": m.get("rel_path", "") or None,
    }


def _int_or_none(text: str) -> int | None:
    m = re.search(r"\d+", str(text or ""))
    return int(m.group(0)) if m else None


def plan_import(raw_rows: list[dict], default_role: str = "voice") -> tuple[list[dict], list[dict]]:
    """整表预检：返回 (可导入记录, 问题行)。不写盘。"""
    ok: list[dict] = []
    bad: list[dict] = []
    seen: set[str] = set()
    for i, raw in enumerate(raw_rows, start=2):  # 表头占第 1 行
        try:
            rec = normalize_row(raw, default_role)
        except ValueError as exc:
            bad.append({"row": i, "reason": str(exc)})
            continue
        if rec["audio_id"] in seen:
            bad.append({"row": i, "reason": f"表内编号重复：{rec['audio_id']}"})
            continue
        seen.add(rec["audio_id"])
        rec["row"] = i
        ok.append(rec)
    return ok, bad


def _probe_duration(path: Path) -> float | None:
    """读音频时长；没装 soundfile 就跳过（不影响导入）。"""
    try:
        import soundfile as sf  # noqa: WPS433

        return float(sf.info(str(path)).duration)
    except Exception:
        return None


def commit_import(records: list[dict], files: dict[str, Path]) -> dict:
    """按预检结果落库。files：文件名（小写）→ 本地路径。"""
    added: list[dict] = []
    errors: list[dict] = []
    warnings: list[dict] = []
    for rec in records:
        src = files.get(rec["file"].lower())
        if src is None:
            errors.append({"row": rec["row"], "reason": f"未找到音频文件「{rec['file']}」"})
            continue
        if A.get_audio(rec["audio_id"]) is not None:
            errors.append({"row": rec["row"], "reason": f"编号已存在：{rec['audio_id']}"})
            continue
        duration = rec.get("duration_sec") or _probe_duration(src)
        try:
            item = A.add_audio(
                src,
                role=rec["role"],
                title=rec["title"],
                audio_id=rec["audio_id"],
                tone=rec["tone"],
                timbre=rec["timbre"],
                scene=rec["scene"],
                scenes=rec.get("scenes"),
                category=rec.get("category"),
                material=rec.get("material"),
                applicable_state=rec.get("applicable_state"),
                match_rule=rec.get("match_rule"),
                timbre_note=rec.get("timbre_note"),
                pitch_hz=rec.get("pitch_hz"),
                lufs=rec.get("lufs"),
                wuxing_element=rec.get("wuxing_element"),
                reference_note=rec.get("reference_note"),
                strike_count=rec.get("strike_count"),
                rel_path=rec.get("rel_path"),
                stage=rec["stage"],
                source=rec["source"],
                text=rec["text"],
                set_no=rec["set_no"],
                enabled=rec["enabled"],
                duration=duration,
            )
        except (ValueError, FileNotFoundError) as exc:
            errors.append({"row": rec["row"], "reason": str(exc)})
            continue
        # 基线引导词要覆盖 180 秒采集期，太短会中途没声音，太长会拖进播放期
        if rec["role"] == "voice" and rec["stage"] == "baseline" and duration:
            if not 60 <= duration <= 200:
                warnings.append({
                    "row": rec["row"],
                    "reason": f"{rec['audio_id']} 时长 {duration:.0f}s，基线引导词建议 60–180s",
                })
        added.append({
            "id": item["id"], "role": item["role"], "stage": item.get("stage"),
            "setNo": item.get("setNo"), "title": item["title"],
            "durationSeconds": item.get("durationSeconds"),
            "text": (item.get("text") or "")[:40] or None,
        })
    return {"added": added, "errors": errors, "warnings": warnings,
            "addedCount": len(added), "errorCount": len(errors)}