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

### 真实手环 cheez_ble（默认页面模式）

使用当前环境的 Windows PowerShell 运行 `./start_real_band.ps1`（首次安装依赖：`python -m pip install -r requirements.txt`）。页面默认真实手环模式，点击连接后由后端直接接收 BLE 数据。第三列是 HRV，不是血氧；模拟模式需手动选择。详见 [BLE 调试说明](docs/BLE_cheez_ble.md)。

```powershell
cd D:\大三项目组\颂钵\backend
mamba run -n songbo-b uvicorn app.main:app --host 127.0.0.1 --port 8005
```

- 体验端：<http://127.0.0.1:8005/>
- 音频管理：<http://127.0.0.1:8005/admin>
- 健康检查：`GET /api/health`

## 三、五音计分引擎（`app/core/wuyin.py` + `app/core/phy.py`）

```
Score(E) = BaseScore(E) 1.0–5.0 × w(E)  +  当令六气 +0.8  +  时段流注 +0.3
w(E)     = clip(1 + 0.35·Σ_m loading(E,m)·s_m, 0.75, 1.35)      （生理权重，缺省 1.0）
```

- 六气：按公历月日（初之气 1/20–3/20 木 … 终之气 11/22–1/19 水）
- 时段：05–09 木 / 09–13 火 / 13–17 土 / 17–21 金 / 21–05 水
- **生理权重（2026-12-29 新增）**：采集期末 60 帧相对"刚坐下"前 60 秒基线的四个信号
  `hr`（心率偏高）、`hrv`（RMSSD 偏低）、`br`（呼吸率偏高）、`still`（静息度低于 85% 目标）→
  五行载荷矩阵 `PHY.PHYSIO_ELEMENT_LOADINGS` → `w(E)`；缺基线 / 窗口 <10 帧 / 无偏离 / 只有模拟帧（`sim`）时 `w(E)≡1`，
  与纯问卷计分逐位相同。真实来源 `ppg / ppg-replay / band`。详见 `docs/生理链路对接说明.md` §6
- 主导五行取最高分；并列按 Q1 场景兜底（助眠→火/水，专注→土/金，其余见 `SCENE_PRIORITY`）
- Q7 能量：B 平缓=本音、A 正盛=制亢/疏导、C 微蓄=补母（`ROUTE` 矩阵）
- Q8 音色：deep_low / bright_harm / nature_mix，用于检索过滤
- 紧绷度只决定起手音量与进场留白（`toneDecision.gainDb/leadInSeconds`），不换音；结果字段 `baseScores / weightedScores / physioWeights / physioSummary / dominantChangedByPhysio` 可追溯

问卷选项映射：Q1 A–F=场景 explore/meditate/focus/relax/recharge/sleep；Q2–Q6 A–E=1–5 分（木火土金水）；
Q7 A/B/C=excess/balanced/low；Q8 A/B/C=对应音色。

## 四、音频库与自定义添加

`data/audio_library.json` + `data/uploads/`。初始为空（音源尚未引进）。

每条带三维标签：`role`（bowl/bg/voice）、`tone`（jue/zhi/gong/shang/yu）、`timbre`、`scene`、`stage`（voice 用）。

**表 1 资产接收位**（对齐《颂钵字段与资产表》，导入/上传/编辑都能收）：
`id`(asset_id) / `category` / `title`(sound_name) / `file`(file_name) / `material` /
`tone`(tone_tag) / `timbre`(timbre_tag) + `timbreNote` / `scenes`(scene_tag 多值) +
`matchRule` / `applicableState` / `durationSeconds` / `pitchHz` / `lufs`。
表格导入时表头可用「编号\n(asset_id)」这类带换行括号的原始写法，`[scene_tag: …]` 会自动拆成多值。

**上传（含 AI 生成颂钵）**

```bash
curl -X POST http://127.0.0.1:8005/api/admin/audio \
  -F file=@jue.wav -F role=bowl -F tone=jue -F timbre=deep_low -F scene=sleep \
  -F audioId=ai_jue -F "title=AI 角音 舒展" -F source=ai
```

- 支持 `.mp3/.wav/.m4a/.ogg/.flac`，单文件 ≤ 200 MB
- 检索分级：tone+scene+timbre → tone+scene → tone+timbre → tone → 备选五音 → 任意 bowl
- 库为空时推荐仍会生成（wuyin 结果照常），`audioPending=true`，前端提示先上传
- 规则工作台导出的 `02_建库配置与资产索引.json` 可直接当 `table` 上传（只取 `assets` 数组）

## 五、接口一览

