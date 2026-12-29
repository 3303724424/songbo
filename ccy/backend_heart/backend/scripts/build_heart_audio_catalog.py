"""从 songbo-music-heart/manifest.csv 生成后端可播放的真实音频目录。"""

from __future__ import annotations

import csv
import json
import re
from collections import Counter
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
WORKSPACE_DIR = Path(__file__).resolve().parents[3]
AUDIO_ROOT = WORKSPACE_DIR / "songbo-music-heart"
MANIFEST = AUDIO_ROOT / "manifest.csv"
FOLDERS = AUDIO_ROOT / "folders.json"
RULES = BACKEND_DIR / "app" / "data" / "emotion_rules.json"
OUTPUT = BACKEND_DIR / "app" / "data" / "audio_catalog.json"

DEFAULT_CAUTION = "装心脏起搏器者、孕妇、对声音敏感者请勿使用"
STATE_VAD = {
    # high 目录用于心率过快：声音本身偏低唤醒、镇静。
    "high": (0.55, 0.20, 0.62),
    # down 目录用于心率过慢：声音本身偏明亮、温和唤醒。
    "down": (0.50, 0.58, 0.58),
}
STATE_ZH = {"high": "躁动调节", "down": "低缓调节"}
ID_PREFIX = {"high": "HR-HIGH", "down": "HR-DOWN"}


def _number(row: dict[str, str], key: str, default: float = 0.0) -> float:
    try:
        return float(row.get(key, "") or default)
    except ValueError:
        return default


def _safe_title(stem: str, item_id: str, forbidden: list[str]) -> tuple[str, str]:
    original = stem
    title = stem
    for word in forbidden:
        title = title.replace(word, "")
    title = re.sub(r"【\s*】|\[\s*\]|（\s*）|\(\s*\)", "", title)
    title = re.sub(r"\s+", " ", title).strip(" -_·，,")
    if not title or any(word in title for word in forbidden):
        title = f"颂钵音频 {item_id}"
    return title, original


def _timbre(f0_hz: float, centroid_hz: float) -> str:
    if f0_hz < 200 and centroid_hz < 400:
        return "低频厚实"
    if f0_hz >= 400 or centroid_hz >= 650:
        return "高频明亮"
    return "中频平稳"


def _vad(state: str, score: float, f0_hz: float, centroid_hz: float) -> list[float]:
    v, a, d = STATE_VAD[state]
    typical = max(0.0, min(1.0, score))
    brightness = max(0.0, min(1.0, (centroid_hz - 100.0) / 900.0))
    if state == "high":
        a -= 0.08 * typical
        d += 0.06 * typical
    else:
        a += 0.08 * typical + 0.04 * brightness
        v += 0.04 * brightness
    return [round(max(-1.0, min(1.0, v)), 3), round(max(0.0, min(1.0, a)), 3), round(max(-1.0, min(1.0, d)), 3)]


def main() -> None:
    folder_payload = json.loads(FOLDERS.read_text(encoding="utf-8"))
    folder_to_state = {
        folder: info["key"] for folder, info in folder_payload["folders"].items()
    }
    rules = json.loads(RULES.read_text(encoding="utf-8"))
    forbidden = list(rules.get("compliance", {}).get("forbiddenWords", []))

    with MANIFEST.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    rows.sort(key=lambda row: (folder_to_state[row["folder"]], -_number(row, "score"), row["file"]))

    counters: Counter[str] = Counter()
    items: list[dict] = []
    for row in rows:
        folder = row["folder"]
        state = folder_to_state[folder]
        path = AUDIO_ROOT / folder / row["file"]
        if not path.is_file():
            raise FileNotFoundError(f"清单登记的音频不存在：{path}")

        counters[state] += 1
        item_id = f"{ID_PREFIX[state]}-{counters[state]:03d}"
        score = _number(row, "score")
        margin = _number(row, "margin")
        f0_hz = _number(row, "f0_hz")
        centroid_hz = _number(row, "centroid_hz")
        title, original_title = _safe_title(path.stem, item_id, forbidden)
        items.append(
            {
                "id": item_id,
                "title": title,
                "originalTitle": original_title,
                "file": row["file"],
                "filename": row["file"],
                "folder": folder,
                "emotion": state,
                "emotionZh": STATE_ZH[state],
                "vadProfile": _vad(state, score, f0_hz, centroid_hz),
                "representativeness": round(max(0.0, min(1.0, score)), 4),
                "classificationScore": round(score, 4),
                "classificationMargin": round(margin, 4),
                "labelSource": row.get("source", ""),
                "durationSeconds": round(_number(row, "seconds"), 2),
                "baseFrequencyHz": round(f0_hz, 2),
                "spectralCentroidHz": round(centroid_hz, 2),
                "lowness": round(_number(row, "lowness"), 4),
                "timbreTag": _timbre(f0_hz, centroid_hz),
                "recommendedVolume": 0.30 if state == "high" else 0.36,
                "fadeInSeconds": 4.0 if state == "high" else 2.5,
                "fadeOutSeconds": 0.8,
                "caution": DEFAULT_CAUTION,
                "placeholder": False,
            }
        )

    catalog = {
        "catalogVersion": "heart-audio-catalog-1.0.0",
        "note": "由 songbo-music-heart/manifest.csv 生成；躁动使用 high，低缓使用 down。",
        "audioRoot": str(AUDIO_ROOT),
        "emotionVad": {key: list(value) for key, value in STATE_VAD.items()},
        "count": len(items),
        "distribution": dict(Counter(item["emotionZh"] for item in items)),
        "items": items,
    }
    OUTPUT.write_text(json.dumps(catalog, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"wrote {OUTPUT} with {len(items)} real audio files")


if __name__ == "__main__":
    main()
