"""Word report positions in A4 points, measured from the five original PDFs."""
from dataclasses import dataclass
from pathlib import Path

import pymupdf as fitz

TEMPLATES = Path(__file__).parent / "data" / "report_templates"
A4 = (595, 842)
THEMES = {
    "02_jue": ("01", "2A9D8F", "19796E", "角音《舒展》"),
    "05_zhi": ("02", "E76F51", "AD5038", "徵音《和光》"),
    "01_gong": ("03", "D9922B", "8F621E", "宫音《归心》"),
    "04_shang": ("04", "4C8BF5", "2F5FAF", "商音《澄怀》"),
    "03_yu": ("05", "7C5CE6", "6245AB", "羽音《静夜》"),
}
# Each label uses the actual colour capsule bounds of this edition.
LABELS = {
    "01": (93.75, 106.5, (165.75, 276), (280.5, 348.75), (353.25, 392.25)),
    "02": (99, 111.75, (165.75, 276), (280.5, 348.75), (353.25, 392.25)),
    "03": (99, 112.5, (165.75, 297), (301.5, 370.5), (375, 414)),
    "04": (99, 112.5, (165.75, 290.25), (294.75, 363), (367.5, 406.5)),
    "05": (99, 111.75, (165.75, 290.25), (294.75, 363), (367.5, 406.5)),
}
ELEMENTS = ("wood", "fire", "earth", "metal", "water")
ELEMENT_NAMES = ("木", "火", "土", "金", "水")
METRIC_FILLS = ("FDF3F4", "F0F9F8", "F6F4FE")
METRIC_BORDERS = ("F6CDD1", "C2E4E0", "DAD1F9")
METRIC_INSET = 7.5
# The card row spans the same 511.5 pt as in the reference artwork.
METRIC_CARDS = tuple((left, 220.5, left + 166.5, 295.5) for left in (42, 214.5, 387))
METRIC_BARS = tuple((left + METRIC_INSET, 264.75, right - METRIC_INSET, 268.5)
                    for left, _, right, _ in METRIC_CARDS)
CHARTS = {"heart_meter": METRIC_BARS[0], "trend": (57, 321, 377, 372), "radar": (59, 437, 202, 560)}
METER_TRACK = "DED8D4"
METER_ACCENT = "E04F5F"
HEART_BPM_RANGE = (25, 240)


def _rgb(hexcode: str) -> tuple:
    return tuple(int(hexcode[i:i + 2], 16) / 255 for i in (0, 2, 4))


def meter_track(page: fitz.Page, rect, colour: str = METER_TRACK) -> None:
    page.draw_rect(fitz.Rect(rect), color=None, fill=_rgb(colour), radius=.5)


@dataclass(frozen=True)
class Field:
    rect: tuple[float, float, float, float]
    size: float
    colour: str = "273241"
    align: str = "left"
    lines: int = 1


def fields(track: str) -> dict[str, Field]:
    edition, _, theme, _ = THEMES[track]
    labels_top, labels_bottom, *pill_x = LABELS[edition]
    result = {
        "name": Field((368, 29, 458, 43), 7),
        "date": Field((462, 29, 560, 43), 7),
        "duration": Field((368, 43, 458, 58), 7),
        "id": Field((462, 43, 560, 58), 7),
        "score_label": Field((42, 98, 145, 114), 8, "64748B"),
        "score": Field((42, 115, 147, 140), 17, theme),
        "score_note": Field((42, 142, 149, 158), 7, "64748B"),
        "match": Field((165, 114, 470, 132), 11),
        "summary": Field((165, 134, 474, 163), 8, "64748B", lines=2),
        "sound_badge": Field((488, 152, 552, 168), 7, theme, "center"),
        "section_vitals": Field((49, 198, 404, 218), 10),
        "source": Field((417, 198, 552, 215), 7, "64748B", "right"),
        "trend_chart_label": Field((64, 305, 375, 320), 7.5, "64748B"),
        "heart_empty": Field((90, 326, 367, 348), 8, "64748B", "center"),
        "trend_label": Field((390, 312, 546, 328), 9, theme),
        "trend": Field((390, 331, 546, 369), 8, lines=3),
        "section_profile": Field((49, 407, 400, 423), 10),
        "profile_note": Field((403, 407, 550, 423), 7, "64748B", "right"),
        "dominant_label": Field((214, 445, 314, 459), 7, "64748B"),
        "dominant": Field((214, 459, 314, 474), 8),
        "energy_label": Field((331, 445, 431, 459), 7, "64748B"),
        "energy": Field((331, 459, 431, 474), 8),
        "season_label": Field((448, 445, 550, 459), 7, "64748B"),
        "season": Field((448, 459, 550, 474), 8),
        "reason_label": Field((214, 484, 545, 499), 9, theme),
        "reason": Field((214, 500, 545, 536), 8, lines=3),
        "section_tone": Field((49, 592, 263, 609), 10),
        "tone": Field((78, 615, 225, 631), 9, theme),
        "played": Field((78, 631, 223, 651), 7, lines=2),
        "sound_element": Field((47, 659, 108, 686), 7, align="center", lines=2),
        "sound_energy": Field((122, 659, 184, 686), 7, align="center", lines=2),
        "sound_next": Field((197, 659, 260, 686), 7, align="center", lines=2),
        "background": Field((47, 696, 258, 721), 7, lines=2),
        "section_tips": Field((299, 592, 550, 609), 10),
        "tip_1": Field((325, 617, 544, 643), 7.5, lines=2),
        "tip_2": Field((325, 655, 544, 683), 7.5, lines=2),
        "tip_3": Field((325, 701, 544, 725), 7.5, lines=2),
        "closing_label": Field((79, 753, 483, 766), 7.5, theme),
        "closing": Field((79, 767, 487, 784), 8.5),
        "closing_feedback": Field((491, 752, 550, 786), 7, theme, "right", 2),
    }
    for key, (x0, x1), colour in zip(("goal", "six_qi", "period"), pill_x, (theme, "2F5FAF", "6245AB")):
        result[key] = Field((x0, labels_top, x1, labels_bottom), 7, colour, "center")
    for index, (left, _, right, _) in enumerate(METRIC_CARDS, 1):
        text_left, text_right = left + 40, right - METRIC_INSET
        result[f"metric_{index}_label"] = Field((text_left, 221, text_right, 237), 7)
        result[f"metric_{index}"] = Field((text_left, 237, text_right, 255), 9, theme)
        result[f"metric_{index}_note"] = Field((left + METRIC_INSET, 270, text_right, 293),
                                               7, "64748B", lines=2)
    return result


