# Agent.md · 钵语知心项目接手与协作手册

> **2026-12-28 V5 最新交接说明**：先读 [`songbo-miniprogram/Agent.md`](songbo-miniprogram/Agent.md)。当前 `qianduan` 已包含原型视觉返修、档案PDF导出（含后端模板`displayTone`与下载器/适配器测试）、设备三阶段统一进度（设备准备→五音匹配→方案确认）；前端自动化46/46。下文“当前事实/提交同1128e23/11 tests”等为历史基线，不再作实时状态依据；实时事实始终以 `git status/log`、源码与测试为准。仅维护`qianduan`，不向`main`推送或强推。

> 面向接手本仓库的编码 Agent / 人工开发者。先读本文件建立工程地图，再按需读源码与验收证据；不要凭文件名或旧 README 推断功能。  
> 本文件与仓库根 `AGENTS.md` 并存：`AGENTS.md` 的 AOCI 区块是仓库托管的运行合同；本文件是工程手册，AOCI 工具语义冲突时以 `AGENTS.md`、实时 Guide 与工具 Schema 为准。
>
> **Git 操作先读 0.1 节**：当前负责人只维护 `qianduan`；该节的分支与提交安全边界优先于下文历史轮次记录。

## 0. 30 秒事实卡

| 项目 | 当前事实（2026-12-27 核对） |
| --- | --- |
| 仓库根 | `D:\projects\Agent_test\trae\songbo_proj_rebuild\草稿箱\songbo-qianduan`（PowerShell 可设 `$Repo` 为该路径） |
| 当前分支/提交 | 工作分支 `qianduan`，跟踪 `origin/qianduan`，两者提交同为 `1128e23`（稳定小程序前端与 v7 成片/文档已推送）。本文件是当前工作树中唯一待确认的本地修改，未提交、未推送；实时事实以 `git status --short --branch` 与 `git rev-parse HEAD origin/qianduan` 为准 |
| 本轮工作树改动 | 2026-12-27 仅更新根目录 `Agent.md`：同步当前分支事实、维护边界、验证命令与协作注意事项。未改前端源码、测试、`.gitignore`、Markdown/HTML/视频跟踪状态；未取消跟踪或删除任何既有文档、成片 |
| 当前产品主线 | `songbo-miniprogram/` 原生微信小程序，18 条生效路由，纯本地演示，无 npm/无打包构建脚本 |
| 小程序导入目录 | `songbo-miniprogram/`（内含 `project.config.json`、`miniprogramRoot: ./`、当前演示 AppID `wx8e985c32c4249e4d`） |
| 最小验证 | `node --test songbo-miniprogram/tests`；2026-12-26 最终工作树复核 `11 tests / 11 pass / 0 fail`（Node v26.14.0，约 135ms）；模拟器主流程/补测通过，详见 `02_文档中心/05_项目报告/全面复核与迭代修复报告-20261226.md` |
| 验收原始材料 | 本轮：工作区 `_build_assets/audit/`（审计/复用取证）、`_build_assets/audit-runtime/final.json`、`secondary-final.json`、`cap-*.png`、`_build_assets/qa-v2-result.json`、`_build_assets/final-engineering-check.txt`。上一轮历史：`_acceptance_evidence/run-20261226/`（28 机型/18 分钟长跑，**本轮未重跑**） |
| AOCI | 已随仓库提供 `tools/aoci/aoci.exe` 0.2.6（SHA-256 `2EDEBD7E...C516AE7B1`），已排除 `tools/aoci` 出索引范围；本轮按 `aoci_maintain`/`aoci_update_entry` 维护到当前工作树对齐（最终对齐证明以 `.aoci/ledger.jsonl`、`aoci.txt --repo verify/check`/Guide 与报告第 6 节为准） |
| 尚未接入 | 正式推荐算法、真实蓝牙/健康数据、账号/云同步、正式音频；Q7「有一点不适」分流规则、设计干净底图、用户独立组件资料未提供 |

**先保真再修改**：本项目的很多“数据”是原型演示值。不要把模拟心率、13 次/126 分钟档案、固定宫音样稿、占位音频说成真实能力或医疗结论。

## 0.1 Git 协作与提交安全边界（2026-12-27，现行）

- **唯一授权维护分支是 `qianduan`**。负责人只负责并维护 `qianduan`；不得把本地工作提交到 `main`，不得向远端 `main` 推送，不要自动把 `qianduan` 合并到 `main`。此前“合并到默认主分支”的要求已被负责人明确撤回；以后若确需操作 `main`，须由负责人单独、明确指示。
- **`main` 的当前事实**：截至本手册更新时，`origin/main` 仍为 `601473b`，远端其中包含原有 `d7caf40`、先前合并提交 `73d2df0` 与 v7 提交 `601473b`——这是此前已推送形成的历史状态，并非“未同步”。恢复远端 `main` 属于独立补救事项，未经专门确认不得执行普通回退、重置、rebase 或强推。
- **本地防误推**：本地 `main` 已仅在本机改名为 `archive/local-main-601473b-20261227`；该归档分支和 `backup/main-v7-known-good-20261227` 均已取消上游跟踪，本地已不存在名为 `main` 的分支。归档保留原提交，不删除成果；不要把它重新命名为 `main` 或推送。
- **当前 `qianduan` 内容**：`1128e23` 与 `origin/qianduan` 一致，包含原稿线性图标、收藏/详情爱心、高屏重排、完成页 `viewportFit()` 动态适配与测试，以及 `02_文档中心/06_产品展示视频/双声版-v7/` 的两版成片、字幕、storyboard、manifest、QA 与说明；`双声版-v6/` 与旧 `双声版/` 作为历史保留。v7 的 `1128e23` 是从 `601473b` 精确 cherry-pick 的同内容提交，不是把 `main` 分支历史合并回来。
- **文档与媒体现状**：实验性的“取消跟踪 Markdown/HTML/视频并忽略”的本地提交已按负责人要求丢弃。当前远端 `qianduan` 仍正常跟踪全部历史文档、对照页、报告、成片与素材；本轮只更新 `Agent.md`，不改 `.gitignore`，不执行 `git rm --cached`，不要删除本地仍需保留的文件内容。若以后要调整跟踪策略，须由负责人单独明确授权。
- **验证与推送闸门**：涉及代码的修改仍以 `node --test songbo-miniprogram/tests`（当前 11/11）为基线；文档修改后至少检查 `git diff --check`、`git diff --stat` 与 `git status --short --branch`。未获负责人明确推送确认前不执行 `git push`、`git push --force*`、reset、rebase 或任何远端历史改写；不得用强制推送掩盖误操作。

