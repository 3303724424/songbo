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
from pathlib import Path

from . import audio_lib as A

# ---------------------------------------------------------------- 表头别名 ----
HEADER_ALIAS: dict[str, tuple[str, ...]] = {
    "id": ("id", "audioId", "audio_id", "编号", "音频编号", "序号"),
    "role": ("role", "角色", "类型"),
    "stage": ("stage", "阶段", "环节"),
    "setNo": ("setNo", "set_no", "set", "套号", "套", "第几套"),
    "title": ("title", "标题", "名称", "曲名"),
    "file": ("file", "filename", "文件名", "文件", "音频文件", "素材"),
    "text": ("text", "transcript", "script", "文稿", "文字", "文本", "暗示词", "引导词", "台词"),
    "source": ("source", "来源"),
    "enabled": ("enabled", "启用", "是否启用"),
    "tone": ("tone", "五音", "音"),
    "timbre": ("timbre", "音色"),
    "scene": ("scene", "场景"),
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


# ------------------------------------------------------------------ 读表格 ----
def read_table(data: bytes, filename: str) -> list[dict]:
    """把表格字节流解析成字典列表（保留原始表头，供别名映射）。"""
    suffix = Path(filename or "").suffix.lower()
    if suffix in (".csv", ".txt", ""):
        return _read_csv(data)
    if suffix == ".xlsx":
        return _read_xlsx(data)
    if suffix == ".xls":
        raise ValueError("不支持旧版 .xls，请另存为 .xlsx 或 .csv")
    raise ValueError(f"不支持的表格格式 {suffix}，请用 .csv 或 .xlsx")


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
        canon = ALIAS_LOOKUP.get(_key(k))
        if not canon or canon in out:
            continue
        out[canon] = "" if v is None else str(v).strip()
    return out


def normalize_row(raw: dict, default_role: str = "voice") -> dict:
    """一行原始表格 → add_audio 需要的字段。枚举非法时抛 ValueError。"""
    m = map_row(raw)

    role_raw = m.get("role", "")
    role = ROLE_ZH.get(role_raw, role_raw.lower() or default_role)
    if role not in A.ROLES:
        raise ValueError(f"role「{role_raw}」无效，应为 bowl / bg / voice")

    tone_raw = m.get("tone", "")
    tone = TONE_ZH.get(tone_raw, tone_raw.lower())
    if tone and tone not in A.TONES:
        raise ValueError(f"五音「{tone_raw}」无效，应为 角/徵/宫/商/羽")

    timbre_raw = m.get("timbre", "")
    timbre = TIMBRE_ZH.get(timbre_raw, timbre_raw.lower())
    if timbre and timbre not in A.TIMBRES:
        raise ValueError(f"音色「{timbre_raw}」无效，应为 低沉浑厚/清脆空灵/自然融音")

    scene_raw = m.get("scene", "")
    scene = SCENE_ZH.get(scene_raw, scene_raw.lower())
    if scene and scene not in A.SCENES:
        raise ValueError(f"场景「{scene_raw}」无效，应为 探索/冥想/专注/减压/修复/助眠")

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
        "scene": scene or None,
        "stage": stage if role == "voice" else (stage or None),
        "set_no": set_no,
        "text": m.get("text", "") or None,
        "source": source,
        "enabled": enabled,
    }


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
        duration = _probe_duration(src)
        try:
            item = A.add_audio(
                src,
                role=rec["role"],
                title=rec["title"],
                audio_id=rec["audio_id"],
                tone=rec["tone"],
                timbre=rec["timbre"],
                scene=rec["scene"],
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