# 钵语知心 · 五音交互版（当前项目）

## 集成分支的运行入口

- 微信小程序及 PDF 报告使用当前分支的实现。微信开发者工具导入 `songbo-miniprogram/`。现有小程序服务入口与 PDF 下载接口位于 [backend_heart/backend](backend_heart/backend/README.md)。
- `ccy` 的当前算法服务在 [backend](backend/README.md)。在该目录运行 `python -m uvicorn app.main:app --host 127.0.0.1 --port 8006` 可独立验收。算法说明在 [backend/docs](backend/docs)。
- 两套服务的会话接口和数据结构不同。小程序与 `ccy` 算法打通需要接口适配。


> **现行版本（2026-12-28 V5）**：设备前置，流程为 首页→设备准备→五音匹配（问卷/时长/完成）→方案确认→聆听→复测→档案；三阶段进度贯穿三页。档案页支持真实后端生成并下载 PDF，缺失实测字段如实留空。前端自动化40/40；后端新增PDF回归。当前协作交接请先读 [`songbo-miniprogram/Agent.md`](songbo-miniprogram/Agent.md)；本文件与根 `Agent.md` 下文为历史基线记录，冲突时以 V5 源码、测试和最新提交为准。

本仓库是「钵语知心」颂钵助眠/放松项目的统一目录。当前可运行、可验收的主线是 `songbo-miniprogram/` 下的**原生微信小程序五音交互前端**：它可以在微信开发者工具中直接导入，纯本地运行，不依赖后端、真实蓝牙手环或账号云端。

同一仓库还保留了 FastAPI 后端、手环网关、硬件/需求资料、历史原型和交付文档。除特别说明外，后端与硬件资料**不是当前五音交互前端的启动依赖**。

> 文档核对基线：2026-12-27，`qianduan` 已整合远端报告与本地确认的前端交付（含原稿矢量图标、爱心状态、高屏动态适配），并合并至默认主分支 `main` 后推送 GitHub。实际分支与状态以 `git status --short --branch` 和 `git log -5 --oneline` 为准。双声展示片最新 v7（亚像素平滑相机、净化手机包装、配音配乐与 v6 逐字节相同）位于 `02_文档中心/06_产品展示视频/双声版-v7/`，v6/v5保留为历史版本。

## 一、主要功能

当前五音交互版（`songbo-miniprogram/`）为高保真原型的**本地演示实现**：

- **五入口壳层**：首页、探索、自然、收藏、我的；自定义底部 tabBar。
- **首页/探索/自然/收藏/搜索**：原型暖米/墨绿/铜棕视觉，场景筛选、内容详情、收藏增删与本地持久化、关键词语检索与空态。
- **8 题问卷与方案**：Q1 体验方向用原稿矢量导出的四枚线性 PNG 图标，Q2–Q6 五级自评、Q7 普通三档不适筛查、Q8 三档听感试听；Q7 三档均按原型保存答案并常规进入下一题，不做额外安全停止页；3/10/20/60/40 分钟预设、午休说明、4 个常用自定义档（5/15/30/45 分钟）；完成后展示固定样稿「宫音《归心》」，并明确为本地演示样稿。
- **设备与数据（本地模拟）**：模拟手环连接、同意门禁、同步状态和跳过设备；**不扫描真实蓝牙、不读取真实心率、不调用硬件接口**。
- **五音聆听播放器**：连接模拟手环为「静息基线 → 五音声浴 → 静默收尾」三段，不连接时跳过基线；暂停/继续、结束确认、音量/开场引导/切换声音三个底部抽屉；仅点「完成」提交抽屉草稿；方案页选中的开场引导在声浴开始时自动播放，播完由音频结束事件切回颂钵；不能靠点进度时间跳阶段，完成度只按真实计时长度计算。
- **本地音频与字体**：14 个本地 mp3 占位槽位集中在 `utils/prototype-audio-config.js`；6 个字族子集以 base64 内嵌进 WXSS，无远程字体请求。
- **多比例适配**：播放器等用 `utils/prototype-player-fit.js` 等比适配；问卷完成页新增 `viewportFit()`，依据实际可用高度动态舒展纵向间距并渐进放大字号（390×844 实测 fitScale=1.125 / typeScale=1.0625，矮屏回到基准、超长屏封顶1.18），不是死板固定rpx复刻。
- **本地记录与恢复**：问卷草稿、收藏、最近聆听、体验记录、进行中会话保存在 `wx` 本地存储；支持音源错误/存储失败提示与重试、冷启动恢复。
- **五音档案/我的**：展示五志分布、紧张与模拟心率趋势、记录列表、回放和本地统计；页面常驻说明哪些是原型演示基线、哪些只是本机新增，不承诺不存在的登录/跨设备同步。详情页收藏心会回显本机收藏，列表各曲按各自本地槽位播放；搜索筛掉正在播的曲目时会同步停音。

