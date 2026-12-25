# 「钵语知心 · 五音交互版」前端原型迭代执行方案

> 范围：仅在指定前端工作区的 `songbo-miniprogram/` 做原生微信小程序的纯前端视觉与本地演示数据迭代；不接真实硬件、不调用后端、不改 `backend_heart/`。本文件是 Batch 0（准备与基线）交付，后续批次逐批补充记录。

## 1. 已完成：连接、权限与基线

| 项目 | 实测结果 |
| --- | --- |
| SSH | `ssh -T git@github.com` 认证为 `Vclown0309`；GitHub 正常的无 shell 提示使命令退出码为 1，但认证成功。 |
| 仓库权限 | `gh api repos/3303724424/songbo`：`pull=true`、`push=true`、`triage=true`、`admin=false`，可作为协作者推送分支。 |
| 写入探测 | `git push --dry-run origin origin/qianduan:refs/heads/chore/write-access-probe-do-not-keep` 成功；未实际创建远端分支。 |
| 远端基线 | `origin/qianduan = bbc0f09669a88283044d6631c77cb593dbebc8f1`（`baogao`）。 |
| 本地稳定分支 | `qianduan` 跟踪 `origin/qianduan`。Batch 0–6 均已完成实现、测试/模拟器验收并经 fetch+merge+普通 push 送达远端；Batch 6 以 `ae5d977` 合入。Batch 7（全站本地数据闭环）在 `feat/mvp-07-local-data` 完成验证并随本次收尾合入，当前分支以本地 `qianduan` 与远端核对结果为准。 |
| 主工作区 | `D:\projects\Agent_test\trae\songbo_proj_rebuild\草稿箱\songbo-qianduan` 当前检出 `qianduan`，工作树干净。只用于基线同步与最终集成，不在其上直接做功能开发。 |
| 本地提交身份 | 仅在本仓库设置 `Vclown0309 <126952147+Vclown0309@users.noreply.github.com>`。 |

远端与本地都必须保持：`origin/qianduan` 是发布基线；开发只在 `feat/mvp-*` 等分支；只有稳定验证通过后才合入本地 `qianduan`，push 前必须重新 fetch、必要时合并 `origin/qianduan` 并解决冲突，只做普通非强制 push。

### 已归档的旧导入态

开工前，目标目录已有一个与远端无共同祖先的本地导入历史（`main`/旧 `feat/*` 都在 `8cced63`，仅包含 AOCI 提交）。处理方式：

- 标签保留原导入基线：`baseline/frontend-import-20261225`、`aoci/frontend-index-v1`。
- 旧分支改名为 `archive/imported-*`（`archive/imported-main-8cced63` 及 6 个旧功能分支），旧 worktree（目录名与当前任务名相同）均为干净状态后移除，未丢失未提交改动。
- 旧 AOCI 提交按内容重放到 `origin/qianduan` 上（新提交 `2af200f`），再 fast-forward 到本地 `qianduan`；因此当前所有新开发分支都同时具备远端基线代码和仓库根 AOCI 认知资产。
- 旧 `chore/aoci-frontend-index` 分支保留为已合并的审计引用，不再占用 worktree。

## 2. 工作区目录与“转换后的文件”核对

目标工作区顶层（631 个受版本控制文件）：

| 路径 | 用途 | 本轮是否改动 |
| --- | --- | --- |
| `songbo-miniprogram/` | 原生微信小程序（12 个旧页面、自定义 tabBar、utils、测试、静态素材），实际开发对象。 | 开发批次按范围修改；Batch 0 未改。 |
| `backend_heart/` | FastAPI 后端、音频与硬件网关。 | 不改、不启动。 |
| `01_需求与报告模板/`、`02_文档中心/`、`03_硬件资料/`、`04_历史版本与原型/`、`05_素材与采集数据/` | 原始需求、报告、老原型、硬件资料、采集素材。 | 只读参照；AOCI 范围外。 |
| `AGENTS.md`、`aoci*.txt`、`.aoci/`、`.gitattributes` | AOCI 认知层及治理配置。 | 仅在 AOCI 维护阶段由集成负责人改动。 |
| `.worktrees/`（本地排除，不入 Git） | 每个任务的独立检出目录。 | 新建见 §5。 |
| `README.md`、`项目运行指南-Windows.md` | 原项目说明，含旧路径与真实后端/硬件运行方式。 | 保留，不作为本阶段执行契约。 |

