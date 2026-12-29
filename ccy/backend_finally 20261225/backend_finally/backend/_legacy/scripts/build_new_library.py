"""用「音频新」的故事/自然声替换原颂钵库（D0–D3 分档）。

与 rebuild_for_relaxation.py 的差别：
- 素材只有 21 条且分布集中（0.175–0.604），沿用绝对切点 0.42/0.54/0.66
  会让 D3 为空，推荐四档里有一档永远没有候选 → 改按分位切档（5/5/5/6）。
- 文件是 mp3 且放在 story/ 与 nature/ 两个来源目录，按来源打 timbreTag。
- 目录用 v4，原 v3 不动（要回退只需把 catalog 指回 v3）。
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

SRC = Path(r"D:/大三项目组/颂钵/音频新/_extract")
ROOT = Path(r"D:/大三项目组/颂钵/颂钵音频_分类_v4")
CATALOG = Path(r"D:/大三项目组/颂钵/backend/app/data/audio_catalog.json")
ANALYSIS = Path(r"D:/大三项目组/颂钵/backend/scripts/_analyze_new.json")

LEVELS = {
    0: ("最轻", "D0_最轻"),
    1: ("较轻", "D1_较轻"),
    2: ("较深", "D2_较深"),
    3: ("最深", "D3_最深"),
}

rows = json.loads(ANALYSIS.read_text(encoding="utf-8"))
assert rows, "分析结果为空"

# 分位切档：取排序后第 5 / 10 / 15 条的值，保证四档都有 5~6 条
calms = sorted(r["calmness"] for r in rows)
cuts = [calms[4], calms[9], calms[14]]


def level_of(c: float) -> int:
    if c <= cuts[0]:
        return 0
    if c <= cuts[1]:
        return 1
    if c <= cuts[2]:
        return 2
    return 3


items = []
counter = {0: 0, 1: 0, 2: 0, 3: 0}
distribution = {0: 0, 1: 0, 2: 0, 3: 0}

# 先建四个目录
for lv, (_, folder) in LEVELS.items():
    (ROOT / folder).mkdir(parents=True, exist_ok=True)

for r in sorted(rows, key=lambda r: (-r["calmness"], r["file"])):
    lv = level_of(r["calmness"])
    zh, folder = LEVELS[lv]
    counter[lv] += 1
    distribution[lv] += 1

    src = SRC / r["file"]
    dst = ROOT / folder / src.name
    if dst.exists():
        dst.unlink()
    shutil.move(str(src), str(dst))

    name = src.stem
    for suffix in ("视频音频", "音频"):
        if name.endswith(suffix) and len(name) > len(suffix):
            name = name[: -len(suffix)]
            break

    origin = "自然声" if r["file"].startswith("wu/") else "人声叙事"

    items.append(
        {
            "id": f"D{lv}-{counter[lv]:03d}",
            "title": name,
            "originalTitle": src.stem,
            "file": src.name,
            "folder": folder,
            "level": lv,
            "levelZh": zh,
            "calmness": r["calmness"],
            "durationSeconds": r["duration"],
            "baseFrequencyHz": r["f0"],
            "timbreTag": origin,
            "recommendedVolume": 0.4,
            "fadeInSeconds": 3.0,
            "fadeOutSeconds": 0.8,
            "caution": "",
            "placeholder": False,
        }
    )

catalog = {
    "catalogVersion": "catalog-4.0.0",
    "note": (
        "已由颂钵素材替换为「故事 / 自然声」素材（21 条）。分类仍按镇静深度 D0 最轻 → D3 最深，"
        "但切点改为分位切（素材分布集中，绝对切点会让 D3 为空）。"
        "calmness 沿用 0.28·lowness + 0.26·tail + 0.20·dark + 0.14·soft_attack + 0.12·still，"
        "未做重标定。由 scripts/build_new_library.py 生成，不要手改。"
    ),
    "audioRoot": str(ROOT).replace("\\", "/"),
    "calmnessNote": "calmness = 0.28·lowness + 0.26·tail + 0.20·dark + 0.14·soft_attack + 0.12·still，取值 0..1",
    "cuts": [round(c, 3) for c in cuts],
    "cutMode": "quantile",
    "levels": {str(lv): {"zh": zh, "folder": folder} for lv, (zh, folder) in LEVELS.items()},
    "count": len(items),
    "distribution": {LEVELS[lv][0]: n for lv, n in distribution.items()},
    "items": items,
}

CATALOG.write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")
print("cuts =", catalog["cuts"])
print("distribution =", catalog["distribution"])
print("saved", CATALOG)
