# Batch 02 · 当下感受、体验时长与匹配样稿（迁移落地）

本批在原有 `/pages/survey/survey` 路由上重做原型视觉与本地交互，没有新增分题路由，没有改播放器、设备页、方案页、后端或硬件代码。全部题目、时长与结果均为本地演示状态。依据用户确认，本批**迁移了旧原型转换检出 `trae\songbo` 的可用 Batch 2 成果**，并在目标仓库最新 `qianduan` 基线上完成兼容适配与官方模拟器复核。

## 来源与迁移判断

- 来源：`D:\projects\Agent_test\trae\songbo` 的 `feat/frontend-mvp-prototype` 分支中，未提交的 Batch 2 问卷改造、`utils/prototype-survey.js`、`tests/prototype-survey.test.js` 及 survey 素材。只读复制，未修改来源仓库。
- 不直接照搬旧 Batch 1 页面代码：目标仓库 `qianduan` 已有独立完成并通过官方模拟器验收的五入口壳层（`84d08f8`）；本批只迁入旧 Batch 2 需要的问卷实现、测试、素材与 `.zx-*` 共享样式，保留目标壳层。
- 目标 `qianduan` 已先完成 Batch 1，随后在 `.worktrees/mvp-02-survey` / `feat/mvp-02-survey` 开发；本批合入并推送仍遵守 fetch → 合并 → 验证 → 普通 push。

## 已完成

1. **完整本地问卷状态机**：`step 0–7` 对应 Q1–Q8，`step 8` 为体验时长，`step 9` 为问卷完成；覆盖 `26:468～26:478`、`26:507～26:510`、`26:514` 的原型状态。
2. **集中配置**：`utils/prototype-survey.js` 保存八题题干、选项、五级标签、四类头部、时长档、午休说明、自定义弹层、完成样稿与旧字段过渡映射；后续改文案集中替换并更新 `PENDING_COPY.md`。
3. **Q1 首页预选**：目标首页 Batch 1 以对象 `{goalKey, goal}` 写入一次性 `surveyPreset`；本批让 `directionForPreset` 兼容字符串与对象，四个快捷目标均带入对应选中态并允许修改，不跳过 Q1，不改变正式结果由 Q1 决定。无预选时未选态；点选先显示深绿选中，180ms 后自动进入下一题。
4. **Q2–Q8 作答**：Q2–Q6 五段陈述 + 五级单选；Q7 不适筛查三项；Q8 听感三项加试听。返回上一题回显；本地草稿 `songbo_prototype_survey_v1` 可恢复；页面隐藏/卸载时计时器与试听清理。
5. **进度与滚动**：题内与完成页八段短横进度；时长页按原稿不显示。长句两行完整展示，不压选项；超过矮屏自然滚动。
6. **体验时长**：默认 10 分钟；常规 3/10/20/60 与午休 40。选中 40 时午休整行卡置顶、其余四档两列重排，说明与本次选择改午休口径；其他档选择态/确认按钮真实可点，不跳页、不提交后端。
7. **自定义时长**：暗遮罩 + 底部米色面板，按设计仅提供 5/15/30/45 四预设高亮；遮罩/取消只关闭；“完成”先应用为“自定义 N 分钟”，再由“确认时长”进入完成页。未自行补滑块或任意数字输入；“1–60 分钟”入口与四预设差异保留待确认登记。
8. **试听边界**：Q8 的左侧选项与右侧试听独立；试听不自动选项、不自动前进。复用既有 `/assets/singing-bowl-preview.wav`，实现首次播放、互斥切换、再次点击暂停、4 秒上限暂停、结束/错误清理、隐藏/卸载销毁。只展示原型“试听”，不声称三种真实音色。
9. **完成样稿**：`26:478` 完成态：八段全亮、8/8、宫音《归心》、固定反馈、设备说明与双按钮。默认 10 分钟与原型逐字一致；其他时长仅将卡片时长数字位替换为本次选择（如 40 分钟），不改变宫音/主辅音/听感固定样稿，不执行 AI、计分或医疗判断。
10. **过渡 CTA**：完成页“查看我的五音方案”“继续设置设备”仅显示下一批接入提示，不跳旧蓝白 plan/devices 页面；`globalData.survey/preferences/session` 写入兼容字段供 Batch 3 接续。
11. **迁移兼容适配**：
    - `utils/prototype-store.js` 保留目标现有收藏 API，同时新增 `SURVEY_DRAFT_KEY / surveyDraft / saveSurveyDraft`；
    - `utils/prototype-preview.js` 保留现有 `createPreviewController` 并在 4 秒上限中支持注入定时器，同时恢复旧调用形态 `createPreview(page, {maxPlayMs})` 供迁移问卷复用；
    - `utils/prototype-survey.js` 的 `directionForPreset` 兼容首页传入的 `{goalKey, goal}` 对象；
    - `styles/prototype.wxss` 追加旧转换层 `.zx-*` 共享样式（与目标 `.proto-*` 无类名冲突）；
    - `pages/survey/survey.json` 改为 `navigationStyle: custom`，问卷样式对右上品牌做胶囊避让（左移原稿 630rpx 至 500rpx），避免官方模拟器中与微信胶囊重叠。
