"""生成《颂钵系统推荐因素依据表》.xlsx（单表，A4 横向打印）。"""

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.properties import PageSetupProperties

OUT = r"D:\大三项目组\颂钵\backend\docs\颂钵系统推荐因素依据表.xlsx"


def xl_color(css_hex: str) -> str:
    value = css_hex.removeprefix("#").upper()
    if len(value) != 6:
        raise ValueError(f"Expected #RRGGBB, got: {css_hex}")
    return "FF" + value


XL_PRIMARY = xl_color("#4472C4")
XL_DARK = xl_color("#2F5597")
XL_WHITE = xl_color("#FFFFFF")
XL_TEXT = xl_color("#1A1A1A")
XL_MUTED = xl_color("#595959")
XL_BORDER = xl_color("#BFBFBF")
XL_ZEBRA = xl_color("#F4F7FB")
XL_NOTE = xl_color("#FAFAF7")

thin = Side(style="thin", color=XL_BORDER)
box = Border(left=thin, right=thin, top=thin, bottom=thin)

HEADERS = [
    "推荐因素",
    "当前项目中的含义",
    "对应研究依据（含 PDF 直链）",
    "能够支持什么",
    "不能声称什么",
]

ROWS = [
    (
        "档位适配度\n权重 0.72",
        "放松度四档查互补矩阵：紧张→D3（最深）、偏紧→D2、平和→D1、放松→D0（最轻）；"
        "最优档与次优档的适配差为 0.45，决定候选池的主序。",
        "Bernardi 等（2006，Heart 92:445-452）：节奏越快，通气量、血压与心率越高；"
        "慢速或冥想性音乐诱导放松，插入的静默段使心率血压降至基线以下。\n"
        "https://pmc.ncbi.nlm.nih.gov/articles/PMC1860846/pdf/445.pdf",
        "支持「放松度与声音深浅取互补方向」有自主神经通路依据，即越紧张给越深沉的音色。",
        "不能证明「紧张必须配 D3」这一具体映射；矩阵取值（0 / 0.1 / 0.55 / 1.0）是设计约定，不是文献结论。",
    ),
    (
        "镇静度贴合\n权重 0.13",
        "音频人工标注的镇静度 c 与目标值 target（= 0.48 − 0.18r）的距离，"
        "按 1 − |c − target| / 0.5 打分，同档内越接近目标越靠前。",
        "de Witte 等（2020，Health Psychol Rev 14:294-324）：104 项 RCT、327 个效应量、9617 名被试，"
        "生理效应 d = 0.380、心理 d = 0.545，其中对心率的效应 d = 0.456。\n"
        "https://pure.uva.nl/ws/files/58927620/Effects_of_music_interventions_on_stress_related_outcomes_a_systematic_review_and_two_meta_analyses.pdf",
        "支持「声音干预对心率等生理指标有可测效应」，因此按镇静程度排序有依据。",
        "不能声称镇静度是物理量或效价测量；它是 223 条素材的人工听感评分，0.7 不对应任何生理状态。",
    ),
    (
        "基频贴合\n权重 0.15",
        "音频基频 f0 与目标基频（90–600 Hz 对数映射）的倍频程距离，容差 2 个八度；"
        "贴合度 = 1 − |log2(f0 / targetHz)| / 2。",
        "Zwicker & Fastl（2007，Psychoacoustics, Springer）：音高感知呈对数性质（Mel / Bark 尺度），"
        "80→160 Hz 与 800→1600 Hz 在听感上等价。\n"
        "https://link.springer.com/book/10.1007/978-3-540-68888-4",
        "支持用倍频程而非赫兹差度量「音高接近程度」，符合听觉感知规律。",
        "不能证明某基频对应某放松水平；90–600 Hz 端点与 Spearman −0.664 均来自本库自有标注，非文献值。",
    ),
    (
        "本场刚放过\n扣 0.15",
        "本次会话已播放过的音频扣 0.15，保证换曲；0.15 略大于同档内 closeness 的最大影响（1 × 0.13）。",
        "de Witte 等（2020）：讨论重复暴露与习惯化，但未给出重复次数与效果的定量结论。\n"
        "https://pure.uva.nl/ws/files/58927620/Effects_of_music_interventions_on_stress_related_outcomes_a_systematic_review_and_two_meta_analyses.pdf",
        "支持「同一会话内避免重复同一素材」是合理的体验设计。",
        "不能声称「重复会降低疗效」；没有颂钵重复暴露的对照证据。",
    ),
    (
        "同档已选\n扣 0.06",
        "Top-3 内同一档位每被选走一条，后续同档候选降权 0.06，用于列表内分散。",
        "无直接文献。属推荐系统多样性的常规做法（MMR 类重排）。本项权重由「必须小于换曲惩罚 0.15、"
        "只做列表内排序」反推。",
        "支持 Top-3 不应全是同一档、听感雷同的三段。",
        "不能声称列表多样性会提升生理放松效果。",
    ),
    (
        "基频过近\n扣 0.03",
        "与已选音频相差小于 0.25 个八度时降权，避免三段基频几乎一样。",
        "Zwicker & Fastl（2007）：听觉系统对四分之一八度量级的频率差异可分辨，过近会被听成同一音高。\n"
        "https://link.springer.com/book/10.1007/978-3-540-68888-4",
        "支持「基频过于接近会被听成同一段」这一判断。",
        "不能声称基频差异本身影响放松效果。",
    ),
]

