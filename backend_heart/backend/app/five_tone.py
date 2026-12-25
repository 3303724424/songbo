"""V3.1 questionnaire scoring and five-tone routing."""

from __future__ import annotations

from datetime import datetime

ELEMENTS = ("wood", "fire", "earth", "metal", "water")
TONE_TRACKS = {"wood": "02_jue", "fire": "05_zhi", "earth": "01_gong", "metal": "04_shang", "water": "03_yu"}
TONE_NAMES = {"02_jue": "角音《舒展》", "05_zhi": "徵音《和光》", "01_gong": "宫音《归心》", "04_shang": "商音《澄怀》", "03_yu": "羽音《静夜》"}


def _six_qi(month_day: str) -> tuple[str, str]:
    if "01-20" <= month_day <= "03-20": return "wood", "初之气·厥阴风木"
    if "03-21" <= month_day <= "05-20": return "fire", "二之气·少阴君火"
    if "05-21" <= month_day <= "07-22": return "fire", "三之气·少阳相火"
    if "07-23" <= month_day <= "09-22": return "earth", "四之气·太阴湿土"
    if "09-23" <= month_day <= "11-21": return "metal", "五之气·阳明燥金"
    return "water", "终之气·太阳寒水"


def score(answers: dict, at: datetime | None = None) -> dict:
    """Validate Q1-Q8 and return a reproducible, non-medical music match."""
    at = at or datetime.now().astimezone()
    scene = {"A": "explore", "B": "meditate", "C": "focus", "D": "relax", "E": "recharge", "F": "sleep"}
    energy = {"A": "excess", "B": "balanced", "C": "low"}
    timbre = {"A": "deep_low", "B": "bright_harm", "C": "nature_mix"}
    if any(not isinstance(answers.get(key), str) or answers[key] not in choices
           for key, choices in (("Q1", scene), ("Q7", energy), ("Q8", timbre))):
        raise ValueError("Q1、Q7、Q8 答案不完整")
    base = {}
    for index, element in enumerate(ELEMENTS, 2):
        choice = answers.get(f"Q{index}")
        if not isinstance(choice, str) or choice not in "ABCDE":
            raise ValueError(f"Q{index} 答案不完整")
        base[element] = float(ord(choice) - ord("A") + 1)
    qi_element, qi_name = _six_qi(at.strftime("%m-%d"))
    hour = at.hour
    time_element = "wood" if 5 <= hour < 9 else "fire" if 9 <= hour < 13 else "earth" if 13 <= hour < 17 else "metal" if 17 <= hour < 21 else "water"
    scores = {element: round(value + (0.8 if element == qi_element else 0) + (0.3 if element == time_element else 0), 1) for element, value in base.items()}
    highest = max(scores.values())
    tied = [element for element in ELEMENTS if scores[element] == highest]
    priorities = {"sleep": ("fire", "water"), "focus": ("earth", "metal")}.get(scene[answers["Q1"]], ())
    dominant = next((element for element in priorities if element in tied), tied[0])
    route = {
        "wood": {"balanced": "02_jue", "excess": "02_jue", "low": "03_yu"},
        "fire": {"balanced": "05_zhi", "excess": "03_yu", "low": "02_jue"},
        "earth": {"balanced": "01_gong", "excess": "02_jue", "low": "05_zhi"},
        "metal": {"balanced": "04_shang", "excess": "04_shang", "low": "01_gong"},
        "water": {"balanced": "03_yu", "excess": "01_gong", "low": "04_shang"},
    }
    track_id = route[dominant][energy[answers["Q7"]]]
    return {"schemaVersion": "3.1.0", "sceneTag": scene[answers["Q1"]], "energyState": energy[answers["Q7"]], "timbreTag": timbre[answers["Q8"]], "baseScores": base, "scores": scores, "dominantElement": dominant, "sixQi": qi_name, "sixQiElement": qi_element, "timeElement": time_element, "trackId": track_id, "trackTitle": TONE_NAMES[track_id], "scoredAt": at.isoformat()}