### 原型/实现对照页（2026-12-26 全面复核版）

- 入口：[`02_文档中心/04_设计与原型/前端与原型对比/index.html`](02_文档中心/04_设计与原型/前端与原型对比/index.html)
- 内容：**32 组**修复后实现截图与高保真原型参考图并排对照，覆盖**全部 18 / 18 条生效路由**；每组都按「原型 → 现在 → 差别 → 修改后效果」写，Q7 显示普通原型选项，不再声称产品内安全停止。
- 素材：`assets/actual/*.webp`（2026-12-26 晚最终采集，微信模拟器截图348×752）、`assets/prototype/*.webp`（原稿导出图889×1770）、`assets/video/comparison-static.mp4`（20.9秒、1280×720、H.264、无音轨静帧合成，非交互录屏）。
- 边界：**用户提供的独立前端组件资料尚未发现/提供**；本轮也核查了 `D:\copyparty\AI前端组件检索本地仓库`，未发现当前小程序实际复制/改写其中源码，结论与可借鉴条目见《全面复核与迭代修复报告-20261226.md》。

## 二、目录结构

| 路径 | 用途 | 当前状态 |
| --- | --- | --- |
| `songbo-miniprogram/` | 当前原生微信小程序；导入开发者工具的目录就是这一层（内有 `project.config.json`） | **主线**，18 条生效路由 |
| `songbo-miniprogram/pages/` | 页面 JS/WXML/WXSS/JSON；旧页面保留源码但从 `app.json` 与打包范围排除 | 当前活跃 18 页 + 5 页旧源码 |
| `songbo-miniprogram/utils/` | 问卷、目录、聆听状态机、设备/方案、持久化、音频清单、播放器 fit 等纯逻辑 | 无 npm 依赖 |
| `songbo-miniprogram/styles/` | 共享样式与内嵌字体 WXSS | `embedded-fonts.wxss` 自动生成 |
| `songbo-miniprogram/assets/` | 图片、SVG 图标、14 个占位 mp3、6 个字体子集与许可证 | 字体原始 WOFF2 不随包上传 |
| `songbo-miniprogram/tests/` | 11 个 Node 测试文件，基于 `node:test` 与 `vm`/stub 模拟小程序环境 | 不进小程序上传包 |
| `tools/build-embedded-fonts.py` | 由 `assets/fonts/*.woff2` 重建 `styles/embedded-fonts.wxss`（仅标准库） | 不是运行时依赖 |
| `tools/aoci/aoci.exe` 及同目录许可/说明 | 随仓库提供的 AOCI-CODE 0.2.6 Windows 二进制（35,287,552 B，SHA-256 `2EDEBD7EBB52C68BFFB2658EB193C041F0C2F1E7D59390A8DB5A336C516AE7B1`）与上游 README/CHANGELOG/LICENSE/NOTICE/PATENTS/TRADEMARKS | 可选治理/认知工具，不参与小程序运行、测试或打包；`.aoci` 受管范围已排除整个 `tools/aoci/` |
| `backend_heart/backend/` | FastAPI 后端、记录库、硬件网关、报告生成、pytest 测试 | 可选；五音前端不依赖 |
| `backend_heart/` 其余目录 | 音频素材、故事/自然声、硬件资料等（大体积本机素材被忽略） | 需单独配置 |
| `01_需求与报告模板/` | 高保真 `.fig` 设计文件、问卷与报告样板、试听台 HTML | 设计对照来源 |
| `02_文档中心/` | 项目文档、算法资料、设计原型说明、本项目报告、**原型对照页** | 见下方文档入口 |
| `03_硬件资料/` | 手环交接材料、PPG 服务样例、串口工具 | 本机没有实体硬件时不可运行 |
| `04_历史版本与原型/` | 历史小程序副本、Vue 旧原型 v0、旧截图 | **不是当前五音交互实现**，不要导入 |
| `05_素材与采集数据/` | 其他素材与采集资料 | 参考资料 |
| `.aoci/`、`aoci.txt`、`aoci.meta.txt`、`aoci.code.txt`、`AGENTS.md` | AOCI 仓库认知层与治理配置（当前索引覆盖前端） | 见「AOCI 索引」 |
| `Agent.md` | 面向接手 Agent 的架构、AOCI 分析流程、启动/开发/排障手册（新增） | 与 `AGENTS.md` 并存 |
| `.worktrees/` | 本机工作树缓存（在 `.git/info/exclude` 中，不是交付物） | 可忽略 |