## 1. 项目框架与架构

### 1.1 总体范围

这是一个多资料共存的仓库，当前可运行主线只有五音交互小程序前端：

```text
微信开发者工具
  └─ songbo-miniprogram/（原生小程序，无框架、无 npm）
       ├─ app.js / app.json / app.wxss
       ├─ custom-tab-bar/（五入口自定义底栏）
       ├─ pages/<route>/（*.js / *.wxml / *.wxss / *.json）
       ├─ styles/（共享视觉：prototype / discovery / info / embedded-fonts）
       ├─ utils/（CommonJS 纯逻辑 + 状态控制器 + 本地持久化）
       ├─ assets/（原型图片、SVG、占位 mp3、字体子集）
       └─ tests/（node:test，vm/stub 模拟 wx；不上传）
  └─ 浏览器
       └─ 02_文档中心/04_设计与原型/前端与原型对比/index.html（静态对照页）
```

运行链路：

1. `app.js` 的 `App({ onLaunch })` 启动，读 `songbo_user`，并调用 `utils/prototype-persistence.js` 的 `hydrateApp(this)` 将本机设备/方案/偏好/进行中会话/最近会话恢复到 `globalData`。
2. `app.json` 注册 18 条页面路由；首页为 `pages/home/home`，自定义 tabBar 对应 `custom-tab-bar/`。
3. 每个页面为原生 `Page({...})`：`*.wxml` 渲染、`*.wxss` 样式、`*.js` 状态/事件；纯规则与数据在 `utils/prototype-*.js`。
4. **18 条活跃路由不调用 `utils/api.js`、不扫描蓝牙、不请求后端**。交互与状态全在本机：`wx.getStorageSync/setStorageSync`、`wx.createInnerAudioContext`、组件状态与临时文件/计时器。
5. 本地音频从 `utils/prototype-audio-config.js` 单点取源；播放器状态机在 `utils/prototype-listening.js`；视图控制器在 `pages/listening/listening.js`。
6. 非标准比例播放器通过 `utils/prototype-player-fit.js` 在 `onLoad/onResize` 计算内联 `transform: scale(...)`，标准竖屏不缩放。

### 1.2 活跃路由（`app.json` 18 条）

| 路由 | 页面职责 | 主要依赖 |
| --- | --- | --- |
| `pages/home/home` | 首页：主视觉、快捷目标、内容入口、今日推荐、知识卡、此刻想要 | `prototype-data`、`prototype-preview`、`prototype-store` |
| `pages/explore/explore` | 探索：按场景筛选、列表试听 | `prototype-discovery`、`prototype-catalog`、`prototype-store`、`prototype-preview` |
| `pages/nature/nature` | 自然：自然声入口、与颂钵一起听、本地试听 | `prototype-data`、`prototype-preview`、`prototype-store` |
| `pages/favorites/favorites` | 收藏：默认三条、增删、空态、本地持久化；只暂停被移除的当前曲目 | `prototype-store`、`prototype-preview` |
| `pages/profile/profile` | 我的：头图、本机统计概览、五音档案/收藏/设备/关于入口 | `prototype-profile`、`prototype-data`、`prototype-store`、`prototype-records` |
| `pages/records/records` | 体验记录/五音档案：样稿+本机记录、含演示基线徽章、趋势/模拟曲线、只向更早记录切换、读取失败可重试、本地不同步说明 | `prototype-records` |
| `pages/survey/survey` | 8 题问卷、Q1 原稿四方向图标、Q7 普通三档常规记账并继续、Q8 听感试听、时长/午休/常用自定义档、完成固定样稿、视口动态适配与演示边界 | `prototype-survey`、`prototype-device-plan`、`prototype-persistence`、`prototype-store`、`prototype-preview` |
| `pages/devices/devices` | 设备与数据：未连接/模拟连接/同意/同步或跳过；底部模拟声明可见 | `prototype-device-plan`、`prototype-persistence` |
| `pages/plan/plan` | 五音方案：固定宫音样稿与演示理由、三段指标、开场引导四选一（会带入聆听自动生效）、午休可听阶段口径 | `prototype-device-plan`、`prototype-persistence` |
| `pages/listening/listening` | 聆听播放器：状态机、计时、音频、开场引导自动触发与结束回切、换声/音量抽屉草稿确认、结束确认、fit；阶段行不可点击跳过 | `prototype-listening`、`prototype-audio-config`、`prototype-player-fit`、`prototype-persistence` |
| `pages/soundbowl/soundbowl` | 五音颂钵详情/曲库、试听、收藏、五音定制入口 | `prototype-discovery` |
| `pages/natural-sounds/natural-sounds` | 自然之声详情/曲库、试听、收藏、五音定制入口 | `prototype-discovery` |
| `pages/meditation/meditation` | 引导冥想详情/曲库、试听、收藏、五音定制入口 | `prototype-discovery` |
| `pages/search/search` | 声音库搜索：本地关键词、场景胶囊、最近聆听、结果/空态 | `prototype-discovery`、`prototype-store`、`prototype-preview` |
| `pages/emotion/emotion` | 五志场景选择，带出问卷 Q1 预选 | `prototype-discovery`、`prototype-survey` |
| `pages/about/about` | 关于钵语知心 | `prototype-discovery` |
| `pages/knowledge/knowledge` | 五音小知识 | `prototype-discovery` |
| `pages/review/review` | 体验复测：主观反馈、保存同意门禁、离线无体征样稿、不适反馈提示、本地演示说明 | `prototype-records`、`prototype-persistence` |