def _draw_metric_cards(page: fitz.Page, edition: str) -> None:
    """Reuse the heart, breath and feedback icons from the reference PDF."""
    icon_top = 226.5 if edition in ("02", "05") else 227.25
    icons = [
        page.get_pixmap(matrix=fitz.Matrix(4, 4), clip=fitz.Rect(x, icon_top, x + 27, icon_top + 27))
        for x in (49.5, 178.5, 438)
    ]
    # Cover the original four cards, including their sample data and vector strokes.
    page.draw_rect(fitz.Rect(41, 219, 554.5, 296.5), color=None, fill=(1, 1, 1))
    for rect, fill, border, icon, bar in zip(METRIC_CARDS, METRIC_FILLS, METRIC_BORDERS, icons, METRIC_BARS):
        card = fitz.Rect(rect)
        page.draw_rect(card, color=_rgb(border), fill=_rgb(fill), width=.75, radius=.1)
        x, y = card.x0 + METRIC_INSET, card.y0 + 6.75
        page.insert_image(fitz.Rect(x, y, x + 27, y + 27), pixmap=icon)
        meter_track(page, bar)


def background_png(track: str) -> bytes:
    """Retain the original frames, illustrations and footer, clearing sample data."""
    edition = THEMES[track][0]
    path = next(TEMPLATES.glob(edition + "_*.pdf"))
    with fitz.open(path) as doc:
        page = doc[0]
        for block in page.get_text("dict")["blocks"]:
            for line in block.get("lines", ()):
                for span in line["spans"]:
                    r = fitz.Rect(span["bbox"])
                    if (r.y1 < 63 and r.x0 < 300) or r.y0 >= 795:
                        continue
                    # The one-character mark inside the illustrated bowl is fixed artwork.
                    if 509 <= r.x0 <= 541 and 120 <= r.y0 <= 143 and len(span["text"].strip()) == 1:
                        continue
                    page.add_redact_annot(r + (-.35, -.35, .35, .35), fill=None, cross_out=False)
        page.apply_redactions(images=0, graphics=0, text=0)
        _draw_metric_cards(page, edition)
        # Clear the example curves and radar polygons without touching their frames.
        for rect, colour in [
            ((55, 305, 378, 373), "FAF8F4"),
            ((54, 427, 203, 562), "FFFFFF"),
        ]:
            page.draw_rect(fitz.Rect(rect), color=None, fill=_rgb(colour))
        # Some source glyphs (including quotation marks) are drawn as paths.
        # Sample the inner card's original fill before clearing those regions.
        for rect, sample in [
            ((214, 485, 545, 539), (543, 496)),
            ((325, 616, 544, 641), (541, 619)),
            ((325, 653, 544, 684), (541, 675)),
            ((325, 699, 544, 723), (541, 719)),
        ]:
            x, y = sample
            pix = page.get_pixmap(clip=fitz.Rect(x, y, x + 1, y + 1), alpha=False)
            page.draw_rect(fitz.Rect(rect), color=None, fill=tuple(c / 255 for c in pix.pixel(0, 0)))
        return page.get_pixmap(matrix=fitz.Matrix(2.5, 2.5), alpha=False).tobytes("png")