> 旧根 README 提到的 `99_历史代码/`、`D:\git\songbo` 路径与旧机 `.venv` 均不属于当前仓库现状，已移除/纠正。当前仓库没有 `99_历史代码/`。

## 三、环境依赖

### 1. 前端最小依赖

| 组件 | 实测版本 / 要求 | 用途 |
| --- | --- | --- |
| Windows（当前验证环境） | 支持运行微信开发者工具与 PowerShell 的桌面环境 | 截图与模拟器运行 |
| 微信开发者工具 | 实测 `2.02.2609250 Stable`，基础库 `3.18.3` | 编译/模拟器/预览上传；需能登录并打开项目 AppID，或替换为自己的测试号 AppID |
| Node.js | 实测 `v26.14.0`；测试只用内置 `node:test`、`assert`、`vm` | 运行单元测试与截图脚本之外的可选静态检查 |
| Python（仅重建字体内嵌时需要） | 实测 `3.13.12`，标准库 `pathlib/base64` | 运行 `tools/build-embedded-fonts.py` |
| 浏览器 | 新版 Edge/Chrome | 打开原型对照 HTML 与播放 MP4 |
| npm 包 / 前端构建工具 | **不需要** | 小程序原生运行，无 `package.json`、无打包脚本 |

### 2. 可选后端依赖

仅在运行/测试 FastAPI 后端、数据库、报告生成或手环网关时需要：Python 3.13（或项目 `requirements*.txt` 支持的版本）、`requirements.txt` 基础包，以及可选 MySQL/串口/蓝牙依赖；详见 `backend_heart/backend/README.md`。当前仓库不包含可用的 `.venv`、数据库密码文件或真实手环，不要假设它们已就绪。

## 四、安装与启动

以下 PowerShell 命令以本机当前检出路径为例；换机器时只需修改 `$Repo`。

```powershell
$Repo = 'D:\projects\Agent_test\trae\songbo_proj_rebuild\草稿箱\songbo-qianduan'
Set-Location $Repo
```

### 1. 启动五音交互小程序（完整演示路径）

1. 启动微信开发者工具并登录。
2. 选择“导入项目”，项目目录必须选择：

   ```text
   D:\projects\Agent_test\trae\songbo_proj_rebuild\草稿箱\songbo-qianduan\songbo-miniprogram
   ```

   不要选择仓库根、`04_历史版本与原型/` 或 `03_硬件资料/` 里的副本；`project.config.json` 位于 `songbo-miniprogram/`，其中 `miniprogramRoot` 为 `./`，当前登记的演示 AppID 为 `wx8e985c32c4249e4d`。若当前微信账号不是该 AppID 的开发者，在导入窗口/项目设置中改用自己可用的测试 AppID。
3. 点击开发者工具顶部 **编译**。无需 `npm install`、无需先启动后端。
4. 推荐模拟器 `iPhone 12/13 (Pro)`（逻辑 390×844 @3x；本机开发者工具实际截图画布为 355×769）。点击首页「五音定制 · 开始匹配」卡片可进入问卷→时长→方案→设备→聆听→复测→档案；「此刻想要」先进入五志场景，再点底部匹配按钮进问卷；也可以直接点首页今日推荐、探索、自然、收藏、我的。
5. 若只在模拟器里演示：设备页选择「连接手环」会得到本地模拟手环；勾选同意后「同步手环，开始采集基线」或「暂不连接」都能进入聆听页。**无需启动后端或串口网关。**