NOTES = [
    "说明 1：旧版的「心率偏离强度」与「VAD 目标匹配」在当前链路中已不存在——心率偏离并入一维放松度 "
    "−(0.65·z_HRV + 0.35·z_HR)，VAD 自 v3.0.0 起停用（配置项 emotion_recommend_vad_weight 仅残留，不参与打分）。",
    "说明 2：「音频代表性」未接入打分。配置中存在 emotion_recommend_representativeness_weight = 0.12，"
    "但 recommend() 的候选打分只用适配度、镇静度贴合、基频贴合三项。",
    "说明 3：链接均为 PDF 文件地址；Zwicker & Fastl 为 Springer 专著，无开放 PDF，仅给书页。"
    "OUP / Wiley 的页面首次打开可能先出现验证页，等待数秒自动进入。",
    "说明 4：分档切点（−0.8 / −0.3 / 0.6）、映射系数（0.48 / 0.18）与三项权重属设计参数，无文献可引，"
    "应写作「参数设定 + 待真实人群标定」。",
]

wb = Workbook()
ws = wb.active
ws.title = "推荐因素依据"
wb.properties.title = "颂钵系统推荐因素依据表"

# ---- 标题区（第 1 行）----
ws.merge_cells("A1:E1")
c = ws["A1"]
c.value = "颂钵声景放松辅助系统 · 推荐因素与依据"
c.font = Font(name="微软雅黑", size=14, bold=True, color=XL_WHITE)
c.fill = PatternFill("solid", fgColor=XL_DARK)
c.alignment = Alignment(horizontal="center", vertical="center")
ws.row_dimensions[1].height = 34

# ---- 表头（第 2 行）----
for idx, name in enumerate(HEADERS, start=1):
    cell = ws.cell(row=2, column=idx, value=name)
    cell.font = Font(name="微软雅黑", size=10, bold=True, color=XL_WHITE)
    cell.fill = PatternFill("solid", fgColor=XL_PRIMARY)
    cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    cell.border = box
ws.row_dimensions[2].height = 38

# ---- 数据区（第 3~8 行）----
first_data_row = 3
for i, row in enumerate(ROWS):
    r = first_data_row + i
    for j, value in enumerate(row, start=1):
        cell = ws.cell(row=r, column=j, value=value)
        cell.font = Font(
            name="微软雅黑",
            size=9,
            bold=(j == 1),
            color=XL_TEXT,
        )
        cell.alignment = Alignment(
            horizontal="center" if j == 1 else "left",
            vertical="top",
            wrap_text=True,
        )
        cell.border = box
        if i % 2 == 1:
            cell.fill = PatternFill("solid", fgColor=XL_ZEBRA)

    # 研究依据列整格挂超链接（每行至多一个地址）
    text = row[2]
    url_start = text.find("http")
    if url_start >= 0:
        url = text[url_start:].strip()
        link_cell = ws.cell(row=r, column=3)
        link_cell.hyperlink = url
        link_cell.font = Font(name="微软雅黑", size=9, color=XL_TEXT)

# ---- 说明区（第 10 行起）----
note_title_row = first_data_row + len(ROWS) + 1
ws.merge_cells(start_row=note_title_row, start_column=1, end_row=note_title_row, end_column=5)
t = ws.cell(row=note_title_row, column=1, value="口径说明")
t.font = Font(name="微软雅黑", size=10, bold=True, color=XL_TEXT)
t.alignment = Alignment(horizontal="left", vertical="center")
t.fill = PatternFill("solid", fgColor=XL_NOTE)
t.border = box

for i, note in enumerate(NOTES):
    r = note_title_row + 1 + i
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=5)
    n = ws.cell(row=r, column=1, value=note)
    n.font = Font(name="微软雅黑", size=8.5, color=XL_MUTED)
    n.alignment = Alignment(horizontal="left", vertical="top", wrap_text=True)
    n.border = box
    n.fill = PatternFill("solid", fgColor=XL_NOTE)
    ws.row_dimensions[r].height = 30

# ---- 列宽 ----
widths = {"A": 17, "B": 38, "C": 52, "D": 30, "E": 30}
for col, w in widths.items():
    ws.column_dimensions[col].width = w

# ---- 冻结与打印 ----
ws.freeze_panes = "A3"
last_row = note_title_row + len(NOTES)
ws.print_area = f"A1:E{last_row}"
ws.print_title_rows = "1:2"
ws.page_setup.orientation = "landscape"
ws.page_setup.paperSize = ws.PAPERSIZE_A4
ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
ws.page_setup.fitToWidth = 1
ws.page_setup.fitToHeight = 0
ws.print_options.horizontalCentered = True
ws.page_margins.left = 0.3
ws.page_margins.right = 0.3
ws.page_margins.top = 0.45
ws.page_margins.bottom = 0.45
ws.oddFooter.center.text = "第 &P 页 / 共 &N 页"
ws.oddFooter.center.size = 8
ws.oddFooter.center.color = "808080"

wb.save(OUT)
print("saved:", OUT)
