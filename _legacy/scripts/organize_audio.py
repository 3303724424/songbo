"""按六情分类结果，把音频归入各自文件夹，方便算法筛选。

用法

    python scripts/organize_audio.py --dry-run     # 只看会怎么分，不动文件
    python scripts/organize_audio.py               # 复制（默认，原目录不动）
    python scripts/organize_audio.py --move        # 移动（原目录会被清空）

默认复制而不是移动：约 90 条判定的领先优势小于 0.05，还需要人工复核。
原目录保留着，复核完再决定要不要删。

目录结构

    颂钵音频_分类/
        01_喜_joy/
        02_怒_anger/
        03_哀_sorrow/
        04_乐_ease/
        05_爱_love/
        06_恶_aversion/
        manifest.csv      逐条：文件名 / 情绪 / 置信度 / 时长 / 特征
        folders.json      文件夹 → 情绪键映射，供程序读取
        README.md         给人看的说明
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
import sys

SRC_DIR = r"D:/大三项目组/颂钵/颂钵音频001"
MAP_JSON = r"D:/大三项目组/颂钵/backend/app/data/audio_emotion_map.json"
# v2：情绪体系换成 6 类基本情绪。旧目录 `颂钵音频_分类`（喜/怒/哀/乐/爱/恶）
# 完整保留作为对照与回退，两边文件夹名不通用，不要混读。
OUT_DIR = r"D:/大三项目组/颂钵/颂钵音频_分类_v2"

# 顺序按需求方给定的次序（喜悦→惊讶→悲伤→愤怒→恐惧→厌恶），
# 数字前缀保证文件管理器与脚本里的排序稳定。
FOLDER_ORDER: tuple[tuple[str, str, str], ...] = (
    ("01", "喜悦", "joy"),
    ("02", "惊讶", "surprise"),
    ("03", "悲伤", "sadness"),
    ("04", "愤怒", "anger"),
    ("05", "恐惧", "fear"),
    ("06", "厌恶", "disgust"),
)


def folder_name(zh: str, key: str) -> str:
    for num, z, k in FOLDER_ORDER:
        if z == zh:
            return f"{num}_{z}_{k}"
    return f"99_{zh}_{key}"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="只打印计划，不写文件")
    parser.add_argument("--move", action="store_true", help="移动而非复制")
    parser.add_argument("--force", action="store_true", help="目标已存在时覆盖")
    args = parser.parse_args()

    payload = json.load(open(MAP_JSON, encoding="utf-8"))
    items = payload["items"]

    plan: dict[str, list[dict]] = {}
    missing: list[str] = []
    for item in items:
        src = os.path.join(SRC_DIR, item["file"])
        if not os.path.exists(src):
            missing.append(item["file"])
            continue
        plan.setdefault(item["emotion_zh"], []).append(item)

    print(f"分类结果 {len(items)} 条，源目录匹配到 {sum(len(v) for v in plan.values())} 条")
    if missing:
        print(f"  ⚠️ 源目录缺失 {len(missing)} 个（已跳过）：{missing[:3]}")

    print("\n=== 分组计划 ===")
    for num, zh, key in FOLDER_ORDER:
        n = len(plan.get(zh, []))
        print(f"  {num}_{zh}_{key:9s} {n:3d} 个")

    if args.dry_run:
        print("\n--dry-run：未写入任何文件")
        return

    os.makedirs(OUT_DIR, exist_ok=True)
    action = shutil.move if args.move else shutil.copy2
    verb = "移动" if args.move else "复制"

    done = 0
    for zh, rows in plan.items():
        key = next(k for _, z, k in FOLDER_ORDER if z == zh)
        target_dir = os.path.join(OUT_DIR, folder_name(zh, key))
        os.makedirs(target_dir, exist_ok=True)
        for item in rows:
            src = os.path.join(SRC_DIR, item["file"])
            dst = os.path.join(target_dir, item["file"])
            if os.path.exists(dst) and not args.force:
                continue
            action(src, dst)
            done += 1
        print(f"  {verb} {zh}: {len(rows)} 个 → {target_dir}")

    # manifest.csv：逐条记录，方便人工复核与程序读取
    manifest = os.path.join(OUT_DIR, "manifest.csv")
    with open(manifest, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(
            [
                "folder",
                "file",
                "emotion_zh",
                "emotion_key",
                "source",
                "margin",
                "score",
                "seconds",
                "f0_hz",
                "centroid_hz",
                "lowness",
                "flatness",
                "rise_s",
                "tail_s",
            ]
        )
        for num, zh, key in FOLDER_ORDER:
            for item in sorted(plan.get(zh, []), key=lambda x: -x["margin"]):
                r = item["raw"]
                w.writerow(
                    [
                        folder_name(zh, key),
                        item["file"],
                        zh,
                        item["emotion"],
                        item["source"],
                        item["margin"],
                        item["score"],
                        item["seconds"],
                        r["f0"],
                        r["centroid"],
                        r["lowness"],
                        r["flatness"],
                        r["rise"],
                        r["tail"],
                    ]
                )

    folders = {
        folder_name(zh, key): {
            "emotion": key,
            "zh": zh,
            "count": len(plan.get(zh, [])),
        }
        for _, zh, key in FOLDER_ORDER
    }
    with open(os.path.join(OUT_DIR, "folders.json"), "w", encoding="utf-8") as fh:
        json.dump(
            {
                "note": "文件夹 → 情绪键映射。读取时用 emotion 字段，不要解析中文目录名。",
                "sourceDir": SRC_DIR,
                "total": sum(v["count"] for v in folders.values()),
                "folders": folders,
            },
            fh,
            ensure_ascii=False,
            indent=1,
        )

    low = sum(1 for items_ in plan.values() for x in items_ if x["source"] == "acoustic" and x["margin"] < 0.05)
    readme = os.path.join(OUT_DIR, "README.md")
    with open(readme, "w", encoding="utf-8") as fh:
        fh.write(
            "# 颂钵音频 · 六情分类目录\n\n"
            f"由 `backend/scripts/organize_audio.py` 从 `{SRC_DIR}` {verb}而来，共 "
            f"{sum(v['count'] for v in folders.values())} 个文件。\n\n"
            "| 文件夹 | 情绪键 | 数量 |\n| --- | --- | --- |\n"
            + "".join(
                f"| `{name}` | `{info['emotion']}` | {info['count']} |\n"
                for name, info in folders.items()
            )
            + "\n## 读取方式\n\n"
            "不要解析中文目录名——用 `folders.json` 里的 `emotion` 字段，或直接的英文键：\n\n"
            "```python\n"
            "import json, pathlib\n"
            "root = pathlib.Path('颂钵音频_分类')\n"
            "meta = json.loads((root / 'folders.json').read_text(encoding='utf-8'))\n"
            "for folder, info in meta['folders'].items():\n"
            "    for f in (root / folder).glob('*'):\n"
            "        ...  # info['emotion'] 就是 joy / anger / sorrow / ease / love / aversion\n"
            "```\n\n"
            "## 复核提醒\n\n"
            f"- `manifest.csv` 里 `source=name` 表示采用文件名的人工标注，`source=acoustic` 表示按声学判定。\n"
            f"- 其中 **{low} 条**属于勉强命中（`margin < 0.05`），建议试听后调整。\n"
            "- 分类规则在 `backend/scripts/audio_emotion.py` 的 `WEIGHTS`，改完重跑本脚本即可。\n"
        )

    print(f"\n{verb}完成 {done} 个文件 → {OUT_DIR}")
    print(f"  manifest.csv / folders.json / README.md 已写入")
    if not args.move:
        print(f"  原目录仍保留：{SRC_DIR}")


if __name__ == "__main__":
    main()
