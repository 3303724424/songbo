"""三层音频库：颂钵主音轨（按拍频分四段，对应放松四档）、背景音、前置引导。

**音频按拍频分类，四段与放松四档一一对应**（互补：拍频越慢越深）：

    0.5-4Hz Delta  → D3 极深放松  （紧张时给）
    4-8Hz   Theta  → D2 深度放松
    8-13Hz  Alpha  → D1 中度放松
    13-30Hz Beta   → D0 轻度放松  （放松时给）

calmness 只在段内重标定后用于同档排序，不参与跨档判定：
实测它与拍频段不相关（Beta 段中位数 0.634 反而高于 Delta 的 0.571），
拿它定档会得出"放松档给的音频比紧张档更沉"这种自相矛盾的结果。
"""

from __future__ import annotations

import json
import re
import shutil
from collections import Counter, defaultdict
from pathlib import Path

import soundfile as sf

ROOT = Path(r"D:/大三项目组/颂钵")
BOWL_DIR = ROOT / "颂钵音频_放松分档"
BOWL_DIR_OLD = ROOT / "音频001_拍频分区"
BG_DIR = ROOT / "颂钵音频_分类_v4"
GUIDE_DIR = ROOT / "音频" / "引导"
DATA = ROOT / "backend" / "app" / "data"

ANALYSIS = ROOT / "backend" / "scripts" / "_analyze_bowl.json"
BG_ANALYSIS = ROOT / "backend" / "scripts" / "_analyze_new.json"

CUTS = (0.42, 0.54, 0.66)
LEVELS = {
    0: ("轻度放松", "D0_轻度放松"),
    1: ("中度放松", "D1_中度放松"),
    2: ("深度放松", "D2_深度放松"),
    3: ("极深放松", "D3_极深放松"),
}

# 音频按拍频分四段，四段与放松四档一一对应（互补：拍频越慢越深）。
# 档位由拍频段决定，calmness 只在段内重标定后用于同档排序——
# 实测 calmness 与拍频段不相关（Beta 段反而更高），拿它跨段定档会自相矛盾。
LEVEL_BY_BAND = {
    "13-30Hz拍频": 0,
    "8-13Hz拍频": 1,
    "4-8Hz拍频": 2,
    "0.5-4Hz拍频": 3,
    "无拍频": 1,
}
# 各档的目标 calmness 区间：段内 min-max 映射到这里，同档排序才有意义
CALM_RANGE = {0: (0.12, 0.38), 1: (0.38, 0.55), 2: (0.55, 0.72), 3: (0.72, 0.92)}

BAD_WORDS = {"治愈": "舒缓", "治疗": "放松", "疗效": "感受", "疗程": "过程"}
BAND_SUFFIX = re.compile(
    r"[（(]\s*(?:无\s*|[\d.]+\s*[-–]\s*[\d.]+\s*Hz\s*)?拍频\s*[）)]", re.I
)
BAND_IN_NAME = re.compile(r"[\d.]+\s*[-–]\s*[\d.]+\s*Hz\s*拍频", re.I)


def clean_title(name: str) -> str:
    """去掉拍频后缀与残留的拍频字样，再净化合规禁用词。"""
    name = BAND_SUFFIX.sub("", name)
    name = BAND_IN_NAME.sub("", name).strip(" _-—（）()")
    for bad, good in BAD_WORDS.items():
        name = name.replace(bad, good)
    return name or "颂钵音频"


def level_of(c: float) -> int:
    if c <= CUTS[0]:
        return 0
    if c <= CUTS[1]:
        return 1
    if c <= CUTS[2]:
        return 2
    return 3


# 上一版把素材按拍频分在四个目录里，先整体挪到新根目录，再按档位重排
if BOWL_DIR_OLD.is_dir() and not BOWL_DIR.exists():
    BOWL_DIR_OLD.rename(BOWL_DIR)
elif BOWL_DIR_OLD.is_dir() and BOWL_DIR.exists():
    for sub in BOWL_DIR_OLD.iterdir():
        if sub.is_dir():
            for f in sub.iterdir():
                shutil.move(str(f), str(BOWL_DIR / f.name))
            sub.rmdir()
    BOWL_DIR_OLD.rmdir()

for _, folder in LEVELS.values():
    (BOWL_DIR / folder).mkdir(parents=True, exist_ok=True)


def locate(name: str) -> Path | None:
    """在任意子目录里找文件：目录名换过几轮，不能按固定路径拼。"""
    for sub in BOWL_DIR.iterdir():
        if sub.is_dir():
            cand = sub / name
            if cand.is_file():
                return cand
    return None


rows = json.loads(ANALYSIS.read_text(encoding="utf-8"))

by_band: dict[str, list[dict]] = defaultdict(list)
for r in rows:
    by_band[r["band"]].append(r)

# 段内 calmness 重标定：保留段内顺序，落到该档的目标区间。
# 不重标定的话，Beta 段（calmness 更高）被划到最轻档后，
# 与 target=0.10 的贴合度会全部归零，同档排序失效。
calm_map: dict[tuple[str, str], float] = {}
for band, group in by_band.items():
    lv = LEVEL_BY_BAND.get(band, 1)
    lo, hi = CALM_RANGE[lv]
    vals = [g["calmness"] for g in group]
    vmin, vmax = min(vals), max(vals)
    span = (vmax - vmin) or 1.0
    for g in group:
        calm_map[(band, g["file"])] = lo + (g["calmness"] - vmin) / span * (hi - lo)

seen_titles: Counter = Counter()
counter: Counter = Counter()
distribution: Counter = Counter()
items = []

