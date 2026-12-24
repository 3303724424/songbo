"""按「镇静度」给 223 条颂钵音频分级（C0 最轻 → C3 最深）。

为什么新做一套，而不是沿用上一版的六类情绪：
新需求只判放松程度，不再判情绪，音频侧也就该按「能让人多放松」排序，
而不是按「听起来像什么情绪」。六类情绪里「悲伤」和「愤怒」在声学上
都是低频厚重，沿用会自相矛盾。

镇静度的五个分量，都指向"听感上更容易让人安静下来"：
  lowness       低频能量占比（钵体越大越沉）
  tail          余韵长度（长鸣比短促更催眠）
  dark          暗度（高频少，不刺激）
  soft_attack   起振柔和（不是"哐"一声）
  still         无脉动（没有节律性拍打）

先只打印分布，不写文件——四档切点要按实际分布定，不能拍脑袋。
"""

from __future__ import annotations

import os
import statistics as st
import sys
from pathlib import Path

# 脚本在 scripts/ 下运行时，同级模块不在搜索路径里，显式补上
_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from audio_emotion import ROOT, _features, _to_unit, load_window

WEIGHTS: dict[str, float] = {
    "lowness": 0.28,
    "tail": 0.26,
    "dark": 0.20,
    "soft_attack": 0.14,
    "still": 0.12,
}


def calmness_of(unit: dict[str, float]) -> float:
    return sum(w * unit[k] for k, w in WEIGHTS.items())


def main() -> None:
    files = sorted(
        os.path.join(ROOT, f) for f in os.listdir(ROOT) if f.lower().endswith((".mp3", ".wav"))
    )
    rows: list[tuple[str, float]] = []
    for path in files:
        name = os.path.basename(path)
        try:
            x, sr = load_window(path)
            unit = _to_unit(_features(x, sr))
            rows.append((name, calmness_of(unit)))
        except Exception as exc:
            print(f"[跳过] {name}: {type(exc).__name__}")

    values = sorted(v for _, v in rows)
    n = len(values)
    print(f"共 {n} 条")
    print()
    print("=== 镇静度分布 ===")
    for p in (0, 5, 10, 25, 50, 75, 90, 95, 100):
        idx = min(n - 1, int(n * p / 100))
        print(f"  P{p:>3d}  {values[idx]:.3f}")
    print(f"  均值 {st.mean(values):.3f}  标准差 {st.pstdev(values):.3f}")

    print()
    print("=== 直方图（步长 0.05）===")
    lo, hi = values[0], values[-1]
    step = 0.05
    edges: list[tuple[float, float]] = []
    cur = (lo // step) * step
    while cur < hi + step:
        edges.append((cur, cur + step))
        cur = round(cur + step, 4)
    for a, b in edges:
        cnt = sum(1 for v in values if a <= v < b)
        if cnt:
            bar = "█" * min(60, cnt)
            print(f"  {a:5.2f}–{b:5.2f}  {cnt:3d} {bar}")

    print()
    print("=== 候选切点（等分位 vs 均值±标准差）===")
    q = [values[int(n * p / 100)] for p in (25, 50, 75)]
    print(f"  四分位切点: {q[0]:.3f} / {q[1]:.3f} / {q[2]:.3f}")
    m, s = st.mean(values), st.pstdev(values)
    print(f"  均值±0.7σ: {m - 0.7 * s:.3f} / {m:.3f} / {m + 0.7 * s:.3f}")

    for label, cuts in (
        ("等分位", q),
        ("均值±0.7σ", [round(m - 0.7 * s, 3), round(m, 3), round(m + 0.7 * s, 3)]),
    ):
        print()
        print(f"--- 按「{label}」切四档 ---")
        counts = [0, 0, 0, 0]
        for v in values:
            k = 0 if v < cuts[0] else 1 if v < cuts[1] else 2 if v < cuts[2] else 3
            counts[k] += 1
        names = ("C0 最轻", "C1 较轻", "C2 较深", "C3 最深")
        for name, cnt in zip(names, counts):
            print(f"  {name}: {cnt}")

    print()
    print("=== 最镇静 5 条 / 最不镇静 5 条（人工试听核对）===")
    rows.sort(key=lambda r: r[1])
    for name, v in rows[:5]:
        print(f"  轻 {v:.3f}  {name[:44]}")
    for name, v in rows[-5:]:
        print(f"  深 {v:.3f}  {name[:44]}")


if __name__ == "__main__":
    main()
