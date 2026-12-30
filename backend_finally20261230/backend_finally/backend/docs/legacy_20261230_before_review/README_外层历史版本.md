# 五音颂钵体验系统 · 后端

> v1.0.0 ｜ FastAPI ｜ 2026-12-21 全方位重构
> 旧后端（颂钵放松度四档）归档在 `_legacy/`，可回滚。

## 一、流程

```
绑定手环 → 8 题问卷（可边答边试听） → 180 秒基线采集 → 五音推荐
        → 40 分钟播放（三音轨：背景音乐 + 生成组合颂钵 + 心理暗示语言） → 体验报告（7 区）
```

状态机：`wait_device → questionnaire → baseline → recommend → playing → report`

| 阶段 | 说明 |
|---|---|
| wait_device | 绑定手环（`deviceId`），未接真实手环时后端按模拟数据出帧 |
| questionnaire | 8 题；`start` 返回题目与试听列表；提交时一并交体验前自评 |
| baseline | 180 秒基线（演示 30 秒），时间到自动结算 |
| recommend | 五音计分 + 三维检索推荐（主推 / 备选 / 背景 / 各阶段语音） |
| playing | 2400 秒（演示 120 秒），6 阶段：进场 / 基线 / 初松 / 深浸 / 静默 / 收束 |
| report | 生成 7 区报告字段 |

## 二、启动

```powershell
cd D:\大三项目组\颂钵\backend
mamba run -n songbo-b uvicorn app.main:app --host 127.0.0.1 --port 8005
```

- 体验端：<http://127.0.0.1:8005/>
- 音频管理：<http://127.0.0.1:8005/admin>
- 健康检查：`GET /api/health`

## 三、五音计分引擎（`app/core/wuyin.py`）

```
Score(E) = BaseScore(E) 1.0–5.0  +  当令六气 +0.8  +  时段流注 +0.3
```

- 六气：按公历月日（初之气 1/20–3/20 木 … 终之气 11/22–1/19 水）
- 时段：05–09 木 / 09–13 火 / 13–17 土 / 17–21 金 / 21–05 水
- 主导五行取最高分；并列按 Q1 场景兜底（助眠→火/水，专注→土/金，其余见 `SCENE_PRIORITY`）
- Q7 能量：B 平缓=本音、A 正盛=制亢/疏导、C 微蓄=补母（`ROUTE` 矩阵）
- Q8 音色：deep_low / bright_harm / nature_mix，用于检索过滤

问卷选项映射：Q1 A–F=场景 explore/meditate/focus/relax/recharge/sleep；Q2–Q6 A–E=1–5 分（木火土金水）；
Q7 A/B/C=excess/balanced/low；Q8 A/B/C=对应音色。

## 四、音频库与自定义添加

`data/audio_library.json` + `data/uploads/`。初始为空（音源尚未引进）。

每条带三维标签：`role`（bowl/bg/voice）、`tone`（jue/zhi/gong/shang/yu）、`timbre`、`scene`、`stage`（voice 用）。

**上传（含 AI 生成颂钵）**

```bash
curl -X POST http://127.0.0.1:8005/api/admin/audio \
  -F file=@jue.wav -F role=bowl -F tone=jue -F timbre=deep_low -F scene=sleep \
  -F audioId=ai_jue -F "title=AI 角音 舒展" -F source=ai
```

- 支持 `.mp3/.wav/.m4a/.ogg/.flac`，单文件 ≤ 200 MB
- 检索分级：tone+scene+timbre → tone+scene → tone+timbre → tone → 备选五音 → 任意 bowl
- 库为空时推荐仍会生成（wuyin 结果照常），`audioPending=true`，前端提示先上传

