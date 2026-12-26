# Batch 05 · 体验复测 / 五音档案（纯本地演示）

本批按 OpenPencil 页 `26:322` 的画框 `26:492` 复测报告样稿、`26:493` 未接入体征样稿、`26:494` 保存趋势状态、`26:495` 感受反馈选中、`26:496` 五音档案、`26:497` 心率回放、`26:498` 趋势详情/记录列表，重做现有 `pages/review/review` 与 `pages/records/records`。全部报告数值、曲线、档案统计与心率回放均为本地固定样稿或本机保存的演示记录，不调用旧 `utils/api.js`、`records-store`、`wx.request`、Canvas 后端报告或账号上传。

## 已完成

1. **集中本地数据工具 `utils/prototype-records.js`**：
   - `REVIEW_COPY` / `ARCHIVE_COPY` 集中复测/档案全部原型文案；
   - 本机 storage `songbo_prototype_reviews_v1` 的 `readSavedReviews / writeSavedReviews / saveReview`，安全处理缺失/异常，最多保留 50 条；
   - `resolveReviewSession` 兼容 Batch 4 播放器 `lastPrototypeSession/globalData.session` 的已连接模拟/离线两种摘要，无摘要时默认展示原型模拟样稿；
   - `buildReviewRecord` 保存反馈与本地演示字段；`savedToArchiveRecord / buildArchive` 把本机新保存记录映射进档案统计与列表。
2. **体验复测 · 已连接模拟报告（26:492 / 26:495）**：新视觉暖绿摄影头图 + 暖米面板；顶栏“体验复测 / 知心 ZHIXIN”、自定义返回；标题 `宫音《归心》`、副标 `个性化定制颂钵 · 声浴 10 分钟 · 完成度 100%`、五音 meta 行；卡片显示“紧张程度（0–10） / TENSION LEVEL”、大号 `5 → 2`、胶囊“模拟心率估计 · 仅供参考”、铜棕下降曲线（新 SVG `review-tension.svg`）、`静息基线 15:14 / 静默结束 15:32`。
3. **复测反馈与保存门禁**：
   - “体验后，你感觉如何？”三选一“更放松一些 / 没有明显变化 / 感到不适 / 想避开”，选中深绿底白字，可换选；默认未选；
   - 已连接默认未勾选同意，底部按钮为“不保存并返回”（原型状态）；勾选后按钮变“保存并返回”（同原型 21 选中状态）；未勾选点击直接回首页不写 storage；勾选后点击写本机 `songbo_prototype_reviews_v1` 与 `globalData.lastReviewRecord`，toast“已保存到本机（本地演示）”并回首页；重复点击不重复写入；
   - 底部诚实小字“本地演示：数值与曲线为原型固定样稿，不是实测报告”。