**保留但不在 `app.json` 的旧页面**：`pages/preferences`、`pages/player`、`pages/article`、`pages/experience`、`pages/splash`。它们与旧 `utils/api.js`、`records-store.js`、`catalog.js` 等可能残留旧联调逻辑，**不是当前五音原型实现**。`project.config.json.packOptions.ignore` 已排除旧页面、`tests`、字体原始 `.woff2` 和旧工具。除非任务明确要求旧链路，否则不要改回路由或重新打包它们。

### 1.3 模块职责与关键文件

| 文件/目录 | 职责与修改提示 |
| --- | --- |
| `songbo-miniprogram/app.json` | 生效路由、窗口样式、五入口自定义 tabBar 清单。新增页面先改这里，同时保证路由文件四件套齐全。 |
| `app.js` | 全局共享初始 `globalData`；只恢复 `songbo_user` 与调用 `hydrateApp`，保持薄。 |
| `app.wxss` | 仅全局基础色/字族/盒模型，顶层导入 `styles/embedded-fonts.wxss`。 |
| `styles/prototype.wxss` | 暖米/墨绿/铜棕 `.proto-*`、`.zx-*` 共享视觉基座。 |
| `styles/discovery.wxss`、`styles/info.wxss` | 发现/详情页面共享样式；改它们会波及多页，先看测试结构和引用。 |
| `styles/embedded-fonts.wxss` | **自动生成，勿手改**；6 个 `@font-face` 的 base64 WOFF2，来源 `tools/build-embedded-fonts.py`。 |
| `custom-tab-bar/index.{js,wxml,wxss,json}` | 五入口底栏、`syncSelected` 当前页同步、跳转 `switchTab`、中央自然圆钮。 |
| `utils/prototype-audio-config.js` | **音频单一事实来源**：`AUDIO_MANIFEST`（14 槽位）、`TRACK_AUDIO_SLOTS`（9 曲）、`LISTENING_SLOTS`（4 声音）、`srcFor/trackSrc/listeningSrc/previewSrc`，未知槽位回退 `gong`。替换音源只改这里或同名覆盖文件。 |
| `utils/prototype-data.js` | 首页/自然目录、`buildProfileStats`、首页/个人演示数据。 |
| `utils/prototype-catalog.js` | 统一曲目库、音源映射、收藏投影与有效 id 规范化。 |
| `utils/prototype-preview.js` | 单实例短试听控制器（试听/切换/4 秒上限/错误/隐藏或卸载清理）。 |
| `utils/prototype-discovery.js` | 发现页详情/搜索/五志/关于/知识等数据与本地筛选、收藏、试听控制。 |
| `utils/prototype-store.js` | 收藏/问卷草稿/最近聆听 storage 读写，有内存兜底；`FAVORITES_KEY`、`SURVEY_DRAFT_KEY`、`RECENT_KEY`。 |
| `utils/prototype-survey.js` | 8 题定义、Q1 方向、五志预选映射、时长/午休/自定义、草稿校验/恢复、完成卡与旧字段映射。 |
| `utils/prototype-device-plan.js` | 设备/同意/同步模拟、方案样稿、三段指标、连接/离线时长计算。 |
| `utils/prototype-listening.js` | **播放器状态机**：阶段、进度、暂停/恢复、循环、结束摘要、音量/引导/声音选项；由 Node 测试直接 VM 执行。 |
| `utils/prototype-player-fit.js` | `computePlayerFit(width,height)`：自然高约 `width×2.01`，仅当高度不足时缩小并水平居中，下限 scale 0.25；标准竖屏空样式。 |
| `pages/listening/listening.{js,wxml,wxss}` | 将状态机绑定到音频、计时器和视图；`onLoad/onResize` 写 `fitStyle`；三抽屉 `activeSheet` 草稿后点“完成”提交；`onHide/onUnload` 暂停/保存/清理；错误提示与重试。 |
| `utils/prototype-persistence.js` | 设备/方案/偏好/进行中会话/最近会话恢复与写入；`clearActiveSession()` 返回 remove 结果；写失败不抛穿页面。 |
| `utils/prototype-records.js` | 复测保存/读取、默认档案样稿、统计/趋势/回放视图模型；记录包含演示数据与真实保存条目。 |
| `utils/prototype-records.js` + `utils/records-store.js` | 前者是当前五音档案使用的本地记录模型；`records-store.js` 为旧联调/兼容代码，未在 18 条活跃路由直接 require，勿混用。 |
| `utils/prototype-profile.js` | 我的页概览：保存数、默认收藏数、最近方案与演示基线 `buildProfileStats`。 |
| `songbo-miniprogram/tests/` | 11 个 `*.test.js`；`prototype-listening` 覆盖状态机抽屉/音源/错误；`prototype-resilience` 覆盖音频/存储故障注入、内嵌字体边界、28 设备 fit 边界；其余覆盖 shell/survey/discovery/local-data/records/legacy 等。 |
| `tools/build-embedded-fonts.py` | 读取 `assets/fonts/*.woff2`，校验 `wOF2` 头，生成 `styles/embedded-fonts.wxss`。 |
| `backend_heart/backend/` | 可选 FastAPI 后端（旧链路/记录/报告/硬件网关），当前五音前端不调用。后端启动见 README 与 `backend_heart/backend/README.md`。 |
| `02_文档中心/04_设计与原型/前端与原型对比/` | 本次新增静态对照页、说明、清单、截图与静帧 MP4；非运行时依赖。 |

