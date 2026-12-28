"""从六情分类结果构建正式音频库（替换原 4 个占位音频）。

输入：`app/data/audio_emotion_map.json` + `颂钵音频_分类/folders.json`
输出：`app/data/audio_catalog.json`

每条音频带上：
- emotion / emotionZh —— 六情归属
- vadProfile —— 由所属情绪的 VAD 决定（同一情绪内相同，这是设计选择：
  六情是离散类别，我们没有逐文件的 VAD 实测；同情绪内的排序改由
  representativeness（分类把握）与多样性惩罚来区分）
- representativeness —— 分类把握（margin），代表"这段有多典型"
- baseFrequencyHz —— 实测基频 f0
- timbreTag —— 由 f0 分档：低频长音 / 中频稳定 / 高频清亮（沿用旧分类词汇）
"""

from __future__ import annotations

import json
import re
import os

import soundfile as sf

MAP_JSON = r"D:/大三项目组/颂钵/backend/app/data/audio_emotion_map.json"
FOLDERS_JSON = r"D:/大三项目组/颂钵/颂钵音频_分类_v2/folders.json"
RULES_JSON = r"D:/大三项目组/颂钵/backend/app/data/emotion_rules.json"
AUDIO_ROOT = r"D:/大三项目组/颂钵/颂钵音频_分类_v2"
OUT = r"D:/大三项目组/颂钵/backend/app/data/audio_catalog.json"

ID_PREFIX = {
    "joy": "JOY",
    "surprise": "SUR",
    "sadness": "SAD",
    "anger": "ANG",
    "fear": "FEA",
    "disgust": "DIS",
}

# 六类音频色彩的 VAD 坐标。V/D 取 -1..1，A 取 0..1。
# 这张表是"音频自身色彩"的坐标，与用户状态的 goalVad 不是一回事。
#
# anger 与 fear 的 V、A 几乎相同（都是高唤醒 + 强负效价），**只有 D 能分开**：
# 愤怒是高支配（想反击，D=0.80），恐惧是低支配（想逃，D=0.15）。
# 这是 VAD 模型里最经典的一组区分，也是我们唯一能表达"愤怒 vs 恐惧"的地方。
EMOTION_VAD = {
    "joy": (0.80, 0.70, 0.60),
    "surprise": (0.05, 0.90, 0.35),
    "sadness": (-0.65, 0.20, 0.25),
    "anger": (-0.70, 0.90, 0.80),
    "fear": (-0.75, 0.85, 0.15),
    "disgust": (-0.80, 0.55, 0.45),
}

DEFAULT_CAUTION = "装心脏起搏器者、孕妇、对声音敏感者请勿使用"


def vad_of(
    unit: dict[str, float], base: tuple[float, float, float]
) -> tuple[float, float, float]:
    """在类基准 VAD 上叠加个体声学偏移。

    为什么必须有这一步：如果同一类 30 条音频共用同一个 VAD，
    推荐打分里的「VAD 匹配度」在类内就是常数，等于根本没参与排序
    （v0.3.0 已经修过一次同类问题，这里不能退回去）。
    做法是把已经算好的声学特征映射成相对基线的偏移：
      明亮 + 长余韵 → V 略高；音色飘忽 → V 略低、D 略低
      冲击强 + 动态大 → A 略高
      音色稳 + 低频厚 → D 略高
    """
    bright = float(unit.get("bright", 0.5))
    tail = float(unit.get("tail", 0.5))
    unstable = float(unit.get("unstable", 0.5))
    percus = float(unit.get("percus", 0.5))
    loud = float(unit.get("loud", 0.5))
    lowness = float(unit.get("lowness", 0.5))

    v, a, d = base
    v += 0.16 * (bright - 0.5) + 0.10 * (tail - 0.5) - 0.12 * (unstable - 0.5)
    a += 0.18 * (percus - 0.5) + 0.12 * (loud - 0.5)
    d += 0.20 * (0.5 - unstable) + 0.10 * (lowness - 0.5)

    return (
        round(max(-1.0, min(1.0, v)), 3),
        round(max(0.0, min(1.0, a)), 3),
        round(max(-1.0, min(1.0, d)), 3),
    )


def load_forbidden() -> list[str]:
    """禁用词与规则表同源，避免两处不一致。"""
    try:
        rules = json.load(open(RULES_JSON, encoding="utf-8"))
        return rules.get("compliance", {}).get("forbiddenWords", [])
    except Exception:
        return ["治疗", "治愈", "诊断", "疗效", "康复", "医用", "处方"]