4. **体验复测 · 未接入体征（26:493）**：离线会话显示“未接入体征数据”、两行原型说明“本次未连接手环，没有采集心率或估计紧张程度。你仍可以记录听完后的感受。”；无曲线/BPM/模拟估计；勾选文案为“保存本次五音方案与感受。”，默认已勾选、按钮“保存并返回”，可保存离线记录（无 tension 字段、`simulated:false`）。
5. **播放器结束路径接入**：`pages/listening/listening.js` 的 `confirmEnd` 在写本地摘要后由返回首页改为 `wx.redirectTo('/pages/review/review')`；复测页读取该摘要决定已连接模拟/离线变体；保存/不保存后 `reLaunch('/pages/home/home')`。
6. **五音档案 · 头部（26:496）**：暖绿摄影头图 + 自定义顶栏“体验记录 / 知心 ZHIXIN”；kicker `YOUR QUIET MOMENTS`、标题“你的五音档案”、固定五志分布 `思40% 喜20% 怒10% 悲10% 恐20%`；四项统计：`13 次 累计体验 / 3 次 本周体验 / 126 分钟 累计聆听 / 宫音 最常聆听`。保存本地新记录后累计/本周/累计分钟随之增加（如 14 次 / 4 次 / 136 分钟）。
7. **档案主记录（26:496 / 26:498）**：暖米面板首条记录默认样稿 `宫音《归心》· 10 分钟`，右上浅绿徽章“◎ 模拟数据”；日期时间 `2026/12/17 15:14–15:32`、副信息 `个性化定制颂钵 · 完成度 100%`、五音 meta；紧张曲线（复用下降线 SVG）、三端标签 `静息基线 5 / 紧张程度（0–10）/ 静默结束 2`、铜棕说明“本次紧张程度下降 3 分 · 本周平均下降 2 分”；更多记录列表含第二条离线样稿 `羽音《月色微光》· 20 分钟` 与本地新保存记录。
8. **体验心率与回放**：已连接模拟主记录显示“体验心率 bpm”+“重新回放本次心率”按钮；下方来源默认 `手环采集 · 15:14–15:32`（本地保存记录显示 `模拟记录 · 起止时间`）；心率曲线新 SVG `archive-heart.svg`，Y 轴 90/75/60，X 轴 15:14 / 体验前后心率变化 / 15:32；点回放按钮进入 `replaying=true`，来源变绿点+“历史回放 · 4倍速 0:19”，曲线上出现移动脉冲点，每 300ms 递增游标共 19 步约 5.7s 自动停止并恢复来源；再次点击可提前停止；页面隐藏/卸载清理定时器。
9. **未接入档案主记录**：若最新本地记录为离线保存，首条记录不显示模拟徽章/紧张/心率曲线，改显“未接入体征数据”与说明；点回放只 toast“本次未接入体征数据”，不启动计时器，不伪造图表。
10. **真实性/隐私边界**：档案底部明确“本地演示：档案、统计与曲线为模拟样稿，仅保存在当前设备，不上传云端。”原设计“登录后可跨设备同步”未照搬为已实现能力；所有新增/重写页面不再调用 `wx.request`、`utils/api.js`、`records-store`、`/api/reports`、`/api/review`、`/api/records`；旧 `utils/records-store.js`、旧播放器等未删除，保持兼容但新流程不用。
11. **导航/微信胶囊**：review/records 改 `navigationStyle: custom`，复用 `.proto-topbar` 并把顶栏文字显式设为奶油色以适配深色摄影背景；顶栏右侧品牌按 Batch1 避让规则位于胶囊左侧；官方模拟器无遮挡。

## 改动文件

- `songbo-miniprogram/pages/review/review.{js,json,wxml,wxss}`：重写为本地原型复测报告。
- `songbo-miniprogram/pages/records/records.{js,json,wxml,wxss}`：重写为本地原型五音档案/回放。
- `songbo-miniprogram/utils/prototype-records.js`（新增）：文案、Storage、报告/档案映射工具。
- `songbo-miniprogram/pages/listening/listening.js`：结束确认后 `redirectTo('/pages/review/review')`。
- `songbo-miniprogram/tests/prototype-listening.test.js`：结束路径断言改为 redirect 到 review。
- `songbo-miniprogram/assets/prototype/review-tension.svg`、`archive-heart.svg`（新增曲线样稿）。
- `songbo-miniprogram/tests/prototype-records.test.js`（新增）。
- `02_文档中心/04_设计与原型/原型改造/BATCH_05.md`（本文件）。
- AOCI 已由独立 `chore(aoci)` 提交维护：93→**95 条 Entry**，覆盖 98 个基线文件，本批修改/新增 12 条，治理对齐。

## 验证结果