开发者工具若提示 `request:fail url not in domain list`，属于旧联调页面/可选后端请求；当前五音原型路由本身不发起业务请求，也可在“详情 → 本地设置”勾选“不校验合法域名、TLS 版本以及 HTTPS 证书”用于本地开发。

### 2. 运行前端测试

```powershell
Set-Location $Repo
node --test songbo-miniprogram/tests
```

本轮最终修复后重新执行结果为 **11 tests / 11 pass / 0 fail**（Node v26.14.0，2026-12-26；详见 `_build_assets/audit-test-final.txt` 与复核报告）。也可进入 `songbo-miniprogram` 后运行 `node --test tests`。

### 3. 打开原型对照页

直接用新版 Edge/Chrome 打开：

```powershell
Start-Process (Join-Path $Repo '02_文档中心\04_设计与原型\前端与原型对比\index.html')
```

页面纯静态、无外部字体/CDN/接口请求；请保持整个 `前端与原型对比/` 文件夹结构不变。若浏览器对本地文件有策略限制，可在该目录启动本地静态服务后访问 `http://127.0.0.1:8765/`：

```powershell
python -m http.server 8765 --bind 127.0.0.1 --directory (Join-Path $Repo '02_文档中心\04_设计与原型\前端与原型对比')
```

### 4. 可选：启动后端

五音前端不需要后端；需要联调旧链路/报告/硬件时：

```powershell
Set-Location (Join-Path $Repo 'backend_heart\backend')
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
# 以下仅 MySQL / 真实硬件网关需要
.\.venv\Scripts\python.exe -m pip install -r requirements-mysql.txt -r requirements-hardware.txt
.\scripts\run.ps1 -Task dev -Port 8005
```

`run.ps1` 需要存在 `.venv\Scripts\python.exe` 或本机 `mamba` 环境；首次启动后 Health 地址为 `http://127.0.0.1:8005/api/health`。没有本机 MySQL 密钥文件时按后端代码默认能力运行（SQLite），配置方法见 `backend_heart/backend/README.md`。本次文档交付未启动后端、未安装后端依赖、未重跑后端测试，因此不对后端当前通过率作保证。

## 五、构建流程

### 1. 小程序

- **编译**：微信开发者工具使用 `songbo-miniprogram/project.config.json` 原生编译（ES6、enhance、postcss 等按该文件），无 webpack/Vite/npm build。
- **上传包范围**：根 `project.config.json` 的 `packOptions.ignore` 排除 `tests/`、旧页面、旧工具、字体原始 `.woff2` 等；只打包当前活跃路由与资源。当前主包估算约 **170 个文件 / 1,990,108 B（约 1.90 MiB）**，低于 2 MiB，具体以开发者工具实际构建为准；本轮未上传/发布。
- **字体**：
  ```powershell
  Set-Location $Repo
  python tools/build-embedded-fonts.py
  ```
  该脚本只把现有 `songbo-miniprogram/assets/fonts/*.woff2` 重新 base64 写入 `styles/embedded-fonts.wxss`，不会自动裁子集。新增文案若需要新字形，应先替换同族 OFL 源字体子集，再运行脚本、重新编译并核对包体；`assets/fonts/LICENSES.txt` 必须保留。
- **图片/音频**：直接替换 `songbo-miniprogram/assets/` 下同名文件即可，不需要构建步骤；新增大图/正式音频后需重新核对包体。音频槽位映射只改 `utils/prototype-audio-config.js`。
- **验收/构建脚本不随包**：`_build_assets/`、`_acceptance_evidence/` 位于仓库工作区之外（工作区根下），属验收材料，不在小程序包内。

### 2. 原型对照页/报告/文档

