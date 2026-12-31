"""Draw a bounded A4 trend card and derive its copy from the same measurements."""
from dataclasses import dataclass

import pymupdf as fitz

BACKGROUND = (250 / 255, 248 / 255, 244 / 255)
GRID = (222 / 255, 216 / 255, 206 / 255)
MUTED = (100 / 255, 116 / 255, 139 / 255)
WARM = (0.85, 0.60, 0.31)


@dataclass(frozen=True)
class Trend:
    label: str
    heading: str
    detail: str
    points: list[tuple[float, float]]
    limits: tuple[float, float]


def describe_trend(heart, tension, simulated: bool) -> Trend:
    if len(tension) >= 2:
        points, label, unit, precision, limits = tension, "紧绷程度", "分", 1, (0, 10)
        footnote = "模拟数据，仅供演示。" if simulated else "算法估计，仅供体验参考。"
    elif len(heart) >= 2:
        points, label, unit, precision = heart, "心率", "次/分", 0
        lower, upper = min(v for _, v in points), max(v for _, v in points)
        margin = max(2, (upper - lower) * .12)
        limits = lower - margin, upper + margin
        footnote = ("模拟数据，暂无紧绷曲线。" if simulated else "暂无有效紧绷曲线。")
    else:
        return Trend("", "◆ 本次体验趋势", "暂无有效紧绷曲线。\n采集到有效序列后可查看趋势。", [], (0, 1))
    scale_label = "0–10" if label == "紧绷程度" else unit
    start, end = (round(row[1], precision) for row in (points[0], points[-1]))
    difference = round(end - start, precision)
    if difference:
        direction = "上升" if difference > 0 else "下降"
        headline = f"◆ {label}较首次{direction} {abs(difference):.{precision}f} {unit}"
    else:
        headline = f"◆ {label}起止持平"
    detail = (f"首次 {start:.{precision}f}，末次 {end:.{precision}f} {unit}。\n"
              f"共 {len(points)} 个有效记录点。\n{footnote}")
    return Trend(f"{label}趋势（{scale_label}）", headline, detail, points, limits)


def representative_points(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Keep endpoints; summarize up to four interior time windows by their averages."""
    if len(points) <= 6:
        return points
    first, last = points[0], points[-1]
    windows = [[] for _ in range(4)]
    span = last[0] - first[0]
    for time, value in points[1:-1]:
        index = min(3, int(4 * (time - first[0]) / span))
        windows[index].append((time, value))
    return [
        first,
        *((sum(p[0] for p in window) / len(window), sum(p[1] for p in window) / len(window))
          for window in windows if window),
        last,
    ]


def _blend(a, b, portion):
    return tuple(x + (y - x) * portion for x, y in zip(a, b))


def _elapsed(value):
    seconds = round(value)
    return f"{seconds // 60}:{seconds % 60:02}"


def trend_png(trend: Trend, width: float, height: float, ink) -> bytes:
    """Render the template's dashed grid, gradient area and marked smooth curve."""
    with fitz.open() as doc:
        page = doc.new_page(width=width, height=height)
        page.draw_rect(page.rect, color=None, fill=BACKGROUND)
        if not trend.points:
            return page.get_pixmap(matrix=fitz.Matrix(3, 3)).tobytes("png")
        left, right, top, bottom = 10, width - 12, 4, height - 12
        for y in (top, (top + bottom) / 2, bottom):
            page.draw_line((left, y), (right, y), color=GRID, width=.55, dashes="[2 2] 0")
        first, last = trend.points[0][0], trend.points[-1][0]
        span = last - first
        low, high = trend.limits
        vertices = [
            (left + (time - first) / span * (right - left),
             bottom - 2 - (value - low) / (high - low) * (bottom - top - 4))
            for time, value in representative_points(trend.points)
        ]
        # The easing curve stays between neighbouring values, including at sharp transitions.
        curve = [vertices[0]]
        for (x0, y0), (x1, y1) in zip(vertices, vertices[1:]):
            for step in range(1, 13):
                t = step / 12
                curve.append((x0 + t * (x1 - x0), y0 + t * t * (3 - 2 * t) * (y1 - y0)))
        for level in range(12):
            upper, lower = level / 12, (level + 1) / 12
            area = [(x, bottom + (y - bottom) * upper) for x, y in curve]
            area.extend((x, bottom + (y - bottom) * lower) for x, y in reversed(curve))
            page.draw_polyline(area, color=None, fill=_blend(BACKGROUND, ink, .02 + .18 * upper),
                               closePath=True)
        for a, b in zip(curve, curve[1:]):
            colour = _blend(WARM, ink, (b[0] - left) / (right - left))
            page.draw_line(a, b, color=colour, width=1.35, lineCap=1)
        for x, y in vertices:
            colour = _blend(WARM, ink, (x - left) / (right - left))
            page.draw_circle((x, y), 2.1, color=colour, fill=BACKGROUND, width=1.2)
        for i in range(6):
            frac = i / 5
            # Session clocks use seconds. Some historical imports store epoch milliseconds.
            seconds = span / (1000 if first > 1e11 else 1)
            text = _elapsed(seconds * frac)
            text_width = fitz.get_text_length(text, fontname="helv", fontsize=6.3)
            x = left + frac * (right - left) - text_width / 2
            page.insert_text((max(1, min(width - text_width - 1, x)), height - 2.3), text,
                             fontsize=6.3, color=MUTED)
        return page.get_pixmap(matrix=fitz.Matrix(3, 3)).tobytes("png")
