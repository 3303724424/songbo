# Batch 01 · 视觉基座与五入口壳层

## 完成内容

1. 在独立 worktree `.worktrees/mvp-01-shell` / 分支 `feat/mvp-01-shell` 上基于 `origin/qianduan` + AOCI 提交与 Batch 0 文档开发，**未直接改 `qianduan`**。
2. 依据 OpenPencil 活动页 `26:322`「钵语知心 · 五音交互版」的 01 首页、25 探索、26 自然、27 收藏、28 我的五个画框，建立与当前原型一致的暖米、墨绿、铜棕、衬线中文与英文字体层级视觉基座 `styles/prototype.wxss`。
3. 自定义底部导航改为原型五入口：**首页 / 探索 / 自然 / 收藏 / 我的**；墨绿底、中央金铜「自然」叶形圆钮、奶油色线性图标；`app.json` 起始页改为 `pages/home/home`，不再先走旧 splash。旧体验页/旧 splash 文件保留但不再是 tab/首屏。
4. 首页按原型重建为自然滚动单页：
   - 主视觉：林间/水钵摄影叠加深绿渐变、知心字标、问候、搜索按钮、原稿题字「让声音 回归自然」、英文副标、品牌语；
   - 三项快捷预选：放松减压 / RELAX、恢复专注 / FOCUS、舒缓助眠 / SLEEP，携带 `surveyPreset` 与兼容 `preferences.goal` 跳现有问卷；
   - 三个圆形内容入口：五音颂钵 / 自然之声 / 引导冥想；
   - 「五音定制 · 开始匹配」引导卡：保留原型文字 `AI 智能匹配你的专属颂钵，约 40 秒完成。`，点击进入现有问卷（Batch 2 替换新问卷）；
   - 今日五音推荐「宫音《归心》」与演示统计/频率，点击使用本地短音频试听；
   - 五音小知识、此刻想要「从五志场景开始匹配」、演示数据声明。
5. 新增探索页 `pages/explore/explore`：按场景听、全部/放松/入睡/专注/冥想本地筛选、三首原型音轨、本地短音频试听切换、空筛选兜底（当前每个分类均有演示曲目）。
6. 新增自然页 `pages/nature/nature`：林间溪流/风过树梢/细雨落花圆形入口、与颂钵一起听「静水流深」，点击仅调用本地短音频试听。
7. 新增收藏页 `pages/favorites/favorites`：原型三条默认收藏、本地收藏列表、取消收藏、移除后空状态与重新探索入口；只写本机 storage（`songbo_prototype_favorites_v1`），不登录、不上传。
8. 重做我的页 `pages/profile/profile`：原型头图品牌语、我的聆听三项统计（13 次/演示、收藏段数随本地收藏更新、10 分钟/演示）、四入口（五音档案、我的收藏、设备与数据、关于）。移除旧登录/授权/配对/云端同步展示；不调用 `utils/api.js`。
9. 新增纯本地工具：
   - `utils/prototype-data.js`：原型演示目录、筛选纯函数、收藏默认值、资料统计派生；
   - `utils/prototype-store.js`：本机收藏读写/移除/复位；
   - `utils/prototype-preview.js`：单实例短音频试听控制器，支持切换、暂停、错误提示、4 秒上限扩展点、隐藏/卸载清理。
10. 所有新页面仅使用仓库已有 `assets/singing-bowl-preview.wav` 与既有摄影封面，新增 9 个手绘线性 SVG 图标；未新增大图、未接入后端、未扫描蓝牙/硬件、未改播放器真实链路。
11. 微信开发者工具授权后完成官方模拟器验收：发现自定义导航右上角搜索/品牌与微信胶囊重叠，已在独立修复提交 `367ae30` 中让顶栏右侧预留 196rpx、将探索/自然/收藏/我的居中标题改为按 `statusBarHeight` 绝对定位；刷新后重新核对五入口。该修复与对应 AOCI 刷新已合并推送至 `origin/qianduan`（合并提交 `8d33870`）。

## 改动文件

### 配置与共享

- `songbo-miniprogram/app.json`：五入口 tabBar、起始页 home、暖色窗口底色。
- `songbo-miniprogram/custom-tab-bar/index.{js,wxml,wxss}`：五入口导航与中央自然圆钮。
- `songbo-miniprogram/styles/prototype.wxss`（新增）：原型视觉基座。
- `songbo-miniprogram/utils/prototype-data.js`、`prototype-store.js`、`prototype-preview.js`（新增）。
- `songbo-miniprogram/assets/prototype/icons/*.svg`（新增 9 个：5 nav + search + 3 quick）。

### 页面

- `songbo-miniprogram/pages/home/home.{js,json,wxml,wxss}`：按原型重构。
- `songbo-miniprogram/pages/explore/explore.{js,json,wxml,wxss}`（新增）。
- `songbo-miniprogram/pages/nature/nature.{js,json,wxml,wxss}`（新增）。
- `songbo-miniprogram/pages/favorites/favorites.{js,json,wxml,wxss}`（新增）。
- `songbo-miniprogram/pages/profile/profile.{js,json,wxml,wxss}`：按原型重构，纯本地。

