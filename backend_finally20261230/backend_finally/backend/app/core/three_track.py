"""Lookup of the supplied three-track combination table."""
import json
from functools import lru_cache
from pathlib import Path

MATRIX = Path(__file__).resolve().parents[2] / "data" / "three_track_matrix.jsonl"
ELEMENT = {"wood":"木", "fire":"火", "earth":"土", "metal":"金", "water":"水"}
TONE = {"jue":"角", "zhi":"徵", "gong":"宫", "shang":"商", "yu":"羽"}
SCENE = {"explore":"探索", "meditate":"静心", "focus":"专注", "relax":"放松", "recharge":"恢复", "sleep":"助眠"}
TIMBRE = {"deep_low":"低沉浑厚", "bright_harm":"清亮泛音", "nature_mix":"自然融合"}
STATE = {"A":"偏亢", "B":"平衡", "C":"偏低"}


@lru_cache(maxsize=1)
def matrix():
    rows = [json.loads(line) for line in MATRIX.read_text(encoding="ascii").splitlines() if line.strip()]
    result = {}
    for r in rows:
        key = tuple(r[1:6])
        if key in result:
            raise ValueError(f"重复三轨组合 {key}")
        result[key] = dict(zip(("id","element","tone","state","scene","timbre","A","B","B_alt","C","opening","closing","closingRule","assetId","legacyId","matchLevel","bGainDb","bAltGainDb","tailGuard"), r))
    return result


def lookup(element, tone, state, scene, timbre):
    key = (ELEMENT.get(element), TONE.get(tone), STATE.get(state), SCENE.get(scene), TIMBRE.get(timbre))
    row = matrix().get(key)
    if row is None:
        return None
    return dict(row)


def closing_for(row, scene, hour, wake=False):
    """Return ending asset and whether closing narration is enabled."""
    if scene == "sleep":
        return "E02", False
    if row["opening"] == "G01" and wake and 5 <= hour < 17:
        return "E01", True
    return row["closing"], row["closing"] != "E02"