## 五、接口一览

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/sessions` | 创建会话 `{userName, demoMode}` |
| GET | `/api/sessions/{id}` | 当前会话视图（按真实时间懒结算） |
| POST | `/api/sessions/{id}/device` | 绑定手环 |
| POST | `/api/sessions/{id}/questionnaire/start` | 返回 8 题 + 试听列表 |
| POST | `/api/sessions/{id}/questionnaire` | 提交答案 + 体验前自评 |
| POST | `/api/sessions/{id}/frames` | 外部生理帧（hr/rmssd/br/spo2/motion/rr） |
| POST | `/api/sessions/{id}/playback/start` | 开始 40 分钟播放 |
| POST | `/api/sessions/{id}/mood/after` | 体验后自评 |
| GET | `/api/sessions/{id}/report` | 7 区报告 |
| GET | `/api/audio/{id}/file` | 音频文件（支持 Range） |
| GET | `/api/audio/trial` | 试听列表 |
| GET/POST/PATCH/DELETE | `/api/admin/audio...` | 音频库管理 |
| POST | `/api/admin/audio/import` | 引导词表格 + 多文件批量导入（`dryRun` 预检） |
| POST | `/api/admin/audio/import-dir` | 本地素材目录导入 / 列目录文件 |
| GET | `/api/guide` | 引导词总览（每阶段几套、缺文稿/缺文件） |
| GET | `/api/guide/{stage}` | 某阶段全部引导词（含文稿） |
| GET | `/api/guide/template.csv` | 导入模板下载 |
| GET | `/api/meta` | 问卷、阶段、常量 |

## 六、三音轨

| 轨 | 角色 key | 音量 | 说明 |
|---|---|---|---|
| 背景音乐 | `bg` | 0.16 | 整段循环，不随阶段变化 |
| 生成组合颂钵 | `bowl` | 0.45 | 主推五音，整段循环 |
| 心理暗示语言 | `voice` | 0.80 | 采集期用 `baseline` 引导词；播放期按 arrive/initial_relax/deep_immersion/silence/closing 切换 |

前端 `static/index.html` 用三个 `<audio>` 同步播放；阶段变化时只换语音。
引导词建议单独用一个 `<audio>`（采集期与播放期都要用），接入见第十一节。

## 七、报告 7 区

对齐 `docs/体验报告样板与各专业指标说明(1)/02_图文完整报告模板`：

- 区 0 页眉：`userName/sessionDateTime/durationMin/reportId`
- 区 1 身心签：`score/scoreDelta/q1_scene/sixQiName/timeSlotName/heroTitle/heroSummary/finalState/toneStamp`
- 区 2 四卡：`hrBefore/After`、`rmssdDelta`、`brBefore/After`、`stillBefore/stillPct`、`moodBefore/After`
- 区 3 曲线：`curvePoints[6]`、`peakMin`、`curveCaption`
- 区 4 五行画像：`scores`、`dominantElement`、`q7_energy`、`sixQiElement`、`timeElement`、`whyBody`
- 区 5 处方：`trackName/primaryTone/audioFile/q8_timbre/routingRule/bestTime/homeGuide`
- 区 6 养护：`tips[3]`
- 区 7 日签：`closingQuote/sessionCount` + 固定合规页脚

总分：主观 40% + 心率/RMSSD 35% + 呼吸/静卧 25%，0–10 分。
所有文案遵守合规口径（不出现诊断/治疗/疗效承诺）。

## 八、代码结构

```
app/
  core/wuyin.py      五音计分与路由（纯函数）
  core/metrics.py    生理指标 + 40 分钟曲线（纯函数）
  core/config.py     参数与 6 阶段
  services/audio_lib.py  音频库 + 上传 + 三维检索 + 引导词轮换
  services/guide_import.py 引导词表格解析与批量导入
  services/session.py    会话状态机
  services/manager.py    会话管理 + 落盘
  services/report.py     7 区报告
  api/routes.py          路由
  static/index.html      体验端
  static/admin.html      音频管理 + 引导词导入
data/
  audio_library.json     音频库（v1，初始为空）
  templates/             引导词导入模板（csv / xlsx）
  uploads/               上传文件
  sessions/              会话快照与事件日志