### 1.4 本地状态与数据键

所有键都在当前设备/当前微信用户本地，换设备/清缓存即丢失；**没有账号云同步**。

| storage key | 写入/读取方 | 含义 |
| --- | --- | --- |
| `songbo_prototype_devices_v1` | `prototype-persistence.saveDevices/readDevices` | 模拟设备：`connected/simulated/consent/synced/skipped/battery/dataMode`，`heartRate` 始终 false |
| `songbo_prototype_plan_v1` | persistence | 本地演示方案（`guideId`、时长字段、连接状态等） |
| `songbo_prototype_preferences_v1` | persistence | 问卷/目标/时长/情绪偏好兼容字段 |
| `songbo_prototype_active_session_v1` | persistence + listening | 进行中聆听快照，冷启动恢复，结束清除 |
| `songbo_prototype_last_session_v1` | persistence + listening | 最近完成会话摘要，review/records 使用 |
| `songbo_prototype_favorites_v1` | `prototype-store.js` | 收藏 id 数组；空数组是有效状态，缺省才回退默认收藏 |
| `songbo_prototype_survey_v1` | `prototype-store.js` | 问卷草稿（`_draft` 保存/恢复） |
| `songbo_prototype_recent_v1` | `prototype-store.js` | 最近聆听 id（上限 6） |
| `songbo_prototype_reviews_v1` | `prototype-records.js` | 本地保存的复测记录 |
| `songbo_user` | `app.js` | 旧通用用户对象；五音流程不依赖真实登录 |

旧的 `songbo_api_base_url`、`songbo_auth_token`、`songbo_legacy_records_*`、`songbo_saved_records` 等只属于旧联调/旧页面，不在当前五音流程中。排查时不要在 Console 误改这些旧键来修五音问题。

### 1.5 字体、媒体与包体约束

- **字体**：仅 6 个 OFL 子集：Noto Serif SC、Noto Sans SC、Tinos、Arimo、Noto Sans Symbols（⌕）、Noto Sans Symbols 2（❧）。运行样式必须用内嵌 data URI；不得改回远程字体或系统衬线族。新增文案可能出现子集缺字；替换 WOFF2 子集后重跑 `python tools/build-embedded-fonts.py`。
- **音频**：目前 `assets/audio/*.mp3` 共 14 个短占位（5–12 秒的量级，`bowl-gong.mp3` 为 12 秒循环）。不是正式音频。`pages/survey` 的 Q8 试听 4 秒上限；`listening` 的状态机/计时与音频循环是两套节奏，不要声称界面 10 分钟等于音频有 10 分钟。
- **图片**：多数页面头图/标题切片来自 `.fig` 的 `assets/prototype/original/`。包体 2 MiB 限制下图片经过 JPEG q68 优化；原图备份在工作区 `_build_assets/image-backup/`（不在仓库），勿随意重新塞入大原图。
- **包体**：`project.config.json` 的 `packOptions.ignore` 当前 90 条左右，排除 tests、旧页面、旧 utils、原始字体等。按忽略规则估算约 170 文件 / 1.99 MB（≈1.90 MiB）；实际打包以开发者工具为准，本轮未上传。

### 1.6 产品/验收边界（必须保留）

- 当前是原型样稿演示：固定「宫音《归心》」、固定匹配理由、固定引导推荐；不是正式推荐算法。
- 手环连接/BPM/电量/同步状态全为本地模拟；没有权限申请、蓝牙扫描、真实 PPG 数据。
- 档案/我的含默认演示基数：例如累计 13 次、本周 3 次、126 分钟、默认 3 条收藏，再加入本机保存数据；页面含「模拟数据」或阅读者应据实说明。
- **Q7 按普通原型选项处理**：当前实现保留原型三档，任一回答保存后常规进入下一题，不再有额外安全停止页；不能把它描述为产品化医疗分流或临床筛查。午休下游建档/复测仍未实现，只按可听阶段计时并在方案说明写清。
- 常驻演示标识可见：不要把当前页面的“已修复/复核通过”理解为正式产品上线；全部正式能力缺口见第 7 节与复核报告。
- 所有测试/长跑均在微信开发者工具模拟器，不代表实体机、实体手环、蓝牙路由/来电打断或医疗精度。

## 2. AOCI 索引：如何读、如何用、当前是否可靠

### 2.1 仓库中有什么

