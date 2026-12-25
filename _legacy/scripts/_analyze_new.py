"""统计「音频新」21 条素材的镇静度，先只看分布，不写目录。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))

import soundfile as sf

from audio_calmness import calmness_of
from audio_emotion import _features, _to_unit, load_window

SRC = Path(r"D:/大三项目组/颂钵/音频新/_extract")
OUT = _HERE / "_analyze_new.json"

rows = []
for path in sorted(SRC.rglob("*.mp3")):
    try:
        info = sf.info(str(path))
        x, sr = load_window(str(path))
        raw = _features(x, sr)
        unit = _to_unit(raw)
        calm = calmness_of(unit)
        rows.append(
            {
                "file": str(path.relative_to(SRC)).replace("\\", "/"),
                "name": path.stem,
                "duration": round(float(info.duration), 1),
                "calmness": round(calm, 3),
                "f0": round(raw["f0"], 1),
                "unit": {k: round(v, 3) for k, v in unit.items()},
            }
        )
        print(f"{calm:.3f}  {info.duration/60:6.1f}min  {path.stem}")
    except Exception as exc:  # noqa: BLE001
        print(f"FAIL  {path.name}: {exc}")

calms = sorted(r["calmness"] for r in rows)
print("\ncount =", len(rows))
if calms:
    print("min/median/max =", calms[0], calms[len(calms) // 2], calms[-1])
    for cut in (0.42, 0.54, 0.66):
        print(f"  <= {cut}: {sum(1 for c in calms if c <= cut)}")

OUT.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
print("saved", OUT)