```

## 九、测试

```powershell
mamba run -n songbo-b python -m pytest tests -q
```

30 项：六气/时段边界、问卷说明 3.1 演算示例（2026-12-17 22:30 → 火·正盛 → 羽音《静夜》）、路由矩阵、平局兜底、
完整状态机（演示/真实时长）、空库待上传、上传→精确命中、API 端到端、删除/停用；
引导词侧：中英文表头与别名、枚举校验、UTF-8/GBK、整表预检与去重、dryRun 不落库、
缺文件逐行报错、目录导入、套号轮换与通用回退、采集期 baselineGuide、阶段语音随推荐下发、
guide 总览与模板下载、meta 阶段表。

## 十、迁移说明

- `_legacy/` 保存 v0.11 旧后端（颂钵放松四档 + 223 条素材索引），未删除；旧 `scripts/` 一并归档。
- 数据库：无外部 DB，全部 JSON 文件；`data/audio_library.json` 为新格式，勿与旧 `audio_catalog.json` 混用。

## 十一、引导词接入（工作梳理行 9）

引导词 = 心理暗示语音。与颂钵/背景音不同，它是**按阶段、按套**组织的，且带文稿。

**阶段（`VOICE_STAGES`）**：`baseline`（180 秒采集期）+ `arrive` 进场 / `initial_relax` 初松 /
`deep_immersion` 深浸 / `silence` 静默 / `closing` 收束。留空 = 全程通用。

> 注意：播放期第 2 段在 `STAGES` 里也叫「基线」，那是静息记录段、不放语音；
> 语音的 `baseline` 专指采集期的 180 秒引导词。

**每条引导词的字段**：`id / title / stage / setNo（套号）/ text（文稿）/ source / file`。
文稿用于字幕与合规审阅，不出现诊断、治疗、疗效承诺。

### 导入（表 + 素材）

| 方式 | 用法 |
|---|---|
| 表格 + 文件 | `POST /api/admin/audio/import`，`table`=csv/xlsx，`files`=多个音频（可重复），`defaultRole=voice`，`dryRun=true` 只预检 |
| 本地目录 | `POST /api/admin/audio/import-dir`，`{dir, table?}`；不填 `table` 只回目录内音频清单 |
| 单条 | 管理页 `/admin` 直接上传，可填套号与文稿 |
| 模板 | `GET /api/guide/template.csv`；`data/templates/引导词导入模板.xlsx` 同步提供 |

表头中英文都认（别名见 `guide_import.HEADER_ALIAS`），必填只有 `file`（文件名，与提交的
音频按文件名不区分大小写配对）：

```csv
编号,角色,阶段,套号,标题,文件名,文稿,来源
voice_baseline_1,voice,基线,1,基线引导·第1套,voice_baseline_1.mp3,"把注意力放回呼吸……",ai
```

枚举可写中文：角色 `语音/颂钵/背景`；阶段 `基线/进场/初松/深浸/静默/收束`；
五音 `角/徵/宫/商/羽`；音色 `低沉浑厚/清脆空灵/自然融音`；场景 `探索/冥想/专注/减压/修复/助眠`。

导入结果：`{added, errors[{row, reason}], addedCount, errorCount}`，逐行报错不中断整表。

### 取用与轮换

- 采集期：`GET /api/sessions/{id}` 的 `baselineGuide`，问卷一提交就有值（`id/title/stage/setNo/text/fileUrl`）
- 播放期：`recommendation.voices.{stage}`，按阶段取；没素材的阶段是 `null`，前端跳过即可
- **轮换**：同一阶段有多套时，按会话 id 做稳定哈希选一套——一场体验内不会换人声，换一场就换一套
- 总览：`GET /api/guide`（每阶段几套、有没有缺文稿/缺文件）、`GET /api/guide/{stage}`

前端接入（三音轨之外只加一个 `audio`）：

```js
// 采集期
if (v.baselineGuide && !guideAudio.src.endsWith(v.baselineGuide.fileUrl))
  guideAudio.src = v.baselineGuide.fileUrl, guideAudio.play();
// 播放期换阶段
const g = v.recommendation?.voices?.[v.playback.stage?.key];
if (g) guideAudio.src = g.fileUrl;
```
