"""按「镇静深度」重建音频库（D0 最轻 → D3 最深），并归档到四个文件夹。

不重跑音频特征：audio_emotion_map.json 里已经存了逐条 unit（归一化后的声学特征），
直接读出来算镇静度即可，223 条不到一秒。

镇静度公式（五项都指向"听感上更容易安静下来"）：

    0.28 × lowness  低频占比（钵体越大越沉）
  + 0.26 × tail     余韵（长鸣比短促更催眠）
  + 0.20 × dark     暗度（高频少，不刺激）
  + 0.14 × soft     起振柔和（不是"哐"一声）
  + 0.12 × still    无脉动（没有节律性拍打）

四档切点用**绝对阈值** 0.42 / 0.54 / 0.66（= 均值 0.537 ± 0.7σ），
不用等分位：等分位会把本来就偏深沉的素材强行切成均等四份，
等于谎称"素材天然均衡"。实测按绝对阈值切是 61 / 49 / 44 / 69，
最深的档最多——这才是颂钵素材的真实样貌。
"""

from __future__ import annotations

import csv
import json
import os
import shutil
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import soundfile as sf

from build_audio_library import DEFAULT_CAUTION, load_forbidden, safe_title

BACKEND = _HERE.parent
MAP_JSON = BACKEND / "app" / "data" / "audio_emotion_map.json"
SRC_DIR = Path(r"D:/大三项目组/颂钵/颂钵音频001")
OUT_DIR = Path(r"D:/大三项目组/颂钵/颂钵音频_分类_v3")
CATALOG_OUT = BACKEND / "app" / "data" / "audio_catalog.json"

WEIGHTS: dict[str, float] = {
    "lowness": 0.28,
    "tail": 0.26,
    "dark": 0.20,
    "soft_attack": 0.14,
    "still": 0.12,
}

# 四档：编号越小越"轻"，镇静深度越大编号越大
CUTS: tuple[float, float, float] = (0.42, 0.54, 0.66)
LEVELS: tuple[tuple[int, str, str], ...] = (
    (0, "最轻", "D0_最轻"),
    (1, "较轻", "D1_较轻"),
    (2, "较深", "D2_较深"),
    (3, "最深", "D3_最深"),
)


def calmness_of(unit: dict[str, float]) -> float:
    return round(sum(w * unit[k] for k, w in WEIGHTS.items()), 4)


def level_of(value: float) -> int:
    if value < CUTS[0]:
        return 0
    if value < CUTS[1]:
        return 1
    if value < CUTS[2]:
        return 2
    return 3


def timbre_of(f0: float) -> str:
    if f0 < 200:
        return "低频长音"
    if f0 < 500:
        return "中频稳定"
    return "高频清亮"


def main() -> None:
    payload = json.load(open(MAP_JSON, encoding="utf-8"))
    items = payload["items"]
    print(f"读到 {len(items)} 条已提取特征的音频")

    rows: list[dict] = []
    for item in items:
        unit = item.get("unit") or {}
        if not unit:
            print(f"  [跳过] {item['file']}：缺少声学特征")
            continue
        value = calmness_of(unit)
        rows.append(
            {
                "file": item["file"],
                "calmness": value,
                "level": level_of(value),
                "seconds": item.get("seconds", 0.0),
                "f0": float(item.get("raw", {}).get("f0", 0.0)),
            }
        )

    dist: dict[int, int] = {}
    for r in rows:
        dist[r["level"]] = dist.get(r["level"], 0) + 1
    print("\n=== 四档分布（绝对阈值 0.42 / 0.54 / 0.66）===")
    for lv, zh, folder in LEVELS:
        lo = 0.0 if lv == 0 else CUTS[lv - 1]
        hi = CUTS[lv] if lv < 3 else 1.0
        print(f"  D{lv} {zh}  [{lo:.2f}, {hi:.2f})  {dist.get(lv, 0):3d} 条")

    # ---------------------------------------------------------------- 归档 ----
    os.makedirs(OUT_DIR, exist_ok=True)
    done = 0
    for lv, zh, folder in LEVELS:
        target = OUT_DIR / folder
        os.makedirs(target, exist_ok=True)
        subset = [r for r in rows if r["level"] == lv]
        for r in subset:
            src, dst = SRC_DIR / r["file"], target / r["file"]
            if not src.exists():
                print(f"  [缺失] {r['file']}")
                continue
            if dst.exists():
                continue
            shutil.copy2(src, dst)
            done += 1
        print(f"  复制 D{lv} {zh}: {len(subset)} 条 → {folder}")
    print(f"  本次复制 {done} 个文件")

    # ---------------------------------------------------------------- 清单 ----
    forbidden = load_forbidden()
    counters: dict[int, int] = {}
    catalog_items: list[dict] = []
    rows.sort(key=lambda r: (r["level"], -r["calmness"], r["file"]))
    for r in rows:
        lv = r["level"]
        counters[lv] = counters.get(lv, 0) + 1
        item_id = f"D{lv}-{counters[lv]:03d}"
        stem = os.path.splitext(r["file"])[0]
        title, _ = safe_title(stem, item_id, LEVELS[lv][1], forbidden)
        folder = LEVELS[lv][2]
        try:
            duration = round(float(sf.info(str(OUT_DIR / folder / r["file"])).duration), 2)
        except Exception:
            duration = 0.0
        catalog_items.append(
            {
                "id": item_id,
                "title": title,
                "originalTitle": stem,
                "file": r["file"],
                "folder": folder,
                "level": lv,
                "levelZh": LEVELS[lv][1],
                # 镇静度：0 最不镇静、1 最镇静。推荐时按"离目标档位中心多近"排序
                "calmness": r["calmness"],
                "durationSeconds": duration,
                "baseFrequencyHz": round(r["f0"], 1),
                "timbreTag": timbre_of(r["f0"]),
                "recommendedVolume": 0.40,
                "fadeInSeconds": 4.0 if lv >= 2 else 3.0,
                "fadeOutSeconds": 0.8,
                "caution": DEFAULT_CAUTION,
                "placeholder": False,
            }
        )

    catalog = {
        "catalogVersion": "catalog-3.0.0",
        "note": (
            "按镇静深度分四档（D0 最轻 → D3 最深），用于「放松程度 → 干预强度」互补匹配。"
            "由 scripts/rebuild_for_relaxation.py 生成，不要手改。"
        ),
        "audioRoot": str(OUT_DIR).replace("\\", "/"),
        "calmnessNote": (
            "calmness = 0.28·lowness + 0.26·tail + 0.20·dark "
            "+ 0.14·soft_attack + 0.12·still，取值 0..1"
        ),
        "cuts": list(CUTS),
        "levels": {
            str(lv): {"zh": zh, "folder": folder}
            for lv, zh, folder in LEVELS
        },
        "count": len(catalog_items),
        "distribution": {LEVELS[k][1]: v for k, v in sorted(dist.items())},
        "items": catalog_items,
    }
    with open(CATALOG_OUT, "w", encoding="utf-8") as fh:
        json.dump(catalog, fh, ensure_ascii=False, indent=1)
    print(f"\n已写入 {CATALOG_OUT}")

    # manifest：人工复核用
    manifest = OUT_DIR / "manifest.csv"
    with open(manifest, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["folder", "file", "level", "level_zh", "calmness", "seconds"])
        for r in rows:
            w.writerow(
                [
                    LEVELS[r["level"]][2],
                    r["file"],
                    r["level"],
                    LEVELS[r["level"]][1],
                    r["calmness"],
                    r["seconds"],
                ]
            )
    print(f"已写入 {manifest}")


if __name__ == "__main__":
    main()