> 完整请求/响应字段、公共对象（SessionView / wuyin / recommendation / toneDecision / tension / report）与错误码见 **`docs/接口文档.md`**；后续接真实音频库 / 手环 SDK / 自研权重模型见 **`docs/接入预留说明.md`**；在线 Swagger 在服务启动后的 `/docs`。下表为速查。

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/sessions` | 创建会话 `{userName, demoMode}` |
| GET | `/api/sessions/{id}` | 当前会话视图（按真实时间懒结算） |
| POST | `/api/sessions/{id}/device` | 绑定手环 |
| POST | `/api/sessions/{id}/questionnaire/start` | 返回 8 题 + 试听列表 |
| POST | `/api/sessions/{id}/questionnaire` | 提交答案 + 体验前自评 |
| POST | `/api/sessions/{id}/frames` | 外部生理帧（hr/rmssd/br/spo2/motion/rr，`src` 标来源） |
| POST | `/api/sessions/{id}/ppg` | 原始 PPG：`samples` 数组或设备一行 `ADC,HR,SPO2` |
| GET | `/api/sessions/{id}/vitals` | 最近 PPG 判读 + 个人基线 + 实时紧绷度 |
| POST | `/api/sessions/{id}/ppg/replay` | 合成波形走全链路（无手环验收） |
| POST | `/api/sessions/{id}/playback/start` | 开始 40 分钟播放 |
| POST | `/api/sessions/{id}/mood/after` | 体验后自评 |
| POST | `/api/sessions/{id}/feedback` | 听后 1 秒微反馈（回写 `track_id/primary_element/energy_state/six_qi/feedback_level`） |
| GET | `/api/sessions/{id}/report` | 7 区报告 |
| GET | `/api/audio/{id}/file` | 音频文件（支持 Range） |
| GET | `/api/audio/trial` | 试听列表 |
| GET/POST/PATCH/DELETE | `/api/admin/audio...` | 音频库管理 |
| POST | `/api/admin/audio/import` | 引导词表格 + 多文件批量导入（`dryRun` 预检） |
| POST | `/api/admin/audio/import-dir` | 本地素材目录导入 / 列目录文件 |
| GET | `/api/guide` | 引导词总览（每阶段几套、缺文稿/缺文件） |
| GET | `/api/guide/{stage}` | 某阶段全部引导词（含文稿） |
| GET | `/api/guide/template.csv` | 导入模板下载 |
| GET | `/api/bowl/catalog` | 五音颂钵可播条目（真实录音优先，缺失给模拟音） |
| GET | `/api/bowl/audio/{trackId}` | 颂钵音频取流（mock-<tone> 或库内 id，支持 Range） |
| GET | `/api/meta` | 问卷、阶段、常量、`bowlAudio` 策略与契约 |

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
  core/tension.py    紧绷程度算法（五层结构，纯函数）
  core/ppg.py        PPG → 心率/HRV（滑动平均带通 + 寻峰，纯 numpy）
  core/phy.py        个人基线（前 60 秒）→ 生理紧绷 → 与问卷融合
  core/bowl_synth.py 模拟钵音合成（非谐分音 + 拍频，纯 numpy）
  core/metrics.py    生理指标 + 40 分钟曲线（纯函数）
  core/config.py     参数与 6 阶段
  services/audio_lib.py  音频库 + 上传 + 三维检索 + 引导词轮换
  services/bowl_audio.py 颂钵音频接口（auto/mock/library 三策略，播放侧唯一入口）
  services/guide_import.py 引导词表格解析与批量导入
  services/session.py    会话状态机
  services/manager.py    会话管理 + 落盘
  services/report.py     7 区报告
  api/routes.py          路由
  static/index.html      体验端
  static/admin.html      音频管理 + 引导词导入
docs/
  紧绷程度算法说明.md     紧绷度口径、依据、标定计划与演算
  生理链路对接说明.md     PPG→HRV→紧绷→选曲的接法与验收
  颂钵音频接口.md        播放侧契约、模拟音参数、换真实音源三步
data/
  audio_library.json     音频库（v1，初始为空）
  templates/             引导词导入模板（csv / xlsx）
  uploads/               上传文件
  mock_bowl/             模拟钵音缓存（五音 × 60 秒）
  sessions/              会话快照与事件日志
```

## 九、测试

```powershell
mamba run -n songbo-b python -m pytest tests -q
```