- **工具已随仓库分发**：`tools/aoci/aoci.exe`（AOCI-CODE `0.2.6`，Windows x64，35,287,552 B，SHA-256 `2EDEBD7EBB52C68BFFB2658EB193C041F0C2F1E7D59390A8DB5A336C516AE7B1`）；同目录含上游 `README.zh-CN.md`、`CHANGELOG.md`、`LICENSE`、`NOTICE`、`PATENTS`、`TRADEMARKS`。它只是可选治理/认知工具，不参与小程序启动、测试或上传包。
- `aoci.txt`：Root manifest（`cognition-volumes/v1`，zh-CN，项目 `aoci-frontend-index`），声明 `aoci.meta.txt`（标签字典与 FRAS v2 规则）和 `aoci.code.txt`（文件级 F/R/A/S 条目）两个卷。
- `.aoci/config.json`、`baseline.json`、`fingerprints.json`、`ledger.jsonl` 等治理/证据；`AGENTS.md` 的 `<!-- aoci:begin -->` 区块是宿主注入的运行合同。
- 受管范围：主要由 `songbo-miniprogram/` 的页面、共享样式、utils、tests，以及本轮纳入的根 `Agent.md` 与 `tools/build-embedded-fonts.py` 等当前实际受管对象组成；项目规则明确排除 `tools/aoci`、`songbo-miniprogram/assets`、`backend_heart`、`04_历史版本与原型`、`01_需求与报告模板`、`02_文档中心`、`03_硬件资料`、`05_素材与采集数据` 和根 `README.md`/`AGENTS.md`/旧运行指南/git 配置。精确规则看 `.aoci/config.json`，不要凭本文件猜。
- 本轮先执行 `aoci scope rule add exclude-vendored-aoci-tool --action exclude --pattern tools/aoci --pattern-kind directory` 再 `aoci scope activate --json`，工具目录不进入认知条目；许可/说明仍随目录保留。

### 2.2 当前治理状态

- 2026-12-26 本轮在全部受管源码/测试/文档稳定后调用 `aoci_maintain`，按当前机器签发的批次逐批提交 `aoci_update_entry` 完成语义维护，并执行 `verify`/`check`/`index agent guide` 收口。**当前索引覆盖与对齐状态以 `.aoci/ledger.jsonl` 最新事件和命令实测为准**；最终结果写入 `02_文档中心/05_项目报告/全面复核与迭代修复报告-20261226.md` 第 6 节与工作区 `_build_assets/aoci-final-status.txt`。
- 工具不自动生成语义：条目必须来自模型对真实源码/证据的理解；不要手改 `aoci.code.txt`、`baseline.json` 或伪造 receipt/attestation。若后续再改受管对象（包括 `Agent.md`），当前对齐结果会失效，应重新 `aoci_maintain`。

### 2.3 正确使用顺序（CLI / MCP）

1. **会话新开始/上下文压缩恢复**：重新读 `AGENTS.md` 注入的 AOCI 合同；若当前上下文已丢失完整认知，按规则先 `aoci_rules` 再用新 `refresh_event_id` 带 `refresh_reasons=["context_compaction"]` 发起完整 `aoci_overview`，逐块跟随 `next_cursor` 到 `completed=true`，确认交付并提交一次 `model-cognition-attestation/v1`。不要用旧 handoff/旧索引摘要替代。
2. **日常只读核对（CLI）**：
   ```powershell
   $Repo = 'D:\projects\Agent_test\trae\songbo_proj_rebuild\草稿箱\songbo-qianduan'
   $Aoci = Join-Path $Repo 'tools\aoci\aoci.exe'
   & $Aoci --version
   & $Aoci --repo $Repo verify
   & $Aoci --repo $Repo check
   & $Aoci --repo $Repo index agent guide --agent codex --json
   ```
   `--agent` 名按当前 Guide/`capabilities` 支持值调整；`verify` 退出码为 0 不等于对齐，必须看 `check` 的 `aligned/status/remaining` 与 Guide 的下一停点。
3. **需要更新索引**：仅在所有受管对象达到最终稳定状态后，通过宿主 MCP（或 `aoci.exe mcp --repo $Repo`）调用 `aoci_maintain`；若返回 `candidates`，先读当前 Header/证据再按 `aoci_update_entry` 的完整批次提交，禁止只截一部分/用模板/只按文件名推导。遇到 CAS、冲突、审批、安全信号或 `repair_required+findings` 时按工具回包修复命中项或停下，不绕过治理。
4. **需要 MCP 时**：`aoci.exe mcp --repo $Repo` 是 stdio JSON-RPC 服务；本轮使用的轻量客户端是工作区 `_build_assets/aoci_mcp.py`（`call <tool> @args.json --out result.json`）。注意 overview 的 `next_cursor` 绑定同一 MCP 会话，换进程后 cursor 会失效，需在同一会话内逐块取完或按 `restart_required` 重新开始。
5. **索引只是认知辅助**：分析/修改行为以 `songbo-miniprogram/` 真实源码、测试、本轮复核报告为准；发现索引过期应记录并维护，不可把旧条目当行为证据。

## 3. 正确启动、构建与验证

### 3.1 最小启动（五音前端）

```powershell
$Repo = 'D:\projects\Agent_test\trae\songbo_proj_rebuild\草稿箱\songbo-qianduan'
Set-Location $Repo
# 无需 npm install；无需启动后端
```