def safe_title(stem: str, item_id: str, emotion_zh: str, forbidden: list[str]) -> tuple[str, bool]:
    """把文件名里的禁用词清掉，避免合规检查在运行期炸掉。

    素材名里确实有「颂钵治疗音乐」「治愈的颂钵音疗」这类标题，
    它们出现在界面上就违反项目底线。这里做替换而不是丢弃，
    因为文件名还带着"几分钟""哪个钵"这类有用信息。
    替换后若过短或仍然残留，就退回编号式标题。
    """
    title = stem
    for word in forbidden:
        title = title.replace(word, "")
    # 清理替换后留下的空括号与断句，去掉孤零零的「的」
    for junk in ("【】", "[]", "（）", "()"):
        title = title.replace(junk, "")
    title = re.sub(r"[，,]\s*的", "，", title)
    title = re.sub(r"\s+的", " ", title)
    title = re.sub(r"\s+", " ", title)
    title = re.sub(r"^[的\s，,]+", "", title)
    title = re.sub(r"[的\s，,]+$", "", title)
    title = title.strip(" -_·")

    if not title or any(w in title for w in forbidden):
        return f"{emotion_zh}类颂钵音频 {item_id}", True
    return title, title != stem


def timbre_of(f0: float) -> str:
    if f0 < 200:
        return "低频长音"
    if f0 < 500:
        return "中频稳定"
    return "高频清亮"


def main() -> None:
    payload = json.load(open(MAP_JSON, encoding="utf-8"))
    folders = json.load(open(FOLDERS_JSON, encoding="utf-8"))["folders"]
    folder_of = {info["emotion"]: name for name, info in folders.items()}

    items = sorted(
        payload["items"],
        key=lambda x: (x["emotion"], -x["margin"], x["file"]),
    )

    counters: dict[str, int] = {}
    out_items: list[dict] = []
    masked: list[str] = []
    forbidden = load_forbidden()
    for item in items:
        emo = item["emotion"]
        counters[emo] = counters.get(emo, 0) + 1
        folder = folder_of[emo]
        path = os.path.join(AUDIO_ROOT, folder, item["file"])
        try:
            duration = round(float(sf.info(path).duration), 2)
        except Exception:
            duration = 0.0

        f0 = float(item["raw"]["f0"])
        stem = os.path.splitext(item["file"])[0]
        item_id = f"{ID_PREFIX[emo]}-{counters[emo]:03d}"
        title, renamed = safe_title(stem, item_id, item["emotion_zh"], forbidden)
        if renamed:
            masked.append(f"{stem} → {title}")

        out_items.append(
            {
                "id": item_id,
                "title": title,
                "originalTitle": stem,
                "file": item["file"],
                "folder": folder,
                "emotion": emo,
                "emotionZh": item["emotion_zh"],
                "vadProfile": list(vad_of(item.get("unit", {}), EMOTION_VAD[emo])),
                # 分类把握：同情绪内越靠前越"典型"。
                # 注意不能直接用 margin：文件名标注的音频 margin 是 1.0，
                # 会把其余 189 条声学判定的全部压在下面，Top-N 永远只从
                # 那 34 条里出（喜悦类只有 3 条标注，直接凑不出 3 个候选）。
                # 这里把两条来源放到同一量纲：人工标注 0.90 封顶，
                # 声学判定按 margin 放大后 0.85 封顶，让判定很典型的
                # 声学样本也能排上来。
                "representativeness": (
                    0.90
                    if item["source"] == "name"
                    else round(min(0.85, float(item["margin"]) * 3.0), 3)
                ),
                "labelSource": item["source"],  # name=人工标注, acoustic=声学判定
                "durationSeconds": duration,
                "baseFrequencyHz": f0,
                "timbreTag": timbre_of(f0),
                "recommendedVolume": 0.4,
                "fadeInSeconds": 3.0,
                "fadeOutSeconds": 0.8,
                "caution": DEFAULT_CAUTION,
                "placeholder": False,
            }
        )

    dist: dict[str, int] = {}
    for it in out_items:
        dist[it["emotionZh"]] = dist.get(it["emotionZh"], 0) + 1

    catalog = {
        "catalogVersion": "catalog-2.0.0",
        "note": (
            "由 scripts/build_audio_library.py 从六类情绪分类（喜悦/惊讶/悲伤/愤怒/恐惧/厌恶）生成。"
            "改分类请重跑该脚本，不要手改本文件。"
        ),
        "audioRoot": AUDIO_ROOT,
        "emotionVad": {k: list(v) for k, v in EMOTION_VAD.items()},
        "count": len(out_items),
        "distribution": dist,
        "items": out_items,
    }
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(catalog, fh, ensure_ascii=False, indent=1)

    print(f"已写入 {OUT}")
    print(f"  共 {len(out_items)} 条")
    for zh, n in sorted(dist.items(), key=lambda kv: -kv[1]):
        print(f"    {zh}: {n}")

    if masked:
        print(f"\n  ⚠️ {len(masked)} 条标题含禁用词，已净化：")
        for line in masked[:6]:
            print(f"    {line}")
        if len(masked) > 6:
            print(f"    …另有 {len(masked) - 6} 条")

    durations = [i["durationSeconds"] for i in out_items if i["durationSeconds"] > 0]
    short = sum(1 for d in durations if d < 180)
    print(f"\n  时长：最短 {min(durations):.0f}s，中位 {sorted(durations)[len(durations)//2]:.0f}s，"
          f"短于默认播放 180s 的 {short} 条（播放时需循环）")


if __name__ == "__main__":
    main()
