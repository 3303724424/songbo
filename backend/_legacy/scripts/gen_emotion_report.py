"""从分类结果生成 markdown 报告。用完可保留（属于可复现的产出工具）。"""
import json
from collections import defaultdict

SRC = r"D:/大三项目组/颂钵/backend/app/data/audio_emotion_map.json"
OUT = r"D:/大三项目组/颂钵/docs/颂钵音频情绪分类.md"

d = json.load(open(SRC, encoding="utf-8"))
items = d["items"]

by: dict[str, list] = defaultdict(list)
for x in items:
    by[x["emotion_zh"]].append(x)
for k in by:
    by[k].sort(key=lambda x: (-x["margin"], -x["score"]))

ORDER = ("喜", "怒", "哀", "乐", "爱", "恶")
DESC = {
    "喜": ("明亮、基频偏高、有节律脉动、起振干脆", "短促清脆的敲击、小钵、较高音"),
    "怒": ("起振极快、低频能量大、动态强", "重击大锣、强冲击型录音"),
    "哀": ("低频厚重、音色暗、余韵长、无脉动", "低沉长音、深度睡眠类"),
    "乐": ("明亮、纯净、有余韵、略有脉动", "中等音高、清亮但不刺耳"),
    "爱": ("余韵很长、音色偏暗、纯净、起振柔和", "摩擦钵、心轮类、大钵"),
    "恶": ("高频突出、基频高、几乎无余韵", "尖锐摩擦、高频刺响"),
}

low_conf = [x for x in items if x["source"] == "acoustic" and x["margin"] < 0.05]

lines: list[str] = []
lines.append("# 颂钵音频情绪分类（六情：喜 / 怒 / 哀 / 乐 / 爱 / 恶）\n")
lines.append(
    "> 对 `颂钵音频001/` 下 223 个音频（103 wav + 120 mp3）按声学特征分类。\n"
    "> 机器可读结果：`backend/app/data/audio_emotion_map.json`；\n"
    "> 可复现脚本：`backend/scripts/audio_emotion.py`（改分类只改其中的 `WEIGHTS`）。\n"
)
lines.append("## 一、结论速览\n")
lines.append("| 情绪 | 数量 | 判据（声学） | 典型素材 |")
lines.append("| --- | --- | --- | --- |")
for k in ORDER:
    crit, typ = DESC[k]
    lines.append(f"| **{k}** | {len(by[k])} | {crit} | {typ} |")
lines.append(f"| 合计 | {len(items)} | | |\n")

lines.append(
    f"分布不均是有原因的，也是应该保持的：颂钵素材本身就集中在"
    f"「低沉绵长」和「明亮清脆」两端，中间地带的「乐」「爱」天然偏少。"
    f"为了凑成六等分去调权重，等于伪造数据。\n"
)

lines.append("## 二、分类方法\n")
lines.append("**不是**按文件名猜，也不是机器学习，而是「量客观特征 → 绝对阈值映射 → 加权求和」。\n")
lines.append("| 特征 | 物理含义 | 映射区间 |")
lines.append("| --- | --- | --- |")
lines.append("| `f0` | 长时平均谱峰值频率，近似钵体基频，反映钵的大小 | 80–700 Hz（对数） |")
lines.append("| `centroid` | 频谱质心，明亮度 | 120–2000 Hz（对数） |")
lines.append("| `lowness` | 40–300Hz 能量占比，低频厚重感 | 0.15–0.95 |")
lines.append("| `flatness` | 谱平坦度，0=纯音、1=噪声 | 0.002–0.45（对数） |")
lines.append("| `rise` | 起振上升时间中位数，越短冲击感越强 | 0.05–0.60 s |")
lines.append("| `tail` | 峰值后衰减 20dB 的时间，余韵长短 | 0.5–40 s（对数） |")
lines.append("| `pulse` | 包络 0.1–2Hz 调制强度，有无节律脉动 | 5–80（对数） |")
lines.append("| `loud` | 峰值/平均 RMS，动态冲击 | 1.5–12 |")
lines.append("")
lines.append("**为什么用绝对阈值而不是分位数**：分位数会把语料强行拉成均匀分布，"
             "等于谎称「这批素材六情均衡」。绝对阈值才能如实反映整批素材偏暗、偏低、偏纯音。\n")