1. 微信开发者工具 → 导入 `Join-Path $Repo 'songbo-miniprogram'`（该目录含 `project.config.json`）。
2. 若提示 AppID 无权限，换自己测试 AppID；当前演示 AppID 是 `wx8e985c32c4249e4d`。
3. 点击“编译”。推荐机型 `iPhone 12/13 (Pro)`（逻辑 390×844；本机工具原始截图 355×769）。
4. 完整演示：首页「五音定制 · 开始匹配」卡片 → 问卷 8 题（Q7 三档均保存并常规进入下一题）→ 时长 → 完成样稿 → 查看方案 → 设备（模拟连接+同意或暂不连接）→ 聆听（基线/声浴自动开场引导→回切颂钵/收尾）→ 结束确认 → 复测（已连接默认需勾选同意；离线默认保存）→ 保存/跳过 → 档案/我的。也可从「此刻想要」先选五志再进问卷，或直接用快捷目标带入 Q1。
5. 清本地演示状态：正常开发者在 Console 执行 `wx.clearStorageSync()` 后**重新编译**；若只清 storage 但同一运行实例还保留 `getApp().globalData.activePrototypeSession/lastPrototypeSession/surveyPreset`，新流程可能恢复旧会话（自动化测试脚本必须同时清 `globalData` 的 active/last session、preset、plan/devices/session；正常用户清缓存/重启小程序会重置）。不要在看真实用户数据时执行。

### 3.2 常用验证命令

```powershell
Set-Location $Repo
node --version                         # 实测 v26.14.0
node --test songbo-miniprogram/tests   # 2026-12-26: 11/11 pass

# 仅重建字体内嵌（改字体源文件后；只会重打包现有 WOFF2，不会自动裁字形子集）
python tools/build-embedded-fonts.py

# 全部前端 JS 语法检查（可选，PowerShell）
Get-ChildItem "$Repo\songbo-miniprogram" -Recurse -Filter *.js | Where-Object { $_.FullName -notmatch '\\assets\\' } | ForEach-Object { node --check $_.FullName; if ($LASTEXITCODE -ne 0) { throw "syntax fail: $($_.FullName)" } }
```

若需在开发者工具中检查交互，可按 `wechatide_status` 确认连接后使用 `wechatide_tools`/`wechatide_call` 查工具 Schema，再逐动作验证与截图；不要只发动作不读结果。本轮已用该方式跑通主流程与 Q7/午休/搜索/详情补测（脚本见工作区 `_build_assets/audit-flow.mjs`、`audit-secondary.mjs`）；长测（18 分钟真实等待）和 28 机型全量枚举本轮未重跑，历史证据在 `_acceptance_evidence/run-20261226/`，发布前应在最终提交重跑。

### 3.3 静态对照页

```powershell
Start-Process (Join-Path $Repo '02_文档中心\04_设计与原型\前端与原型对比\index.html')
```

可直接 file:// 打开或本地 `python -m http.server`。页面现包含 **32 组对照、覆盖全部 18/18 条生效路由**、7 个分组筛选、截图放大、音量草稿/确认、引导自动切换等交互小演示、20.9 秒静帧合成短片（历史对照资源）。不要将静态短片称为“交互录屏”或把 `.fig` 参考图称为“组件库资料”。本地组件库复用核查结论是未使用，详见复核报告第 2 节。

### 3.4 可选后端/硬件

五音前端不需要。仅在旧链路或验收后端时：

```powershell
$Backend = Join-Path $Repo 'backend_heart\backend'
Set-Location $Backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
# 可选：-r requirements-mysql.txt / -r requirements-hardware.txt
.\scripts\run.ps1 -Task test
.\scripts\run.ps1 -Task dev -Port 8005
```

没有 `.venv`/`mamba` 时 `run.ps1` 会退出并提示；没有本机密码文件时不要假设 MySQL 已配置。当前交付未复测后端，历史上后端有失败项；任何后端测试结论须自己运行并记录。

## 4. 复现、定位与排障流程

推荐顺序：**路由 → 页面 → 纯逻辑 utils → Node 测试 → 模拟器实测 →（必要时）AOCI 维护**。

1. **确认问题属于哪条产品线**：五音交互路由（`app.json` 18 条） vs 旧页面/后端/硬件。先在 `app.json` 查路由；若页面不在其中，不要按当前产品功能修。
2. **读页面三件套 + 入口**：`pages/<name>/<name>.{js,wxml,wxss,json}`，看 `onLoad/onShow/onHide/onUnload`、`setData`、事件 `dataset` 与 `bindtap`；共享文案/规则通常在 `utils/prototype-*.js`，不要只改 WXML 硬编码副本。
3. **AOCI 辅助定位**：按第 2 节先读相关条目 F/R/A/S 作为索引，打开它列的 R 相关文件；注意索引滞后，以源码为准。
4. **优先用 Node 单测复现纯逻辑**：例：
   ```powershell
   Set-Location $Repo
   node --test songbo-miniprogram/tests/prototype-listening.test.js
   node --test songbo-miniprogram/tests/prototype-resilience.test.js
   node --test songbo-miniprogram/tests/prototype-survey.test.js
   ```
   测试环境 `vm`/stub 的 `wx` 与 require 映射必须覆盖新依赖；加新 utils 时同步测试 VM 映射（见历史报告本轮曾补 `prototype-audio-config`/fit 依赖）。
5. **模拟器复现 UI/音频**：开发者工具重编译 → 选推荐机型或目标机型 → 清 storage 复现冷启动 → 进入具体路由。截图取证时注意原始截图是 355×769 JPEG（可能带 `.png` 后缀），报告里标注工具、时间、逻辑尺寸与状态定位方式。用页面方法直接改状态只作界面取证，不当作真实交互验收。
6. **音频/计时问题先分清三层**：`pages/listening/listening.js` 绑定层、`utils/prototype-listening.js` 状态机、`utils/prototype-audio-config.js` 源映射；检查 `_audioError`、`_playing`、`running`、`paused`、`currentTime`、`activeSession`/`lastSession`。占位 mp3 循环回绕是正常预期，不是计时器 bug。
7. **多比例布局问题**：核对设备逻辑 `windowWidth/windowHeight`（Windows 桌面 chrome 会让 windowHeight < screenHeight）；用 `computePlayerFit` 行为与 `tests/prototype-resilience.test.js` 边界；不要仅凭“看起来能点”判定，不改变标准竖屏 1:1 是硬约束。
8. **存储/异常路径**：所有 persistence 写入应返回 boolean/失败可感知；`clearActiveSession` 返回结果；review 保存失败留在当前页并可重试；故障注入测试覆盖这些约定，不要破坏返回契约。
9. **收尾验证**：至少跑全量 `node --test songbo-miniprogram/tests`；改样式/字体/音频/包体还要重新编译、检查截图/媒体与包体估算；将结果、失败项和限制写进交付说明，**不写未运行的结果**。若改变受 AOCI 管理文件且工具可用，再按 Guide 做 `aoci_maintain` 并核对结果；不要手改。