| 检查 | 结果 |
| --- | --- |
| 全量 JS `node --check` | 通过，0 失败。 |
| 全量 JSON 解析 | 通过，0 失败。 |
| `node tests/prototype-records.test.js` | exit 0：已连接模拟报告、未接入离线变体、三选一反馈、默认门禁、同意勾选、保存/不保存、Storage 去重/统计递增、档案主记录与列表、回放定时器自动停止/手动停止、离线记录禁回放、无网络/旧 api 关键字全部通过。 |
| `node tests/prototype-listening.test.js` | exit 0：结束确认仍写本地摘要并 redirect 到 review。 |
| `node tests/hardware-routing.test.js`、`player-polling.test.js`、`profile-record-stats.test.js`、`prototype-shell.test.js`、`prototype-survey.test.js` | 均 exit 0。 |
| `git diff --check` | 提交前通过。 |
| `aoci status` / `aoci check` | 95 条 Entry 覆盖 98 个基线文件；治理已对齐；E 规模不符 0/95；C7+ 条目 S 覆盖 32/32。 |
| 微信开发者工具官方模拟器 | **通过**：在 `mvp-05-records` worktree 打开真实项目；①无会话默认进入 review 显示离线/未接入样稿并截图；②注入已连接模拟摘要进入 review 显示 5→2、模拟估计徽章、曲线与默认“不保存并返回”并截图；③实际点“更放松一些”chip 变深绿、点同意勾选变深绿、按钮变“保存并返回”并截图；④实际点保存后 return 首页，`wx.getStorageSync('songbo_prototype_reviews_v1')` 读到含 `feedback:'更放松一些', simulated:true, tensionBefore:5, tensionAfter:2` 的记录；⑤进入五音档案截图核对顶栏品牌、14次/4次/136分钟、模拟数据徽章、紧张曲线、心率区；⑥实际点“重新回放本次心率”来源变绿点“历史回放·4倍速0:19”，截图后等待自动停止，evaluate 确认 `replaying:false` 且恢复“模拟记录·21:48–21:53”；⑦`wechatide_logs` console errors 为空。 |

## 当前已知边界与待确认

1. **报告为固定样稿**：紧张程度 `5→2`、“下降3分/周均2分”、心率曲线、时间 15:14–15:32、8/13次等档案统计均来自原型固定演示/本地演示增量，不是实测数据，不具医疗/诊断意义；界面已用“模拟心率估计·仅供参考”“模拟数据”和底部本地演示小字提示。
2. **未接入真实体征**：离线变体明确不采集/不估算；即使已连接模拟，也只是按原型展示样稿，不生成真实 HRV/压力指标；不保存原始传感器数据（本来也没有）。
3. **档案回放**：是本地 UI 脉冲点+4倍速 19步计时样稿，不播放真实心率数据或音频，不是生理回放；来源标签已改为“模拟记录/手环采集”样稿并底部注明模拟。
4. **记录存储**：仅本机 storage `songbo_prototype_reviews_v1`，不登录、不跨设备同步、不上传；顶部 `14次/136分钟` 等是在默认样稿基础上加本地保存条数/10分钟的演示口径，不是真实历史统计。设计原稿“登录后可跨设备同步”未实现，页面 footer 采用诚实本地演示说明。
5. **旧记录能力**：原 `pages/records` 的账号记录列表、Canvas 张力/心率曲线、PDF 报告下载和 `pages/review` 的旧后端同步/保存逻辑已从原型默认页面替换；底层 `utils/records-store.js`、`utils/api.js`、旧 `pages/player` 等文件保留但新流程不调用。若后续需真实账号/报告功能，应以独立开关恢复并重新对接。
6. **音律/图表**：紧张/心率 SVG 为手绘原型样稿，不是动态数据可视化；未接入更多记录详情路由，列表点击暂无独立详情页，仅展示首条主记录详情（26:498 以首条+列表形态覆盖）。
7. **其它档案子页**：23 心率回放以主记录内联回放覆盖；24 趋势详情以主记录卡片+列表覆盖；未额外建独立路由。独立“更多记录详情/删除记录/导出”待后续确认。
8. **AOCI 已收尾**：本批 12 个受影响源码文件已通过机器签发批次更新，最终 95 条 Entry 覆盖 98 个基线文件，治理对齐；文档与素材不纳入前端语义索引。

## 下一批计划

Batch 6：补齐发现类独立子页（五音颂钵/自然之声/引导冥想/搜索/关于/五音小知识）或做最终全站走查与文档收尾；需按剩余时间/原型画框确认优先级，同时保持所有新页面纯本地演示口径。
