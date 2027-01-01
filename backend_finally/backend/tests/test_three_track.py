from app.core.three_track import matrix, lookup, closing_for


def test_matrix_integrity():
    rows = matrix()
    assert len(rows) == 270
    assert len({r["id"] for r in rows.values()}) == 270


def test_r001():
    row = lookup("wood", "jue", "B", "explore", "deep_low")
    assert (row["id"], row["A"], row["B"], row["B_alt"], row["C"]) == (
        "R001", "jue-deep", "bamboo", "stream", "G01_voice_dry")
    assert closing_for(row, "sleep", 9, True) == ("E02", False)
    assert closing_for(row, "explore", 9, True) == ("E01", True)
    assert closing_for(row, "explore", 21, True) == ("E02", False)


def test_missing_combination_is_explicit():
    assert lookup("wood", "gong", "B", "explore", "deep_low") is None