88 项：六气/时段边界、问卷说明 3.1 演算示例（2026-12-17 22:30 → 火·正盛 → 羽音《静夜》）、路由矩阵、平局兜底、
完整状态机（演示/真实时长）、空库待上传、上传→精确命中、API 端到端、删除/停用；
引导词侧：中英文表头与别名、枚举校验、UTF-8/GBK、整表预检与去重、dryRun 不落库、
缺文件逐行报错、目录导入、套号轮换与通用回退、采集期 baselineGuide、阶段语音随推荐下发、
guide 总览与模板下载、meta 阶段表；
紧绷度侧（`tests/test_tension.py`）：三路证据合成算术、并列方向取均值、缺自评按中性、
作答趋同降级、四档单调、类型判定、自评落差提示、生理融合方向、旧名字转发、meta 口径、
会话与报告链路、六气/时段不入分。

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

## 十二、紧绷程度（问卷口径）

对应小程序"当前紧绷程度"展示。不依赖手环，纯问卷 + 体验前自评即可出分，解决 HRV 拿不到时
（卡点 1）也能给出状态反馈。

**算法主体**已独立到 `app/core/tension.py`，完整的口径依据、五层结构、质检规则、标定计划与演
算见 **`docs/紧绷程度算法说明.md`**（v2）。要点：

| 项 | 来源 | 归一方式 | 权重 |
|---|---|---|---|
| 状态项 | Q7 能量态 | 正盛 0.90 / 平缓 0.50 / 微蓄 0.25 | 0.40 |
| 底色项 | Q2–Q6 五维偏胜 | `(最高维 − 均值)/2.0` 截断到 0–1，再乘方向权重比 | 0.35 |
| 主观项 | 体验前自评 tension（1–10） | `(t−1)/9`，未填按 0.5 | 0.25 |

方向权重（《素问·阴阳应象大论》五志归五脏，紧度递减）：
木·怒 0.30 > 金·忧悲 0.26 > 土·思 0.22 > 火·喜 0.14 > 水·恐惊 0.08。
最高分并列时取并列维**均值**（不挑最大），避免把"木水并重"读成纯木郁。

**档位**：`<25 放松 / <50 平和 / <75 偏紧 / 其余 紧张`。

**质检**：五维全等 → 底色项记 0、类型记"未显偏胜"、置信度封顶 0.45；最高并列 → 封顶 0.65；
问卷侧与自评侧落差 ≥25 分 → 提示复核。置信度 <0.5 时前端只出档位话术、不出具体分数。

**接口**：`GET /api/sessions/{id}` 的 `tension`（问卷提交即出，字段含 score / levelZh / note /
typeZh / typeDesc / confidence / confidenceLabel / components / questionnaireScore / selfScore /
selfGap / notes）；报告里落成 `tensionScore / tensionLevel / tensionNote / tensionDrivers /
tensionType / tensionTypeDesc / tensionConfidence / tensionConfidenceLabel / tensionNotes`，提交
体验后自评后补 `tensionAfterScore / tensionAfterLevel / tensionDelta`。`GET /api/meta` 的
`tension` 带权重、能量映射、方向权重、切点、五种类型、置信度门槛、融合 λ 与剔除字段清单。

**边界**：Q1 场景、Q8 音色是"想要什么"，六气/时段是时令，都不计入本人紧绷；权重是工程设定，
需按《问卷说明》5.2 的"听后 1 秒微反馈"与专家 CVI 做标定。

## 十三、生理链路（PPG → 紧绷 → 选曲）

完整接法与验收见 **`docs/生理链路对接说明.md`**。要点：

```
PPG(125 Hz) → 带通 0.5–5 Hz → 寻峰 → IBI → HR / RMSSD / SDNN / pNN50 + 质量分
   → 个人基线（采集期前 60 秒，中位数 + MAD）
   → z_t = 0.65·(−z_HRV) + 0.35·z_HR → T_生理 = 50 + 20·z_t
   → T = 0.70·T_问卷 + 0.30·T_生理 → 五音路由 + 紧绷修正 → 报告
```

**基线为什么只取前 60 秒**：拿整段算基线又拿整段算"此刻多紧"，z 恒为 0，生理项永远 50 分，
融合只会把问卷分往中间拽。所以生理项只解释"相对刚坐下的变化"。

**三道闸**：前 60 秒 ≥15 帧且整段 ≥30 帧；HR 与 RMSSD 都有基线；当前窗口 ≥10 帧且 |z| ≥0.5。
任一不满足只出问卷分（`source=questionnaire`）。模拟帧（`src=sim`）一律不融合。

**选曲修正**（不动表 6 的 5×3 矩阵，只在其后加一层）：