# 先按档位、再按段内镇静度排序，保证 id 稳定
for r in sorted(
    rows, key=lambda x: (LEVEL_BY_BAND.get(x["band"], 1), x["calmness"], x["file"])
):
    lv = LEVEL_BY_BAND.get(r["band"], 1)
    zh, folder = LEVELS[lv]
    name = Path(r["file"]).name
    src = locate(name)
    if src is None:
        print("MISSING", name)
        continue
    dst = BOWL_DIR / folder / name
    if src.resolve() != dst.resolve():
        shutil.move(str(src), str(dst))

    counter[lv] += 1
    distribution[zh] += 1

    title = clean_title(Path(name).stem)
    seen_titles[title] += 1
    if seen_titles[title] > 1:
        title = f"{title} ({seen_titles[title]})"

    items.append(
        {
            "id": f"D{lv}-{counter[lv]:03d}",
            "title": title,
            "originalTitle": Path(name).stem,
            "sourceBand": r["band"],
            "file": name,
            "folder": folder,
            "level": lv,
            "levelZh": zh,
            "calmness": round(calm_map[(r["band"], r["file"])], 4),
            "rawCalmness": r["calmness"],
            "durationSeconds": r["duration"],
            "baseFrequencyHz": r["f0"],
            "timbreTag": "颂钵",
            "recommendedVolume": 0.4,
            "fadeInSeconds": 3.0,
            "fadeOutSeconds": 0.8,
            "caution": "",
            "placeholder": False,
        }
    )

for sub in list(BOWL_DIR.iterdir()):
    if sub.is_dir() and sub.name not in {f for _, f in LEVELS.values()}:
        if not any(sub.iterdir()):
            sub.rmdir()

catalog = {
    "catalogVersion": "catalog-8.0.0",
    "note": (
        "颂钵主音轨，按拍频分四段并对应放松四档："
        "0.5-4Hz→D3 极深放松、4-8Hz→D2 深度放松、8-13Hz→D1 中度放松、13-30Hz→D0 轻度放松。"
        "互补匹配：越紧张给拍频越慢、听感越深的一端。"
        "calmness 为段内重标定值，仅用于同档排序，不可跨档比较。"
        "由 scripts/build_three_layers.py 生成，不要手改。"
    ),
    "audioRoot": str(BOWL_DIR).replace("\\", "/"),
    "calmnessNote": "calmness 段内重标定：D0 0.12-0.38 / D1 0.38-0.55 / D2 0.55-0.72 / D3 0.72-0.92",
    "cuts": list(CUTS),
    "cutMode": "band",
    "bandToLevel": dict(LEVEL_BY_BAND),
    "levels": {
        str(i): {"zh": zh, "folder": folder} for i, (zh, folder) in LEVELS.items()
    },
    "count": len(items),
    "distribution": dict(distribution),
    "items": items,
}
(DATA / "audio_catalog.json").write_text(
    json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8"
)

# ---- 背景音：从故事/自然分析结果重建（不能读 catalog，它已被覆盖）----
BG_CUTS = (0.463, 0.513, 0.547)


def bg_level(c: float) -> int:
    if c <= BG_CUTS[0]:
        return 0
    if c <= BG_CUTS[1]:
        return 1
    if c <= BG_CUTS[2]:
        return 2
    return 3


# 背景音仍留在 v4 的旧目录（D0_最轻…），与颂钵的新目录名不同，不能共用 LEVELS
BG_FOLDERS = {0: "D0_最轻", 1: "D1_较轻", 2: "D2_较深", 3: "D3_最深"}

bg_rows = sorted(
    json.loads(BG_ANALYSIS.read_text(encoding="utf-8")),
    key=lambda r: (-r["calmness"], r["file"]),
)
bg_counter: Counter = Counter()
bg_items = []
for r in bg_rows:
    lv = bg_level(r["calmness"])
    bg_counter[lv] += 1
    name = Path(r["file"]).name
    bg_items.append(
        {
            "id": f"D{lv}-{bg_counter[lv]:03d}",
            "title": Path(name).stem,
            "file": name,
            "folder": BG_FOLDERS[lv],
            "durationSeconds": r["duration"],
            "origin": "自然声" if r["file"].startswith("wu/") else "人声叙事",
        }
    )
bg = {
    "catalogVersion": "bg-1.0.0",
    "note": "背景音（故事 16 / 自然声 5），与颂钵主音轨叠加播放，音量低于主音轨。",
    "audioRoot": str(BG_DIR).replace("\\", "/"),
    "count": len(bg_items),
    "items": bg_items,
}
(DATA / "background_catalog.json").write_text(
    json.dumps(bg, ensure_ascii=False, indent=2), encoding="utf-8"
)

# ---- 引导 ----
GUIDE_DIR.mkdir(parents=True, exist_ok=True)
src_guide = ROOT / "音频新" / "人声引导(1).mp3"
dst_guide = GUIDE_DIR / "guide.mp3"
if src_guide.is_file() and not dst_guide.exists():
    shutil.copy2(src_guide, dst_guide)
info = sf.info(str(dst_guide))
guide = {
    "catalogVersion": "guide-1.0.0",
    "note": "前置人声引导。播完才计时颂钵时长，引导本身不计入干预时长。",
    "audioRoot": str(GUIDE_DIR).replace("\\", "/"),
    "items": [
        {
            "id": "guide-001",
            "title": "人声引导",
            "file": dst_guide.name,
            "durationSeconds": round(float(info.duration), 1),
        }
    ],
}
(DATA / "guide_catalog.json").write_text(
    json.dumps(guide, ensure_ascii=False, indent=2), encoding="utf-8"
)

print("bowl   =", len(items), dict(distribution))
print("bg     =", len(bg_items))
print("guide  =", guide["items"][0]["durationSeconds"], "s")