- 对照页是可直接运行的静态 HTML/CSS/JS，无构建；素材已经转为 WebP/MP4 放到同目录 `assets/`，重生成素材或文字时需同时更新 `manifest.json` 与本页数据。
- 报告为 Markdown，位于 `02_文档中心/05_项目报告/`；同名副本也在工作区 `_acceptance_evidence/` 供验收入口直接查看。
- 对照 MP4 由 5 张 1280×720 修复后静态合成帧用 ffmpeg 生成（H.264、30fps、20.9 秒、无音轨），不是录屏；页面中的 3 个可点击交互小演示是规则动画，不是实机录屏。

## 六、验证现状与验收材料

- 本轮实测复核：`node --test songbo-miniprogram/tests` → **11/11 通过**；微信模拟器关键页真实截图复核主流程（首页→问卷→完成→方案→设备→基线→声浴/引导→音量抽屉→复测→档案）通过；Q7 普通三档常规前进、Q1 原稿图标选中态、详情默认空心爱心/金铜选中、收藏页原稿实心爱心、高屏动态适配均已截图或测试验证。对照页 Edge 无头检查：32 组、视频元数据20.9s/1280×720无错误、桌面与移动无横向溢出、控制台0错误。详见 `_build_assets/audit-test-v6-final.txt`、`_build_assets/qa-v6-out.txt` 与最新报告。
- 代码基线已验收、但本轮未重跑的项目：28 个内置模拟器机型最终代码复测、18 分钟真实墙钟等待。原始 JSON/日志/截图在工作区 `_acceptance_evidence/run-20261226/`；上一轮报告保留这些历史证据，本轮只引用、不冒充重跑。本轮主流程测试是真实点击的短流程（提前结束体验），并非 18 分钟长等待。
- 产品与测试限制：所有验收均在微信开发者工具模拟器；没有实体手机/平板/手环；音频是占位 mp3；五音匹配与档案统计含原型演示样稿；没有真实账号/后端/云同步。

## 七、AOCI 索引（非运行依赖）

### 1. 仓库里带什么

- **工具二进制已随仓库分发**：[`tools/aoci/aoci.exe`](tools/aoci/aoci.exe)，AOCI-CODE **0.2.6**（Windows x64，35,287,552 字节，SHA-256 `2EDEBD7EBB52C68BFFB2658EB193C041F0C2F1E7D59390A8DB5A336C516AE7B1`）；同目录附上游 `README.zh-CN.md`、`CHANGELOG.md`、`LICENSE`、`NOTICE`、`PATENTS`、`TRADEMARKS`。
- 根清单 [`aoci.txt`](aoci.txt)（`cognition-volumes/v1`，zh-CN，项目 `aoci-frontend-index`）、标签/FRAS 规则 [`aoci.meta.txt`](aoci.meta.txt)、认知条目 [`aoci.code.txt`](aoci.code.txt)、治理状态 `.aoci/config.json`、`.aoci/baseline.json`、`.aoci/fingerprints.json`、`.aoci/ledger.jsonl`；宿主运行合同是 `AGENTS.md` 的 `<!-- aoci:begin -->…<!-- aoci:end -->`。
- 项目规则通过 `aoci scope rule add exclude-vendored-aoci-tool --action exclude --pattern tools/aoci --pattern-kind directory` 把随库工具排除在受管索引外，再 `aoci scope activate --json` 生效；许可/上游说明仍保留在 `tools/aoci/`。其余精确范围（前端 `assets` 排除、`tests` 纳入、`02_文档中心`/`backend_heart`/旧原型/根 README 等排除）看 `.aoci/config.json`。

### 2. 当前状态（已实测）