### 原型依据

- OpenPencil MCP 已连接，活动文档：`tab-6479ad-2`（`C:\Users\c3_205\Downloads\钵语知心 · 32 屏高保真设计｜双字体版 (1).fig`），活动页 **`26:322`「钵语知心 · 五音交互版」**，3273 个节点、56 个顶层画框（含状态与弹层）。同文档的「双字体版」「交互体验」为历史页，不作本轮依据；设计稿只读。
- 工作区内的 `01_需求与报告模板/钵语知心 · 32 屏高保真设计｜双字体版 (1).fig` 是同一设计文件的仓库副本。
- `04_历史版本与原型/prototype/`（Vue 旧原型 v0）、`02_文档中心/04_设计与原型/原型界面.html` 都是旧交互参考，**不替代**当前 OpenPencil 页面的文案与视觉。
- OpenPencil 的变量导出只得到极少数控件状态间距，不能当作完整 design tokens；颜色、字体、圆角、间距需从节点属性/导出图读取并沉淀到 `styles/prototype.wxss`。

### “转换后的文件”核对结论与待确认项

目标目录内没有发现名称含“转换/convert/converted”的目录或文件，也没有已转换的代码/图层 JSON 入库。发现的候选关系如下：

| 候选位置 | 内容 | 与目标工作区关系 / 处理 |
| --- | --- | --- |
| `D:\projects\Agent_test\trae\songbo\`（同一仓库的另一检出）分支 `feat/frontend-mvp-prototype` | `ee3ba3e feat(frontend): deliver five-tab prototype shell batch 01`；工作树另有未提交的 Batch 2 问卷改造、`utils/prototype-*.js`、`tests/prototype-*.test.js`、`assets/prototype/`、`docs/prototype/`。 | **不属于指定目标工作区**，本轮只读核对，未复制、未合并、未修改。它看起来是此前在另一目录产出的原型转换实现，但是否要迁移/ cherry-pick/ 仅作参考，需你确认。 |
| `Downloads\songbo-qianduan` | 远端分支的普通导出副本，无 `.git` 与原型转换实现。 | 不作开发工作区。 |
| OpenPencil 文档及设计源 `.fig` | 当前页面为设计事实来源；转换出的位图素材需要按 Batch 派生并语义命名。 | 由各批次从设计只读导出到 `songbo-miniprogram/assets/prototype/`，不提交整份图层 JSON。 |
| `草稿箱\交付包_V3.1\` | 规则/资产工作台 HTML、表格 JSON、音频样例。 | 作为领域内容参考，不直接并入小程序包；是否用于固定样稿需确认。 |

**C0-1 已确认并执行（用户 2026-12-25：「旧原型转换成果能用则迁」）**：保留目标已验收的 Batch 1 五入口壳层，不整包覆盖；迁入旧 `trae\songbo` 的可用 Batch 2 问卷实现、`prototype-survey.js`、测试、survey 素材与 `.zx-*` 共享样式，并完成与目标 Batch 1 的兼容适配；旧 Batch 1 页面代码/整套素材未迁入（目标实现已官方模拟器验收且正式结果一致），旧 `PENDING_COPY` 仍作为参考，不替代目标台账。

## 3. AOCI 索引：范围、产物、结果与用法

索引在 `2af200f` 中随本地 `qianduan` 提供，生成位置为仓库根：

- 总入口 `aoci.txt`（Volumes v1 清单）；`aoci.meta.txt`（标签字典/Meta）；`aoci.code.txt`（67 条 Code Entry，约 8.3K token 粗估）。
- `.aoci/config.json`、`.aoci/baseline.json`（治理配置与基线指纹）；受管运行资产 `.aoci/fingerprints.json`、`.aoci/ledger.jsonl`、`.aoci/verify_history/` 本地忽略。
- `AGENTS.md` 的 AOCI 运行区块与 `.gitattributes`。

**范围（已写入 managed scope）**：

- 纳入：`songbo-miniprogram/` 的全部语义源码与配置（`app.*`、`project.config.json`、`sitemap.json`、`custom-tab-bar/**`、`pages/**` 的 js/json/wxml/wxss、`utils/**`），以及 `songbo-miniprogram/tests/**`。
- 排除：`songbo-miniprogram/assets/**` 静态图片/SVG/WAV；`backend_heart/`；`01_需求与报告模板/`、`02_文档中心/`、`03_硬件资料/`、`04_历史版本与原型/`、`05_素材与采集数据/`；根说明文件与 AOCI 自身资产。未修改任何无关业务代码。

**验证结果（2026-12-25）**：

- `aoci status`：67 条 Entry / 70 个基线文件 / 治理已对齐 / report 待办 0。
- `aoci verify`：Volumes v1 结构有效，`E` 规模不符 0/67。
- 通过 `aoci.exe mcp --repo <仓库>` 实测查询：`aoci_search(keyword="播放器", scope="code")` 返回 7 条；`aoci_get_entries(paths=["songbo-miniprogram/pages/player/player.js"], volume_id="code")` 返回对应 1 条。

**用法**：

```powershell
$aoci = 'C:\Users\c3_205\Tools\aoci\aoci.exe'
& $aoci status --repo 'D:\projects\Agent_test\trae\songbo_proj_rebuild\草稿箱\songbo-qianduan'
& $aoci verify --repo 'D:\projects\Agent_test\trae\songbo_proj_rebuild\草稿箱\songbo-qianduan'
& $aoci mcp --repo 'D:\projects\Agent_test\trae\songbo_proj_rebuild\草稿箱\songbo-qianduan'  # stdio MCP
```

MCP 查询工具：`aoci_search(keyword, scope="code")`、`aoci_get_entries(paths=[...], volume_id="code")`；写回只能走 `aoci_maintain` → `aoci_update_entry` 的签发流程。每批代码稳定后由集成负责人运行 `aoci_maintain`：新增/重构的原型 JS/WXML/WXSS 需补 Entry，不得用模板或仅凭路径猜写，也不得把范围扩到后端/素材。

## 4. 设计连接与微信开发者工具 MCP

- **openpencil MCP：已连接**，可读 `list_documents/get_document_info/get_page_tree/get_node/export_*`；本轮未修改设计稿。后续 UI 验收以该页各画框导出图为视觉参照。
- **dsh-wechatide-mcp：已安装并被宿主加载**（`wechatide_status/connect/tools/call/logs/screenshot` 可用）。本机 Windows 发现两处插件兼容问题并只对本地安装副本做了最小修复，原文件已备份为 `*.bak_songbo_20261225`：
  1. `.cmd` 经 `cmd.exe /c` 启动时 Node 重新引用参数，导致路径被多包引号；修复 `spawnTarget` 传 `windowsVerbatimArguments`。
  2. CLI 需要 `--token`，而插件只传 `mcp`；修复为从当前 UserData 的 `mcp.json` 读取 token 后透传，不把 token 写进 profile。
  - profile `cordis.patch.yml` 增加 `wechatide-mcp.config.binPath` 指向真实 CLI（原配置已备份）。
- **当前状态**：CLI 已被插件定位，IDE 已唤起授权；`wechatide_connect` 返回 `Client authorization pending`（每次重试会刷新 taskId，最近一次为 `auth_386d635ee345f77ca9b7c97f58b78216c0bdc718aa245e44`）。
- **需要你操作/确认**：在微信开发者工具弹出窗口点「允许」；确认 IDE 已扫码登录，且项目 `project.config.json` 的 AppID `wx8e985c32c4249e4d` 属于该登录账号/测试号。完成后再调用 `wechatide_connect` 完成接线并用原生编译/模拟器截图验收（不替代官方验收）。
- 授权未完成前，回归验证先使用仓库 `node` 单测、语法/结构静态检查与设计稿导出图对照；不会把近似渲染写成官方编译通过。

## 5. 多智能体并行方案与 worktree/分支

原则：**一个任务 = 一个分支 = 一个 worktree = 一组独占写路径**。Lead 是唯一能操作主工作区 `qianduan`（合并/push）和 AOCI 收尾的人；子代理只在自己 worktree 提交，不共享工作树、不互改文件。并行只发生在文件集不重叠且都无需改共享文件时；有依赖的任务按里程碑合并后再 rebase 继续。

| 任务 / 批次 | worktree（`.worktrees/` 下） | 分支 | 独占写范围（摘要） | 依赖 | 优先级/状态 |
| --- | --- | --- | --- | --- | --- |
| T0 方案/文案/索引文档 | `docs-plan` | `docs/prototype-plan` | `02_文档中心/04_设计与原型/原型改造/**`（`EXECUTION_PLAN.md`、`PENDING_COPY.md` 由 T0/Lead 维护，各批只新增自己的 `BATCH_0N.md`） | 无 | P0 已交付并合入本地 `qianduan` |
| T1 Batch1 视觉基座+五入口 | `mvp-01-shell` | `feat/mvp-01-shell` | `app.{json,wxss}`（必要部分）、`custom-tab-bar/**`、`styles/prototype.wxss`、`utils/prototype-{data,store,preview}.js`、`pages/{home,explore,nature,favorites,profile}/**`、`assets/prototype/**`（Batch1 素材）、`tests/prototype-shell.test.js`、`tests/profile-record-stats.test.js`、`02_文档中心/04_设计与原型/原型改造/BATCH_01.md` | T0 方案 | P0 已完成，经 `8eb31bf` 合入并推送 |
| T2 Batch2 当下感受/时长/完成样稿 | `mvp-02-survey` | `feat/mvp-02-survey` | `pages/survey/**`、`utils/prototype-survey.js`、`assets/prototype/survey-*`、`assets/prototype/icons/survey-*`、`tests/prototype-survey.test.js`、`02_文档中心/04_设计与原型/原型改造/BATCH_02.md` | T1 合并后（需要共享样式/试听工具） | P0 已完成并随 `293f8fb` 推送 |
| T3 Batch3 设备与五音方案（本地演示） | `mvp-03-device-plan` | `feat/mvp-03-device-plan` | `pages/devices/**`、`pages/plan/**`、`utils/prototype-device-plan.js`、新增本批素材、本批测试、`02_文档中心/04_设计与原型/原型改造/BATCH_03.md` | T2 | P1 已完成并随 `d042142` 推送 |
| T4 Batch4 声浴播放视图与本地状态机 | `mvp-04-player` | `feat/mvp-04-player` | 实际实现：新增 `pages/listening/**`、`utils/prototype-listening.js`、3 个线性图标、`tests/prototype-listening.test.js`、`app.json` 路由、`pages/devices/devices.js` 接入、`BATCH_04.md`；旧 `pages/player/**`、`utils/player-visuals.js` 原样保留不改 | T3；保留现有真实链路代码边界 | P1 已完成并随 `7ceee75` 推送 |
| T5 Batch5 档案/复测/反馈 | `mvp-05-records` | `feat/mvp-05-records` | `pages/records/**`、`pages/review/**`、`utils/prototype-records.js`、2个曲线SVG/测试、`02_文档中心/04_设计与原型/原型改造/BATCH_05.md` | T1 后可先做视觉；数据衔接依赖 T4 | P1 已完成并随 `5a64163` 推送 |
| T6 Batch6 探索子页/搜索/内容 | `mvp-06-discovery` | `feat/mvp-06-discovery` | 实际实现：`pages/{emotion,soundbowl,natural-sounds,meditation,search,about,knowledge}/**`、`utils/prototype-discovery.js`、`styles/{discovery,info}.wxss`、曲目缩略图/搜索图标、`tests/prototype-discovery.test.js`、`app.json`、`pages/home/home.{js,wxml}`、`pages/profile/profile.js`、`BATCH_06.md`；五志页路由为 `pages/emotion/emotion` | T1；02b 五志场景需先确认路由归属 | 已完成并随 `ae5d977` 推送 |

共享只读/锁定文件：`app.json`、`app.js`、`app.wxss`、`styles/prototype.wxss`、`utils/prototype-{data,store,preview}.js`、`custom-tab-bar/**`、`02_文档中心/04_设计与原型/原型改造/{EXECUTION_PLAN,PENDING_COPY}.md`、`aoci*.txt`、`.aoci/**`、`AGENTS.md`、`backend_heart/**`、既有 `utils/api.js` 与真实硬件/后端测试契约。任何任务需要改锁定文件时先通知 Lead，由 Lead 重新排序/合并后再改；禁止两个并行 worktree 同时写同一文件。

### 多代理执行约定

- 命名：worktree 用 `.worktrees/<短任务名>`；分支 `docs/*`、`feat/mvp-0N-*`、`fix/proto-0N-*`、`test/proto-0N-*`；不新建长期 `qianduan-*` 平行稳定线。
- 子代理启动必须拿到：任务/批次号、独占写路径、依赖基线 commit、验收命令、禁止事项（不改 `qianduan`、不 push、不碰后端/硬件、不复制其他仓库未确认内容）。若子代理自身有子代理，同样传递。
- 提交规范（Conventional Commits，英文 scope + 中文/英文摘要均可）：
  - `docs(prototype): ...`、`chore(aoci): ...`
  - `feat(proto-01): ...`、`fix(proto-02): ...`、`test(proto-01): ...`、`style(proto-01): ...`
  - 每提交只含一个逻辑变更；禁止提交 `.worktrees/`、`node_modules/`、密钥、临时截图、后端/大音频；AOCI 资产与业务提交分开。
- 合并顺序：T0 docs → T1 shell → T2 survey → T3 device-plan → T4 player → T5 records（T5 可在 T3 后并行准备）→ T6 discovery；T6 可提前到 T3/T4 并行，但必须在 T1 合入后的基线上改 `app.json`。
- 冲突处理：先由当前分支所有者在自己的 worktree `rebase` 并解决自己范围内的冲突；若涉及共享锁定文件或他人范围，停止并通知 Lead；Lead 在最新 `qianduan` 上按优先级重排合并，后合入者负责 rebase、重跑测试并记录；不得 `push --force`、不得 `reset --hard` 覆盖他人工作。

## 6. 开发、合并与推送流程

1. **开工检查**：主工作区 `git status --porcelain` 为空，`git branch --show-current` 为 `qianduan`；`git fetch origin --prune`；确认 `origin/qianduan` 是否前进。子代理只进自己 worktree。
2. **开发提交**：在 worktree 完成本批；先 `git rebase qianduan`（若期间前序批次已合入）再跑验证；提交到本任务分支。功能批次不推送到远端。
3. **本地验证门槛**：变更 JS `node --check`、JSON 可解析、WXML/WXSS 结构检查、该批新增测试 + 既有 `hardware-routing`/`player-polling`/`profile-record-stats` 回归、`git diff --check`；纯前端边界 grep 确认无新增 `wx.request`/硬件调用；可能时用微信开发者工具原生编译+模拟器截图。基线已知：在 `bbc0f09/2af200f` 上 `profile-record-stats.test.js` 已失败（actual `'0'` expected `'1'`，日期相关旧问题），其他两项通过，须在 Batch 1 处理并明确区分基线失败与新增回归。
4. **稳定后合入本地 `qianduan`**：由 Lead 在主工作区执行 `git merge --no-ff feat/mvp-0N-...`，保留合并记录；合并前确认分支内容只含允许文件与文档。合并后本地 `qianduan` 跑一次聚合验证。
5. **推送前再拉取**：

```powershell
git fetch origin --prune
git merge origin/qianduan    # 如远端前进，先合并并解决冲突、重跑验证
git merge-base --is-ancestor origin/qianduan qianduan
git push origin qianduan     # 仅普通 fast-forward push，绝不 force
```

若远端在 fetch 后又变化导致 push 被拒：重新 fetch，重复合并/验证，再 push；不得用强推。远端主线 `main`、`ccy` 不触碰。若某批尚未稳定，可以不合并到本地 `qianduan`，更不推送；只在批次记录中保留开发分支。

## 7. MVP 批次与任务清单

| 批次 | 原型画框（页 `26:322`） | 内容与验收 | 当前状态 |
| --- | --- | --- | --- |
| Batch 0 | — | SSH/权限、基线/worktree/AOCI 核验、MCP 诊断、执行方案与待确认文案台账 | 已完成并合入本地 `qianduan`（未 push） |
| Batch 1 | 01、02 首页；25/25b 探索；26 自然；27 收藏；28 我的 | 暖米/墨绿/铜棕视觉基座；五入口自定义 tabBar；五页原生 WXML/WXSS 重构；本地演示数据、本地试听/收藏/移除；不接后端/硬件；旧页保留但非默认路由。详见 `BATCH_01.md`。 | 已完成并随 `8d33870` 推送；4 个 Node 测试 exit 0、语法/JSON/AOCI 对齐；微信开发者工具官方模拟器五屏截图通过、console 无错误 |
| Batch 2 | 02b 待定；03-1～03-8；04、05、06、自定时长、放松减压/恢复专注/舒缓助眠/静心冥想状态 | 同路由问卷状态机；逐字采用原型题目/选项；时长与午休/自定义弹层；固定匹配样稿；纯本地，不调用 `/api/questionnaire-plan` 或 session。 | 已完成并随 `293f8fb` 推送；迁入旧转换 Batch2 可用成果并适配目标 Batch1；5 个 Node 测试 exit 0；官方模拟器完整点击走通 Q1→Q8→午休40→完成，console 无错误。详见 `BATCH_02.md`。 |
| Batch 3 | 07 设备与数据、08 选择手环、09 已连接、10 同步手环、11 五音方案 | 用本地状态模拟扫描/连接/同步/同意，不调用 `wx.request`/硬件；显著标明演示性质；无设备路径可继续。 | 已完成并随 `d042142` 推送；设备三态、同意拦截、本地同步、跳过→plan、方案 2×2 引导选择与继续设置设备已官方模拟器核对；5 个 Node 测试 exit 0；console 无错误。详见 `BATCH_03.md`。 |
| Batch 4 | 12 等待信号、13 静息基线、14 声浴开始、15 暂停聆听、16 进行中、17 五音声浴、17b 静默收尾、18 结束确认，及音量/开场引导/切换声音/无设备播放/引导字幕 | 新视觉与本地状态机；保留现有 `player.js` 单飞轮询、旧音轨、急停、引导边界；不伪造真实测量；是否长期保留真实联调分支在合入前确认。 | 已完成并随 `7ceee75` 推送：新路由 `pages/listening/listening` 纯本地状态机/音频/音量/引导/结束确认；旧 `pages/player/player` 与 `utils/player-visuals.js`、`player-polling.test.js` 原样保留；6 个 Node 测试 exit 0；官方模拟器实测基线→声浴→暂停→音量→结束确认→本地摘要，以及无设备跳过，console 无错误。详见 `BATCH_04.md`。 |
| Batch 5 | 19 复测报告（样稿）、19b 未接入体征（样稿）、20 保存趋势（样稿）、21 感受反馈（样稿）、22 五音档案、23 心率回放、24 趋势详情 | 本地演示报告/图表明确标注模拟；保持 `records-store.js` 本地优先与账号隔离；不上传/不生成真实报告。 | 已完成并随 `5a64163` 推送：重写 review/records 两页，本地 storage `songbo_prototype_reviews_v1`，模拟/离线复测、反馈门禁、保存统计、档案内联回放与列表；旧 records-store/api 保留但新页面不调用；7 个 Node 测试 exit 0；官方模拟器实测复测保存→档案统计递增→回放自动停止，console 无错误。详见 `BATCH_05.md`。 |
| Batch 6 | 02b 五志场景、29 五音颂钵、30 自然之声、31 引导冥想、32 搜索、关于、五音小知识 | 独立子页、本地筛选/播放演示、语义路由；替换首页过渡入口。 | 已完成并随 `ae5d977` 推送：7 个独立页面+共享详情/信息模板，搜索真实输入/场景 chip 组合本地筛选、详情本地试听收藏、五志场景与问卷跳转、关于/知识页、首页/个人页入口接线；8 个 Node 测试 exit 0；AOCI 127 条；官方模拟器抽样核对并 console 无错误。详见 `BATCH_06.md`。 |
| Batch 7 | 无新增画框：复用 29/30/31 详情心形、27/收藏状态、32/搜索、28/我的、22/五音档案的数据口径 | 不新增页面与视觉结构；统一原型曲目目录、持久化收藏与最近聆听、跨页试听记录联动、搜索“最近聆听”读取本机实际记录、“我的”统计与五音档案口径一致；预留后端数据接入位，不虚构接口。 | 已完成并随本次合并推送：新增 `prototype-catalog.js` / `prototype-profile.js` / `prototype-local-data.test.js`，修改 store/data/discovery 与六页接线；9 个 Node 测试 exit 0；官方模拟器实测详情收藏添加/移除→收藏页同步→搜索最近记录→保存复测→我的统计 `14 次`，console 无错误。详见 `BATCH_07.md`。 |

每批结束必须交付：完成项、`git diff --stat`/改动文件清单、实际验证命令与结果（含失败/未执行项，不虚报）、未确认事项更新、下一批计划与基线 commit。`PENDING_COPY.md` 记录位置、当前逐字采用文案、待确认口径；未确认不阻塞按原型先实现。

## 8. 当前待确认事项

1. **C0-1 worktree 迁移（已确认）**：用户确认旧原型转换成果能用则迁；已迁 Batch 2 实现/素材/测试并在目标 `qianduan` 基线上适配验证；目标 Batch 1 独立实现保留。
2. **C0-2 微信授权（已完成）**：微信开发者工具已授权并连接 `mcp-server 0.1.0`（49 工具），Batch 1 五屏与 Batch 2 完整问卷均已官方模拟器验收。
3. **C0-3 原型待确认文案/逻辑**：Q1 体验方向待核、Q7 不适选项后续路径、Q8 听感偏好与实际 4 秒音频、“AI/约 40 秒/固定宫音归心样稿”、自定义 1–60 与四预设差异、40 分钟午休口径、设备/复测样稿数值与演示标识、02b 五志场景是否独立页面；详见 `PENDING_COPY.md`。
4. **C0-4 范围**：本阶段是否允许把已有旧蓝白页面暂时保留为未注册/未达入口的历史代码（不删除），先完成原型主链？默认这样做，不推倒重写。
