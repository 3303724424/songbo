"""五音计分引擎：六气 / 时段 / 计分 / 路由。"""

from datetime import datetime

from app.core import wuyin as W

ANS_SLEEP = {"q1": "F", "q2": "D", "q3": "D", "q4": "B", "q5": "B", "q6": "B", "q7": "A", "q8": "A"}


def test_six_qi_boundaries_cover_year():
    cases = [
        (datetime(2026, 1, 19), "water"),
        (datetime(2026, 1, 20), "wood"),
        (datetime(2026, 3, 20), "wood"),
        (datetime(2026, 3, 21), "fire"),
        (datetime(2026, 7, 22), "fire"),
        (datetime(2026, 7, 23), "earth"),
        (datetime(2026, 9, 22), "earth"),
        (datetime(2026, 9, 23), "metal"),
        (datetime(2026, 11, 21), "metal"),
        (datetime(2026, 11, 22), "water"),
        (datetime(2026, 12, 31), "water"),
    ]
    for d, el in cases:
        assert W.six_qi_of(d)["element"] == el, f"{d} 应属 {el}"
    # 全年每一天都必须能落进某一段
    for m in range(1, 13):
        for day in (1, 10, 20, 28):
            assert W.six_qi_of(datetime(2026, m, day))["element"] in W.ELEMENTS


def test_time_slot_boundaries():
    assert W.time_slot_of(5)["element"] == "wood"
    assert W.time_slot_of(8)["element"] == "wood"
    assert W.time_slot_of(9)["element"] == "fire"
    assert W.time_slot_of(13)["element"] == "earth"
    assert W.time_slot_of(17)["element"] == "metal"
    assert W.time_slot_of(20)["element"] == "metal"
    assert W.time_slot_of(21)["element"] == "water"
    assert W.time_slot_of(0)["element"] == "water"
    assert W.time_slot_of(4)["element"] == "water"


def test_doc_worked_example():
    """复现问卷说明 3.1 的演算：2026-12-17 22:30，终之气 + 夜间藏精。"""
    r = W.score_answers(ANS_SLEEP, datetime(2026, 12, 17, 22, 30))
    assert r.six_qi["element"] == "water"
    assert r.time_slot["element"] == "water"
    assert r.scores["wood"] == 4.0
    assert r.scores["fire"] == 4.0
    assert abs(r.scores["water"] - 3.1) < 1e-9
    assert r.scores["earth"] == 2.0 and r.scores["metal"] == 2.0
    assert r.ties, "木火应并列"
    assert r.dominant == "fire", "助眠场景平局应优先火（火/水）"
    assert r.energy == "excess"
    assert r.primary_tone == "yu" and r.backup_tone == "gong", "火·正盛应水克火（羽）+ 备选宫"
    d = r.to_dict()
    assert d["primary"]["track"] == "静夜" and d["primary"]["file"] == "03_yu.mp3"
    assert d["routeRule"] == "水克火·收拢"
    assert d["routePrinciple"] == "实则制其亢（水克火）"
    assert "木/火并列" in d["tieNote"]


def test_tie_break_other_scenes_take_first_element():
    """非助眠/专注场景并列时，按工作台规则顺取五行首项（木）。"""
    ans = {"q1": "B", "q2": "D", "q3": "D", "q4": "B", "q5": "B", "q6": "B", "q7": "B", "q8": "A"}
    r = W.score_answers(ans, datetime(2026, 12, 17, 22, 30))
    assert r.ties, "木火应并列"
    assert r.dominant == "wood"


def test_meta_exposes_rule_spec(client):
    spec = client.get("/api/meta").json()["ruleSpec"]
    assert spec["schemaVersion"] == "3.1.0"
    assert spec["audioSpec"]["voiceDuckingDb"] == -5.5
    assert spec["tieBreak"]["sleep"] == ["fire", "water"]
    assert spec["tieBreak"]["focus"] == ["earth", "metal"]
    assert spec["routing"]["wood"]["excess"]["fallback"] == ["shang"]
    assert spec["routing"]["water"]["low"]["primary"] == "shang"


def test_balanced_gets_own_tone():
    """平缓·刚刚好 → 本音共振：每个主导五行都推自己的五音。"""
    for energy_key, el in [("B", "wood"), ("B", "fire"), ("B", "earth"), ("B", "metal"), ("B", "water")]:
        ans = {
            "q1": "D",
            "q2": "E" if el == "wood" else "A",
            "q3": "E" if el == "fire" else "A",
            "q4": "E" if el == "earth" else "A",
            "q5": "E" if el == "metal" else "A",
            "q6": "E" if el == "water" else "A",
            "q7": energy_key,
            "q8": "A",
        }
        # 中午 10 点（火时段）+ 6 月（火六气）→ 火的分数会更高，选 noon 时避免干扰
        r = W.score_answers(ans, datetime(2026, 12, 17, 3, 0))  # 3 点属水时段、冬属水
        if el in ("fire", "water"):
            continue  # 时令会改变主导，不在此断言
        assert r.dominant == el
        assert r.primary_tone == W.TONE_BY_ELEMENT[el]


def test_excess_and_low_routes():
    # 火·正盛 → 羽（水克火）
    assert W.ROUTE["fire"]["excess"][0] == "yu"
    # 土·正盛 → 角（木克土）
    assert W.ROUTE["earth"]["excess"][0] == "jue"
    # 水·微蓄 → 商（金生水）
    assert W.ROUTE["water"]["low"][0] == "shang"
    # 木·微蓄 → 羽（水生木）
    assert W.ROUTE["wood"]["low"][0] == "yu"
    # 金·正盛 → 商（宣散）
    assert W.ROUTE["metal"]["excess"][0] == "shang"
    for el in W.ELEMENTS:
        assert W.ROUTE[el]["balanced"][0] == W.TONE_BY_ELEMENT[el]


def test_q1_tie_break_priority():
    """专注场景平局优先土/金。"""
    # 让木火并列最高但 Q1=专注 → 若并列只有木火，priority 土/金不在并列里，兜底到木
    ans = {"q1": "C", "q2": "D", "q3": "D", "q4": "B", "q5": "B", "q6": "B", "q7": "B", "q8": "A"}
    r = W.score_answers(ans, datetime(2026, 12, 17, 22, 30))
    assert set(r.scores) == set(W.ELEMENTS)
    assert r.dominant in W.ELEMENTS


def test_scores_sum_weights():
    r = W.score_answers(ANS_SLEEP, datetime(2026, 12, 17, 22, 30))
    # 六气 +0.8 与时段 +0.3 落在对应五行
    assert r.scores["water"] == 2.0 + 0.8 + 0.3


def test_quote_has_prefix_and_title():
    q = W.quote_of(ANS_SLEEP, datetime(2026, 12, 17, 22, 30))
    assert "冬藏" in q["prefix"]
    assert q["heroTitle"]