### 测试与文档

- `songbo-miniprogram/tests/prototype-shell.test.js`（新增）。
- `songbo-miniprogram/tests/profile-record-stats.test.js`：将旧日期相关/异步不稳定的个人统计测试替为确定性的本地收藏统计断言。
- `02_文档中心/04_设计与原型/原型改造/BATCH_01.md`（本文件）。
- AOCI 资产已在独立 `chore(aoci)` 提交维护：67 → 84 条 Entry，覆盖 87 个基线文件，治理对齐。

## 本地验证

| 检查 | 结果 |
| --- | --- |
| `node --check` 全部 JS | 通过，0 失败。 |
| 全部 JSON 解析 | 通过，0 失败。 |
| `node tests/hardware-routing.test.js` | exit 0。 |
| `node tests/player-polling.test.js` | exit 0（播放器源码未改）。 |
| `node tests/profile-record-stats.test.js` | exit 0；13 次/收藏数/10 分钟与本地收藏变更断言通过。 |
| `node tests/prototype-shell.test.js` | exit 0；五 tab、素材引用、筛选、本地收藏、原型文字、无网络/硬件调用、WXML/WXSS 结构全部通过。 |
| `git diff --check` | 提交前执行，见最终交付记录。 |
| `aoci status` / `aoci check` | 最终 84 条 Entry 覆盖 87 个基线文件；治理已对齐；E 规模不符 0/84；C7+ 条目 S 覆盖 16/16（含顶栏避让后的 5 条刷新）。 |
| 微信开发者工具原生编译/模拟器截图 | **通过**：`wechatide_status` 已连接 `mcp-server 0.1.0`（49 工具）；对主工作区 `songbo-miniprogram` 执行 `open_project_window`、`simulator_refresh`、`automation_navigate(switchTab)` 与 `simulator_screenshot`，核对 390×844 的首页、探索、自然、收藏、我的五屏；顶栏避让胶囊修复后再次截图，五屏无破图/错位，`wechatide_logs` console errors 为空。 |
| 浏览器近似渲染 | 未执行；已由官方微信开发者工具模拟器替代验证。 |

## 当前已知差异与待确认

1. **摄影素材**：本批沿用目标仓库已有 `cover-*.jpg` 摄影封面并叠加原型同款深绿渐变/排版；未把 OpenPencil 中烘焙有原稿字样的整图直接作为背景，也未复制 `trae\songbo` 的已转换素材（该迁移问题仍待确认 C0-1）。因此主视觉摄影内容与原型原片不逐像素一致，但色系、字体层级、模块结构与文案按原型落地。后续确认素材迁移/提取后再替换为语义化原图。
2. **未完成子页**：五音颂钵(29)/自然之声(30)/引导冥想(31)/搜索(32)/关于/五音小知识独立页属 Batch 6；首页对应入口目前为明确 toast 或旧文章页，不作为已完成原型屏；底部 tab 五页已真实可切换。
3. **旧流程过渡**：首页匹配/快捷目标进入现有 `pages/survey/survey`（旧蓝白），我的五音档案/设备进入现有 `records/devices`（旧蓝白）；将在 Batch 2/3/5 替换。未对旧页做假数据改写。
4. **文案台账**：Q1/Q7/Q8、自定义 1–60 vs 四预设、午休 40 分钟、固定宫音样稿、AI/40 秒承诺、设备/复测演示标识等仍按 `PENDING_COPY.md` 待确认；本批未提前定稿。首页“AI 智能匹配…约 40 秒完成”仅原型文案展示，实际问卷未接 AI，不构成效果承诺。
5. **试听**：所有音轨共用 `assets/singing-bowl-preview.wav`，只演示播停状态，不代表三首五音/自然声真实音轨；Q8 三种听感素材仍待提供。
6. **数据存储**：收藏本地 storage；体验次数/最近方案/推荐数字为固定演示值。设备/心率/报告数值在本批未出现。
7. **AOCI 已收尾**：本批源码稳定后通过 `aoci_maintain` 签发两批（18 + 12 条）并全部 `aoci_update_entry`，新增/更新 30 条语义；顶栏避让后再维护 5 条；最终 84 条 Entry 覆盖 87 个基线文件，`aoci check` 治理对齐。未把素材/文档纳入前端语义索引。

## 下一批计划

Batch 2（`feat/mvp-02-survey`）：先 rebase 到含本批的本地 `qianduan`，在现有 `pages/survey/survey` 上按 `26:468`～`26:478`、`26:507`～`26:510`、`26:514` 重做本地问卷状态机（Q1–Q8、时长/午休重排、自定义预设弹层、固定匹配样稿、Q8 短试听 4 秒），集中配置待确认题目与文案，不调用 `/api/questionnaire-plan` 或创建会话。需要先确认/接受默认口径：Q7 暂按原型展示选项不擅自做医疗分流，自定义仅原型可见预设，结果为固定样稿。
