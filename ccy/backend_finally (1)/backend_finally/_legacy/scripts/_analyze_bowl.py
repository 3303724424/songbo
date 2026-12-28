"""分析拍频分区素材：算镇静度与基频，供建库使用。

分段 → 档位映射（互补：拍频越慢越深）由建库脚本负责，这里只出原始指标。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))

import soundfile as sf

from audio_calmness import calmness_of
from audio_emotion import _features, _to_unit, load_window

SRC = Path(r"D:/大三项目组/颂钵/音频001_拍频分区")
OUT = _HERE / "_analyze_bowl.json"

rows = []
files = sorted(SRC.rglob("*.wav"))
print("files =", len(files), flush=True)

for n, path in enumerate(files, start=1):
    try:
        info = sf.info(str(path))
        x, sr = load_window(str(path))
        raw = _features(x, sr)
        unit = _to_unit(raw)
        rows.append(
            {
                "file": str(path.relative_to(SRC)).replace("\\", "/"),
                "band": path.parent.name,
                "name": path.stem,
                "duration": round(float(info.duration), 1),
                "calmness": round(calmness_of(unit), 4),
                "f0": round(raw["f0"], 1),
            }
        )
    except Exception as exc:  # noqa: BLE001
        print(f"FAIL {path.name}: {exc}", flush=True)
    if n % 25 == 0:
        print(f"  {n}/{len(files)}", flush=True)

OUT.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
print("done rows =", len(rows), "->", OUT)