- 2026-12-26 在全部受管源码/测试/文档稳定后，已按实时 Guide 用 **`aoci_maintain` → `aoci_update_entry`** 分批提交（7 个 Code 批次、覆盖 74 个目标：13+11+12+11+11+9+7），最终 `aoci_update_entry` 返回 `status=applied, aligned=true, applied=7, remaining=0`，`terminal_proof` 为 `governance_result=aligned, structure_valid=true, check_passed=true, guide_complete=true, guide_next_action=none, findings=[]`。
- 随后只读执行：`aoci.exe --repo . verify` → 退出 0，**138 条 Entry 覆盖 138 个 index 角色源文件**，Volumes v1 结构有效；`check` → 退出 0，**治理对齐**（Entries 漂移/待策展/字典/格式/草稿五净；C7+ S 覆盖 48/48）；`index agent guide --agent codex --json` → `stage=aligned, complete=true, next_action=none`。
- `verify/check` 同时给出 5 条非阻塞的 E 规模建议（`listening.wxss` T→S、`records.wxml` T→S、`review.js` T→S、`search.js` T→S、`prototype-data.js` S→M；只是文件跨档提示，不属漂移/错误，按合同本轮未再写入；后续若做认知优化可用 `intent=cognition_optimization`）。
- 原始证据：`.aoci/ledger.jsonl`、工作区 `_build_assets/aoci-apply-batch1..7.json`、`aoci-apply-agent-fix.json`（仅修 `Agent.md` 旧排障措辞后补维护 1 目标，语义未变、终态仍对齐 138 条）、`_build_assets/aoci-cli-verify.txt`、`aoci-cli-check.txt`、`aoci-cli-guide.txt`、`aoci-final-status.txt`；完整说明见复核报告第 6 节。

### 3. 怎么用、修改后怎么维护

```powershell
$Repo = 'D:\projects\Agent_test\trae\songbo_proj_rebuild\草稿箱\songbo-qianduan'
$Aoci = Join-Path $Repo 'tools\aoci\aoci.exe'
& $Aoci --version
& $Aoci --repo $Repo verify
& $Aoci --repo $Repo check
& $Aoci --repo $Repo index agent guide --agent codex --json
# 收到新的受管对象改动并达到最终稳定状态后才维护：CLI 不提供 maintain 子命令，
# 通过宿主 MCP（`aoci.exe mcp --repo $Repo`）按实时 Guide 调用 aoci_maintain / aoci_update_entry；
# 详见 Agent.md 第 2 节与 AGENTS.md，改后不得手改 aoci.code.txt
```

- AOCI 不参与小程序启动、测试、构建或上传包；不用它也能开发前端。
- 若后续再改任何受管文件（包括 `Agent.md`），本轮对齐结果会失效；按 `AGENTS.md` 的合同重新维护。宿主若重启/上下文压缩，先按合同重读规则与完整认知，不直接信任旧索引摘要。
- **不要手改** `aoci.code.txt`、`aoci.meta.txt`、`.aoci/baseline.json` 或伪造 receipt；条目语义只能由模型按真实源码理解创作。

## 八、常见问题（FAQ）

| 现象 | 排查与处理 |
| --- | --- |
| 导入后编译失败/看不到页面 | 确认导入的是 `songbo-miniprogram/`（里面直接有 `project.config.json`、`app.json`），不是仓库根或历史副本；确认 `miniprogramRoot` 是 `./`。 |
| 提示 AppID 无权限/不是开发者 | 在导入窗口或“详情”切换为自己账号可用的测试 AppID；不要复用无权账号下的 AppID 提交上传。 |
| 没有启动后端，功能是否可用？ | 五音交互版 18 条活跃路由为本地演示，不需要后端/真实手环；只有旧 `player/experience/...` 或可选联调链路才与后端相关。 |
| 测试命令找不到模块/失败 | 在仓库根运行 `node --test songbo-miniprogram/tests`，或在 `songbo-miniprogram` 运行 `node --test tests`；要求现代 Node（实测 v26.14.0），不要用浏览器打开测试文件。 |
| 音频没声音或很机械/很快就循环 | 当前 14 个 mp3 都是 5–12 秒短占位/合成环境声，不是正式版权音源；先在开发者工具确认模拟器音量非静音。正式替换见 `utils/prototype-audio-config.js` 与验收报告。 |
| 新增汉字显示成系统回退字体/字形不一致 | 当前嵌入的是现有文案子集，不是完整字体；新增文案需替换/生成同族 OFL 子集并用 `python tools/build-embedded-fonts.py` 重建，再编译核对包体。 |
| 如何清空本地演示状态？ | 在开发者工具调试器 Console 执行 `wx.clearStorageSync()` 后重新编译；或清缓存。会清除问卷草稿、收藏、最近聆听、档案与模拟设备状态。 |
| 平板/折叠屏播放器按钮或抽屉被裁切？ | 播放器已加入 `prototype-player-fit.js` 仅对非标准比例等比缩放；若改动播放器 WXML/WXSS，请同步检查 `tests/prototype-resilience.test.js` 的 fit 断言及 28 机型证据；本机无实体机可测。 |
| 对照页图片缺失/视频不播 | 不要单独移动 `index.html`；保持 `assets/` 相对路径。用新版 Edge/Chrome 打开；MP4 是 H.264、无音轨，播放没声音是设计如此（不是故障）。 |
| 对照页为什么没有组件级评分？ | 缺少用户提供的独立组件资料；见页面顶部与 `02_文档中心/04_设计与原型/前端与原型对比/说明.md` 的材料清单。完整设计稿 `.fig` 是视觉/页面依据，不等同于组件契约。 |
| `aoci` 命令怎么运行？ | 仓库已随附 `tools\aoci\aoci.exe`（0.2.6）。可直接运行 `& .\tools\aoci\aoci.exe --repo . verify`、`check`、`index agent guide --agent codex`；AOCI 不参与小程序启动，维护方式见 `Agent.md` 第 2 节。 |
| 后端端口 8005 被占用 | 仅影响可选后端。先访问 `/api/health` 确认是否已运行；需要重启时在 `backend_heart/backend` 运行 `.\\scripts\\run.ps1 -Task stop -Port 8005`，再 `-Task dev`。 |