### 常见症状速查

| 症状 | 先查 |
| --- | --- |
| 首页某模块没数据/空态 | `utils/prototype-data.js` / `prototype-discovery.js` / `prototype-catalog.js`；storage 是否被上次测试写脏（`wx.clearStorageSync()`） |
| 试听没声/换曲无效 | `prototype-audio-config.js` 槽位→文件是否在 `assets/audio/`；`prototype-preview.js` 当前 preview id；设备/开发者工具静音；占位为短循环 |
| 弹窗/抽屉点击无响应 | `pages/listening/listening.wxml` 的 `bindtap/catchtap`、`data-id`、`activeSheet`、`selectSheetOption/completeSheet`；遮罩 `closeSheet` |
| 播放器下按钮截断 | `fitStyle` 是否写入根节点；`onResize` 是否触发；该机型是否自然高不足；`tests/prototype-resilience` fit 用例 |
| 本地记录显示 13 次/126 分钟 | 默认演示样稿 + 本机保存叠加，不是 bug；`prototype-records.js`/`prototype-profile.js` |
| 字体发虚/缺字 | 当前是否加载内嵌 WXSS；新增文案是否超子集，重跑 `build-embedded-fonts.py` 后重编译 |
| 页面 manifest / 打包超限 | 新资源是否已在 `packOptions.ignore` 或替换同名文件；勿提交原字体源或大原图 |
| 对照页坏图/视频不能播 | 保持 `index.html` 与 `assets/` 目录相对位置；检查文件真实扩展名/编码；用 Edge/Chrome |
| AOCI 查不到新文件或显示过期 | 本轮终态为 138 条 Entry/治理对齐；若之后又改过受管对象（含本手册），旧对齐自动失效，需按实时 Guide 重新 `aoci_maintain/aoci_update_entry`，不能手改 `aoci.code.txt` |

## 5. 后续开发操作指引

### 5.1 新增/调整页面内容

1. 在 `app.json` 确认路由与 tabBar；新页面四件套：`*.js`、`*.wxml`、`*.wxss`、`*.json`。
2. 复用 `styles/prototype.wxss` 的 `.proto-*` 与既有色板/字族，不再引入新字族或远程资源。
3. 文案/数据优先放 `utils/prototype-*.js`，UI 从 data 绑定；不要在多个页面复制同一套目录。
4. 维持纯本地边界：不调用 `utils/api.js`、不请求后端/硬件；若要接后端，先做接口与失败/降级/隐私评审，另开任务，不在原型路由偷偷接入。
5. 更新或新增 `tests/prototype-*.test.js` 的结构/数据/路由断言并跑全套；改共享样式后在开发者工具重编译并截图检查关键页面。

### 5.2 替换音频

- 仅替换素材：将正式 mp3 覆盖 `songbo-miniprogram/assets/audio/` 同名文件（先在独立分支/备份）；跑测试/模拟器检查。
- 改路径/加槽位：只改 `utils/prototype-audio-config.js` 的 `AUDIO_MANIFEST`、`TRACK_AUDIO_SLOTS`、`LISTENING_SLOTS` 及回退逻辑；页面状态机无需写死路径。替换后核对 docs 中“占位音频”表述，不能继续称正式音频已完成，除非实际替换且验证。

### 5.3 改字体/文案

- 新文案先用现有子集检查是否缺字；缺字：获取同族 OFL 源字体→生成/替换 `assets/fonts/<Font>-Regular-subset.woff2`→保留/更新 `LICENSES.txt`→`python tools/build-embedded-fonts.py`→开发者工具重编译→检查包体与页面截图。
- 不要再让活跃 WXSS 引入 `@font-face` 外链或系统字体族；修改共享字体样式时运行 `prototype-resilience.test.js` 的字体断言。

### 5.4 改播放器/布局

- 修改 `prototype-listening.js` 状态函数后同步 `prototype-listening.test.js`；修改 `listening.js/wxml/wxss` 后至少跑 `prototype-listening`、`prototype-resilience`。
- 保持标准竖屏原型 1:1；仅在 `height < width×2.01` 时启用 fit；检查 `onLoad/onResize` 与根节点 `style="{{fitStyle}}"`；新的固定定位抽屉/弹窗也必须考虑缩放根容器。
- 不要恢复已被替代的 `listening-volume.png` 旧滑杆式音量 UI；当前体积/抽屉是四档选项 + 完成提交。
- 真机布局仍需实测，不把 28 个开发者工具模拟器结果表述为实体机结论。

### 5.5 文档与对照页维护