| 紧绷度 | 音 | 播放参数 |
|---|---|---|
| < 50 | 按问卷路由 | 0 dB、进场 0 s |
| 50–75 | 不换 | −3 dB、进场 +30 s |
| ≥ 75 且原为本音共振 | 改走同五行相克分支 | −6 dB、进场 +45 s |
| ≥ 75 且原是相克/相生 | 不换 | −6 dB、进场 +45 s |

**无手环验收**：`POST /api/sessions/{id}/ppg/replay {"seconds":30,"hr":88,"rmssd":18}`，
走的是同一套带通/寻峰/基线/融合，不是写死的假数；`GET /vitals` 看判读与基线。

**已知限制**：20 秒窗口下 RMSSD 偏差可达 30–50%，只看趋势；无运动伪影融合；基线若在前
60 秒内说话/挪动会偏高；融合权重 0.3 待标定。

## 十四、颂钵音频接口（播放侧）

完整契约见 **`docs/颂钵音频接口.md`**。要点：

- **只有一个入口**：`bowl_audio.resolve(tone, gain_db, lead_in)` → 一段"能播的音频"。
  session、报告、前端都只认这个返回值，换音源只改这一层。
- **现在播模拟音**：`app/core/bowl_synth.py` 按颂钵的非谐分音（1 / 2.72 / 5.19 / 8.55 倍）
  与双振荡器拍频合成五音各一版 WAV，落 `data/mock_bowl/` 缓存；不是占位静音，
  所以音量衰减、进场留白、循环都能真实听到。
- **三策略**：`BOWL_AUDIO_PROVIDER=auto|mock|library`，默认 `auto`——库里有真实录音就用，
  没有就用模拟音；`library` 缺音会回落并标 `fallback=true`。
- **契约字段**：`provider / policy / trackId / tone / toneZh / title / url /
  durationSeconds / loop / gainDb / leadInSeconds / placeholder / fallback / note`。
- **接哪儿**：问卷试听（库空时给 5 条模拟音）、`recommendation.audio`、报告区 5
  （`audioProvider / audioUrl / audioTitle / audioPlaceholder / audioGainDb / audioLeadInSeconds`，
  旧 `audioFile` 保留）。
- **换真实音源**：上传 `role=bowl` + 正确 `tone` → `catalog` 里 `hasReal` 变 true →
  `auto` 自动切过去，代码零改动。

## 十五、五音 × 生命指标对应关系与低权重指标

依据《五音与智能手表生命指标对应关系及算法接口规范》（2026-12），实现集中在
`app/core/response_matrix.py`，并通过 `/api/meta` 的 `responseMatrix`、`vitalSigns`、
`lowWeightMetrics`、`vitalWeights` 对外暴露。

**响应矩阵**：五音（角/徵/宫/商/羽）各自记录对应五行脏腑、对应状态、声学/BPM 特征、
选曲倾向、重点观察指标与合规边界。各音共用 L1 生理评分底座；`primaryFocus` 只用于
报告解读与 L3 对照实验观察，不硬编码成疗效或专属加分。报告区 2 下方新增矩阵表并高亮
当前主推五音。

**呼吸率（BR）与血氧（SpO2）作为低权重辅助指标**：

| 指标 | 角色 | 总分权重 | 正常/参考范围 |
|---|---|---|---|
| 心率 HR | 主力 | 14.0% | 60–100 次/分 |
| HRV（RMSSD） | 主力 | 21.0% | 按个人基线 Δ% |
| 呼吸率 BR | 低权重辅助 | 7.4% | 12–20 次/分（舒适带 9–15） |
| 身体静默度 Still | 主力 | 13.7% | 越高越安稳，目标 ≥85% |
| 血氧 SpO2 | 低权重辅助 + 安全门控 | 4.0% | 95–100% |

一级权重：主观自评 40% + 心率/HRV 35% + 呼吸/静卧 21% + 血氧 4% = 100%。
报告字段新增 `brBand / spo2Before / spo2After / spo2Delta / spo2Status / vitalWeights /
toneResponse / responseMatrix`，前端区 2 显示 5 项指标并为 BR、SpO2 标注低权重。

**模拟数据**：无真实设备时，`_sim_frame` 生成的 BR 为 16→13.4 次/分、SpO2 为
98→98.5%，并夹在正常范围内；真实帧缺 BR/SpO2 时 `add_frame` 也会按进度补正常范围模拟值。
同时修复了模拟帧增量补齐逻辑：此前一旦有过模拟帧就不再补后续帧，导致轮询时报告只取到
最初几秒数据；现在仅当出现真实设备帧（`src=ppg/band`）时才停止补模拟帧。