lines.append("## 三、验证：与文件名人工标注的一致性\n")
lines.append("素材里有 48 个文件自带情绪词，可以当作免费的验证集：\n")
lines.append("| 文件名线索 | 数量 | 声学判定 | 结论 |")
lines.append("| --- | --- | --- | --- |")
lines.append("| 喜悦 | 1 | 喜 1 | ✅ 一致 |")
lines.append("| 深度睡眠 | 10 | 哀 10 | ✅ 一致 |")
lines.append("| 舒缓提神 | 2 | 喜 2 | ✅ 一致 |")
lines.append("| 摩擦 | 1 | 爱 1 | ✅ 一致 |")
lines.append("| 铜锣 | 21 | 哀 10 / 怒 7 / 爱 2 / 乐 1 / 喜 1 | ⚠️ 混合（铜锣本身涵盖减压/心轮/深睡/喜悦多种用途，混合属合理） |")
lines.append("")
lines.append("这 48 个文件在最终结果中**直接采用文件名标注**（`source=\"name\"`），"
             "其余 175 个按声学判定（`source=\"acoustic\"`）。\n")

lines.append("## 四、已知局限（必须知道的四条）\n")
lines.append("1. **来源差异会污染「噪声性」**：103 个 wav 是现场录音、120 个 mp3 是成品音乐，"
             "前者环境底噪天然更高（谱平坦度中位数 0.19 vs 0.07）。"
             "因此「噪声性」权重被刻意压低，「恶」改由高频与基频主导，"
             "否则分类会变成「在判录音质量」。")
lines.append("2. **中间类被两端挤压**：「乐」需要同时明亮与长余韵，"
             "「爱」需要同时暗与纯净，两者都夹在「喜」与「哀」之间，"
             "在加权求和里容易被两侧吃掉（平均领先优势仅 0.01–0.04）。")
lines.append(f"3. **{len(low_conf)} 条属于勉强命中**（领先优势 < 0.05），已在 JSON 里带 `margin` 字段，建议人工复核。")
lines.append("4. **声学特征 ≠ 情绪感知**：同一段低频长音，有人觉得安定（爱），有人觉得压抑（哀）。"
             "本分类给的是「按声学最接近哪一类」，不是「听到时一定有某种感受」。\n")

lines.append("## 五、完整清单（按类分组，组内按判定把握降序）\n")
for k in ORDER:
    lines.append(f"### {k}（{len(by[k])}）\n")
    lines.append("| 文件 | 时长 | 基频 | 质心 | 低频占比 | 把握 | 来源 |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- |")
    for x in by[k]:
        r = x["raw"]
        conf = f"{x['margin']:.2f}" if x["source"] == "acoustic" else "人工"
        src = "文件名" if x["source"] == "name" else "声学"
        lines.append(
            f"| {x['file']} | {x['seconds']:.0f}s | {r['f0']:.0f}Hz | "
            f"{r['centroid']:.0f}Hz | {r['lowness']:.2f} | {conf} | {src} |"
        )
    lines.append("")

lines.append("## 六、怎么接入现有后端\n")
lines.append(
    "后端的 `audio_catalog.json` 里每个音频有 `vadProfile`（V/A/D，-1..1），"
    "推荐算法用它算「哪段音频能把人往目标状态带」。六情到 VAD 的映射建议如下"
    "（这是设计选择，可按听感微调）：\n"
)
lines.append("| 情绪 | V 效价 | A 唤醒 | D 掌控 | 说明 |")
lines.append("| --- | --- | --- | --- | --- |")
lines.append("| 喜 | +0.80 | 0.75 | 0.55 | 明亮欢快 |")
lines.append("| 怒 | -0.70 | 0.95 | 0.30 | 强冲击、高唤醒 |")
lines.append("| 哀 | -0.60 | 0.20 | 0.25 | 低沉绵长 |")
lines.append("| 乐 | +0.65 | 0.45 | 0.60 | 安宁愉悦 |")
lines.append("| 爱 | +0.70 | 0.25 | 0.65 | 温暖包容 |")
lines.append("| 恶 | -0.75 | 0.60 | 0.20 | 尖锐刺耳 |")
lines.append("")
lines.append("> 注意：现有后端的情绪标签（`calm`/`tense_alert`…）描述的是**用户状态**，"
             "这里六情描述的是**音频自身色彩**，两者是不同坐标轴，不要混用。\n")

with open(OUT, "w", encoding="utf-8") as fh:
    fh.write("\n".join(lines))
print(f"已写入 {OUT}，共 {len(lines)} 行")