- 新增/替换截图：保持 `assets/actual/<id>.webp`、`assets/prototype/<id>.webp` 对应；更新 `index.html` 的 `CASES`、`manifest.json`、`说明.md`、报告中的数量与结论。
- 本轮复核后的基线：32 组/18 路由；截图来自 2026-12-26 12:08–12:14 修复后工作树；重截/改文案后应同步重生成 WebP/manifest/视频并重跑 `_build_assets/qa_comparison_v2.mjs` 与报告数字，旧 `15 组` 说明仅属于上一轮。
- 对照页每一条差异说明应对应当前源码/截图；状态参数变、文案待核/已定稿、音频替换、路由数量变化时必须同步。
- 组件资料如果后续由用户提供：将其放在仓库合适位置并在对照页/说明/README 引用，逐项标注已核对/仍缺项，不能预先声称通过。
- 报告更新保持证据可复核：保留旧原始 JSON/日志，不篡改结果；分析脚本口径修正需显式记录（本轮 18 分钟长跑已有此类说明）。

## 6. 关键约束与红线

1. **不虚构功能**：本地模拟 ≠ 真实硬件；固定样稿 ≠ 推荐算法；占位短音频 ≠ 正式音源；模拟心率/演示统计 ≠ 医疗或真实用户数据；静态 `.fig` ≠ 可交互产品/组件规范。
2. **不虚构测试**：只写实际运行过的命令/结果，标明环境/日期；引用历史验收证据时说明未重跑。
3. **保持纯本地**：当前五音路由不引入 `wx.request`/后端/蓝牙/登录；若做真实接入，单独设计、评审、测试并更新文档。
4. **不改旧历史与原型去“对齐”**：`04_历史版本与原型/` 只读参考；当前代码在 `songbo-miniprogram/`。
5. **不改生成物手写副本**：`styles/embedded-fonts.wxss` 由脚本生成；`aoci.code.txt` 等由 AOCI 治理流程生成，不用手写替代。
6. **不覆盖用户/他人在制改动且严守分支付属**：提交前 `git status`/diff 检查；只允许在负责人授权的 `qianduan` 上工作，不提交/推送 `main`，未经明确确认不执行 push、reset、rebase 或 force push。
7. **隐私与权限**：不向外部发送代码/用户数据；不伪造硬件授权或真实健康记录；文档中的 AppID/路径按实际核对，不复制别机密钥。
8. **AOCI 真实状态**：工具已随仓库提供，可用 `tools/aoci/aoci.exe` 做 verify/check/Guide/正式维护；不得手改 `aoci.code.txt`/baseline 或伪称对齐。若后续再改受管对象，需重新 `aoci_maintain` 按实时 Guide 收口。
9. **包体与字体约束**：任何新增大图/完整字体/额外音频都会挤占 2 MiB 主包估算余量（当前约 107 KB 余量，基于主包 1.90 MiB）；先核对，不以删除测试为代价规避。

## 7. 当前未完成项与已知问题（交接清单）

- [ ] 产品/算法：正式五音匹配算法、匹配理由规则、Q7 产品化分流规则、午休下游建档/复测；现阶段均为固定样稿或简化流程，当前 Q7 按普通原型选项实现，不是完整临床筛查。
- [ ] 真实接入：蓝牙/模拟之外的设备、账号登录、云端档案、跨设备同步、真实音频/CDN、后端接口与硬件数据。
- [ ] 音频替换：14 个占位 mp3 需正式版权音源；三个开场引导共用示例字幕/占位音、非真人录音；真机扬声器/蓝牙路由/中断场景未验证。
- [ ] 真机验收：上一轮 28 个模拟器机型和 18 分钟长跑已有历史证据；**本轮只跑模拟器短流程与 Node 测试，未重跑 28/18 分钟，也未做实体手机/手环/实际网络**。
- [ ] 视觉底图：首页/详情/聆听/复测等烘焙旧标题/手机框的头图仍需设计给干净底图；tabBar 选中态实心图标、列表箭头语义、我的首屏基线可见性为后续 P2。
- [ ] 字体/字体子集：本轮新增中文文案未重建内嵌子集，需在发布前确认字形覆盖并重建/真机核对，防系统回退字体不一致。
- [ ] 组件资料：用户独立组件规范/组件库资料未提供；补充后重新核对组件一致性。本地组件仓库未使用，值得借鉴清单见复核报告（Drawer Slide、Button Press Scale、Button Loading States、Equalizer Bars、Badge Pulse、Breathing Glow）。
- [x] AOCI：二进制随仓库（`tools/aoci/aoci.exe` 0.2.6），已将 `tools/aoci` 排除受管并完成本轮索引维护/对齐核验；最终状态见复核报告第 6 节与工作区 `aoci-final-status.txt`。
- [x] 本轮全面复核：32 组对照覆盖全部 18/18 路由 + 3 个交互小演示 + 修复后 20.9s 静帧短片 + 复核报告；Node 11/11、模拟器主流程/补测、Edge 页面 QA 通过，证据见 `02_文档中心/05_项目报告/全面复核与迭代修复报告-20261226.md`、工作区 `_build_assets/`。

## 8. 接手完成检查表

- [ ] 先读本文件顶部事实卡、`README.md`、相关小 README、必要 `02_文档中心` 文档；确认当前分支/未提交改动。
- [ ] 若使用 AOCI，按第 2 节先读 `AGENTS.md` 合同；上下文压缩后按合同重载并认证；工具在 `tools/aoci/aoci.exe`，改完受管对象后重新维护并核验，不声称免维护对齐。
- [ ] 用 `node --test songbo-miniprogram/tests` 建立当前基线；涉及 UI/媒体时先编译、清 storage/复现路径再改。
- [ ] 改动遵循第 6 节红线；同步更新测试、README/报告/对照页和证据（仅真实运行结果）。
- [ ] 最终报告 changes、tests、未测范围、AOCI 状态与残留问题；未经要求不 commit/push。