## 九、相关文档与交付入口

- **前端维护说明**：[`songbo-miniprogram/README.md`](songbo-miniprogram/README.md)
- **Agent 接手手册**：[`Agent.md`](Agent.md)
- **原型/实现对照页**：[`02_文档中心/04_设计与原型/前端与原型对比/index.html`](02_文档中心/04_设计与原型/前端与原型对比/index.html)
- **对照页说明与素材清单**：[`说明.md`](02_文档中心/04_设计与原型/前端与原型对比/说明.md)、[`manifest.json`](02_文档中心/04_设计与原型/前端与原型对比/manifest.json)
- **本轮全面复核与迭代修复报告（2026-12-26，优先阅读）**：[`全面复核与迭代修复报告-20261226.md`](02_文档中心/05_项目报告/全面复核与迭代修复报告-20261226.md)
- **上一轮历史验收报告（28 机型/18 分钟长跑证据，本轮未重跑）**：[`迭代实现与验收报告-五音交互完善版.md`](02_文档中心/05_项目报告/迭代实现与验收报告-五音交互完善版.md)
- **AOCI 宿主合同**：[`AGENTS.md`](AGENTS.md)
- **历史 Windows 后端/硬件运行指南（路径已更新至当前检出）**：[`项目运行指南-Windows.md`](项目运行指南-Windows.md)
- **后端说明**：[`backend_heart/backend/README.md`](backend_heart/backend/README.md)
- **验收原始材料（工作区，不在 Git 仓库）**：`D:\projects\Agent_test\trae\songbo_proj_rebuild\_acceptance_evidence\run-20261226\`

### 尚未完成 / 已知问题（交接必读）

1. 五音匹配结果、匹配理由和开场引导推荐为原型固定样稿；正式推荐算法、后端联调、真实设备与账号云端同步未接入；Q7 按原稿保留普通选项，不把它描述为产品化医疗安全分流。
2. 手环流程为本地模拟；真实蓝牙、账号、跨设备同步、云档案、真实音频接口均未接入。
3. 音频全为占位；未验证实体扬声器音质、蓝牙路由、来电/锁屏打断。
4. 五音档案/我的含演示基数（如 13 次、126 分钟、默认收藏等）；不可当作真实使用统计或医疗结论。
5. 用户组件资料尚未提供；对照页只比较页面视觉/信息结构/数据边界，不评价组件库一致性。
6. AOCI 工具已随仓库分发（`tools/aoci/aoci.exe` 0.2.6）且索引已维护对齐 138 条；后续若改动受管对象需重新按 Guide 维护，5 条 E 规模提示为可选优化，不是漂移。
7. 真机/实体手环、多比例真机、实际开发者工具上传包体均未在本轮验证；已有 28 个模拟器机型与 18 分钟长测证据只适用于其记录的环境。