12. **素材**：迁入旧转换成果 `survey-hero.png`、`survey-welcome-leaf.png`、`audio-quiet.png` 与 `survey-{relax,sleep,focus,meditate}{,-active}.svg` 8 个小图标；未提交设计画布 JSON。

## 改动文件

- `songbo-miniprogram/pages/survey/survey.{js,json,wxml,wxss}`：迁移并适配原型问卷状态机与自定义导航。
- `songbo-miniprogram/utils/prototype-survey.js`（新增，含对象预选兼容）。
- `songbo-miniprogram/utils/prototype-store.js`：新增本地草稿读写，不改原有收藏接口。
- `songbo-miniprogram/utils/prototype-preview.js`：增加定时器注入与 `createPreview` 兼容包装。
- `songbo-miniprogram/styles/prototype.wxss`：追加 `.zx-*` 原型共享样式；原 `.proto-*` 保留。
- `songbo-miniprogram/assets/prototype/survey-hero.png`、`survey-welcome-leaf.png`、`audio-quiet.png`、`icons/survey-*.svg`。
- `songbo-miniprogram/tests/prototype-survey.test.js`（新增，适配目标首页 `goGoal` 与对象预选断言）。
- `02_文档中心/04_设计与原型/原型改造/BATCH_02.md`（本文件）。
- AOCI 已通过独立 `chore(aoci)` 提交维护：67→84（Batch 1 后）→**86 条 Entry**，覆盖 89 个基线文件，本批修改/新增 9 条，治理对齐。

## 本地验证

| 检查 | 结果 |
| --- | --- |
| 全部 JS `node --check` | 通过，0 失败。 |
| 全部 JSON 解析 | 通过，0 失败。 |
| `node tests/prototype-survey.test.js` | exit 0：文案与素材、纯配置函数、草稿校验、180ms 交互、隐藏恢复、4 秒试听、午休重排、自定义弹层、默认完成逐字、旧字段映射、无网络/旧页跳转边界全部通过。 |
| `node tests/hardware-routing.test.js` | exit 0。 |
| `node tests/player-polling.test.js` | exit 0（播放器未改）。 |
| `node tests/profile-record-stats.test.js` | exit 0。 |
| `node tests/prototype-shell.test.js` | exit 0。 |
| `git diff --check` | 提交前执行。 |
| `aoci status` / `aoci check` | 最终 86 条 Entry 覆盖 89 个基线文件；治理已对齐；E 规模不符 0/86；C7+ 条目 S 覆盖 20/20。 |
| 微信开发者工具官方模拟器 | **通过**：在 `mvp-02-survey` worktree 打开真实项目，`simulator_refresh` 后从首页进入问卷；实际点击走通 Q1→Q2→…→Q7→Q8→时长→完成。逐屏检查 Q1 默认、Q2、Q7、Q8、时长默认、午休 40 分钟重排、完成页（40 分钟数字位）；Q8 试听读取 `playingId=q8-low`，切换题目前自动清理。`wechatide_logs` console errors 为空。 |

## 当前边界与待确认

- **结果不是算法**：宫音《归心》、宫/羽、温润安稳反馈都是固定样稿，仅展示时长随选择变化；不能据此声称为八题计算或 AI 诊断。
- **Q7 不适分流**：按当前原型三个选项都保存后进入 Q8；包括“明显不适，不想继续”未擅自改成医疗/安全强制分流。建议产品确认停止路径与后续提示；当前仅本地演示。
- **自定义范围**：设计入口“1–60 分钟”但弹层只有 5/15/30/45 四预设；本批未伪做任意输入，待设计/产品补充。
- **时长语义**：常规“声浴时长不含 3 分钟静息基线”与午休“全程 40 分钟”口径不同；本地草稿保存 `durationId=40` 与 40 分钟兼容文本，未擅自换算成 22 分钟声浴。
- **试听素材**：三种听感共用同一通用短 WAV，4 秒上限仅是界面节拍；真实音色素材待提供。
- **正式 CTA 与旧字段**：plan/devices 新原型页属于 Batch 3，按钮目前只提示；`globalData` 的 A–E 字母映射是过渡兼容层，不是已确认的后端新契约。
- **AOCI 已收尾**：本批 9 个受影响源码文件已通过机器签发批次更新；最终 86 条 Entry 覆盖 89 个基线文件，治理对齐；文档与素材不纳入前端语义索引。

## 下一批计划

Batch 3：在现有 `pages/devices`、`pages/plan` 上按 `26:479～26:483` 等设备/方案状态实现本地演示，所有连接、同步、同意只驱动 UI；不扫描蓝牙、不请求 `/api/devices`、不创建后端 session；把完成页两个过渡提示接到新的本地设备/方案页面。需要确认：无设备路径文案、是否显式标注“演示模式”、方案页 18/15 分钟与完成页时长的关系。
