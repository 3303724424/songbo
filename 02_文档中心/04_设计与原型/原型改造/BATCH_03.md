# Batch 03 · 设备与数据 / 你的五音方案（纯本地演示）

本批依据 OpenPencil 页 `26:322` 的画框 **`26:479` 未连接、`26:480` 选择手环底部弹层、`26:481` 已连接未同意、`26:482` 已连接已同意、`26:483` 你的五音方案**，重做现有 `pages/devices/devices` 与 `pages/plan/plan`。全部设备状态、电量、同意、同步与方案选择只驱动前端 UI 和 `globalData` 本地演示字段，不扫描蓝牙、不接硬件、不请求后端、不创建生理数据会话。

## 已完成

1. **集中本地配置**：新增 `utils/prototype-device-plan.js`，集中设备五状态所需文案、方案页文案、四个开场引导、三个时长指标、纯状态函数与供 Batch 4 接续的本地方案元数据。页面和测试只引用该模块，不把演示状态伪装成真实设备结果。
2. **设备与数据 · 未连接（26:479）**：新视觉为原型墨绿摄影头图 + 暖米面板；标题“连接智能手环”、说明“五音方案已按你的感受生成。不连接也不影响匹配。”；设备卡展示“智能手环 / 绑定后下次可自动连接 / 未连接”与“连接手环”；隐私说明完整显示原型两句；空勾选框；“同步手环，开始采集基线”为禁用观感（鼠尾草绿）；保留“暂不连接，继续（仍生成五音方案）”。
3. **选择手环底部弹层（26:480）**：点“连接手环”或已连接后的“切换连接方式”打开暗遮罩 + 底部米色圆角面板，顶部短横把手，三行：`智能手环 · 01    电量 86%`、`连接其他手环`、`取消`。点第一行执行本地连接；点“连接其他手环”只提示“本地演示仅提供模拟手环”；点“取消”或遮罩关闭。不调用系统蓝牙/扫码/设备 API。
4. **已连接 · 未同意（26:481）**：设备卡变“模拟手环 · 01 / 电量 86%   ·   下次自动连接 / 已连接（铜棕） / 切换连接方式”，标题改“已连接，继续使用”。勾选框仍空，同步按钮仍禁用观感；此时点击同步只 toast“请先勾选同意数据用途说明”，不写入 synced。
5. **已连接 · 已同意（26:482）**：点同意行切换为深绿实心勾选框与铜色对勾，按钮变深绿可操作态；再点同步仅写本地 `globalData.devices = {heartRate:false, connected:true, simulated:true, consent:true, synced:true, battery:86, dataMode:'simulated_device'}` 并 toast 说明不采集真实数据。重新选择设备会重置同意（consent=false），不沿用旧授权。
6. **跳过/不连接路径**：点“暂不连接，继续（仍生成五音方案）”写本地 `{heartRate:false, connected:false, simulated:false, skipped:true, dataMode:'local-demo'}` 并 `redirectTo('/pages/plan/plan')`，不进入旧真实硬件链路。
7. **你的五音方案（26:483）**：视觉为暖调五音摄影头图（复用仓库已有 `cover-focus-echo.jpg`）+ 暗渐变；标题 `宫音《归心》`、meta `主音 宫 · 辅音 羽 · C3 130.81 Hz`；三个半透明深绿时长卡“静息基线 3 分 / 五音声浴 10 分 / 静默收尾 5 分”；暖米面板“选择开场引导 / GUIDED INTRO”，四个等宽两列选项“晨光入林 / 月色沉湖 / 炉火暖居 / 随机组合”，默认晨光入林带铜金 ✓，点选互斥切换并回写本地 `globalData.plan`；原型固定匹配说明与 18/15 分钟设备口径；深绿主按钮“继续设置设备”；底部小字明确本地固定样稿属性。
8. **方案元数据**：`buildLocalPlanState` 输出 `demo:true, guideId, trackTitle:'宫音《归心》', bathMinutes:10, baselineMinutes: connected?3:0, closingMinutes:5, totalMinutes: connected?18:15, durationText, deviceConnected, realHardware:false, realHealthData:false`。仅用于本地后续批次接续，不代表算法或真实采集。
9. **完成页 CTA 接入**：`pages/survey/survey.js` 的 `openPlan()` 改为 `navigateTo('/pages/plan/plan')`，`openDevices()` 改为 `navigateTo('/pages/devices/devices')`；删除旧“下一批接入”两个 toast。问卷作答、固定完成样稿与草稿逻辑未改。
10. **导航与微信胶囊**：devices/plan 均改 `navigationStyle: custom`，沿用 Batch 1 `.proto-*` 顶栏布局：右侧品牌与搜索区为胶囊留位，居中标题按 `statusBarHeight` 绝对定位，返回按钮在左上。官方模拟器核对无重叠、无原生双导航。
11. **诚实演示标识**：设备页底部小字“本地演示：连接、电量和同步状态均为模拟，不读取真实手环或健康数据”；方案页底部小字说明方案、匹配理由、时长为原型固定样稿，不构成算法/诊断/疗效承诺。界面上的“模拟手环 · 01 / 电量 86%”是原型固定演示值。
12. **旧真实链路从页面移除**：`devices.js` / `plan.js` 不再 `require('../../utils/api')`，不含 `wx.request`、`openBluetoothAdapter`、`createBLEConnection`、`/api/devices`、`/api/session`、`/api/questionnaire-plan`。`utils/api.js`、`backend_heart/`、`player`、`review` 等未改；旧 `hardware-routing.test.js` 文件名保留但测试内容更新为新本地演示契约，并继续断言 `utils/api.js` 原 sourceMode 映射未坏。

## 改动文件

- `songbo-miniprogram/pages/devices/devices.{js,json,wxml,wxss}`：重做本地设备演示四状态与底部弹层。
- `songbo-miniprogram/pages/plan/plan.{js,json,wxml,wxss}`：重做本地五音方案与四项引导选择。
- `songbo-miniprogram/pages/survey/survey.js`：完成页 CTA 跳新本地 plan/devices。
- `songbo-miniprogram/utils/prototype-device-plan.js`（新增）：文案/纯状态/方案元数据。
- `songbo-miniprogram/assets/prototype/icons/watch-line.svg`（新增手绘线条手环图标）。
- `songbo-miniprogram/tests/hardware-routing.test.js`：重写为设备/方案本地演示测试 + api.js 映射回归。
- `songbo-miniprogram/tests/prototype-survey.test.js`：完成页 CTA 断言改为跳新本地页面。
- `songbo-miniprogram/utils/prototype-survey.js`：移除不再使用的 planNext/devicesNext 提示字段。
- `02_文档中心/04_设计与原型/原型改造/BATCH_03.md`（本文件）。
- AOCI 已由独立 `chore(aoci)` 提交维护：86→**87 条 Entry**，覆盖 90 个基线文件，本批修改/新增 13 条，治理对齐。

## 验证结果

| 检查 | 结果 |
| --- | --- |
| 全量 JS `node --check` | 通过，0 失败。 |
| 全量 JSON 解析 | 通过，0 失败。 |
| `node tests/hardware-routing.test.js` | exit 0：纯状态、电量/同意、重置同意、未同意拦截、同步仅写本地、跳过重定向、方案四选一、设备连接影响 15/18 本地元数据、无网络/硬件关键字、api.js sourceMode 映射均通过。 |
| `node tests/player-polling.test.js` | exit 0（播放器未改）。 |
| `node tests/profile-record-stats.test.js` | exit 0。 |
| `node tests/prototype-shell.test.js` | exit 0（五入口不变）。 |
| `node tests/prototype-survey.test.js` | exit 0（完成 CTA 改为跳新本地 plan/devices）。 |
| `git diff --check` | 提交前通过。 |
| `aoci status` / `aoci check` | 87 条 Entry 覆盖 90 个基线文件；治理已对齐；E 规模不符 0/87；C7+ 条目 S 覆盖 22/22。 |
| 微信开发者工具官方模拟器 | **通过**：在 `mvp-03-device-plan` worktree 打开真实项目，实际点击/调用验证：①设备未连接首页截图核对；②点连接手环弹出三行底部弹层并截图；③点模拟手环连接后标题变已连接、按钮禁用并要求同意；④点同意后实心勾选、同步按钮深绿，实际点同步后 `globalData.devices` 为本地 `simulated:true, consent:true, synced:true, heartRate:false`；⑤重新加载方案页，修正引导选项为两列 2×2 后截图核对，调用 `selectGuide('moon')` 后仅月色沉湖选中且 `globalData.plan` 更新、无设备 totalMinutes=15；⑥实际点“继续设置设备”成功导航到 `pages/devices/devices`；⑦`wechatide_logs` console errors 为空。 |

## 当前已知边界与待确认

1. **不接真实硬件/后端**：当前设备连接仅模拟手环 `01`，电量 86% 为原型演示值；不同时实现多设备扫描或真实蓝牙，入口“连接其他手环”只说明本地演示限制。`globalData.devices.heartRate` 始终为 false，不伪造真实心率。后续真实链路要重新接入时以产品确认和独立开关启用，本次未删除 `utils/api.js`。
2. **同步后去向**：本批点同步只记录本地模拟状态并 toast；播放器采集/静息基线页面属 Batch 4，尚未接入真实或模拟播放流程，因此不会自动跳旧 player。
3. **方案页是固定样稿**：宫音《归心》、主音宫/辅音羽、C3 130.81 Hz、匹配说明与 3/10/5、18/15 分钟均按原型固定展示；**未随 Batch 2 所选的 20/40 分钟等改变**，属于已登记的待确认点：需确认方案页是否应动态反映问卷时长（尤其午休 40 分钟全程与 22 分钟声浴口径），或始终保持原型默认 10 分钟样稿。
4. **不构成医疗/算法承诺**：界面说明数据不用于医疗诊断；不进行心率采集、HRV 计算、压力/疗效判断或 AI 推导；仅展示本地模拟设备状态和固定方案。
5. **演示标识**：设计稿未包含底部演示小字；为符合纯前端本地演示边界，两页各加一行小号说明。若产品确认正式演示标识文案，可统一移入 `PENDING_COPY.md` 定稿。
6. **流程重复进入**：完成页可分别进入 plan 或 devices；plan 底部进入 devices；devices 同步/跳过不跳旧页。Batch 4 接入 player 后需统一回退栈与“已同步/未连接”会话状态。
7. **AOCI 已收尾**：本批 13 个受影响源码文件已通过机器签发批次更新，最终 87 条 Entry 覆盖 90 个基线文件，治理对齐；文档与素材不纳入前端语义索引。

## 下一批计划

Batch 4：播放器主视觉、颂钵音轨/引导、本地播停与静音/音量、聆听进度、连接手环时模拟基线与五音声浴/静默收尾状态；不请求后端 session、不采集真实心率；保留旧 `player-polling` 兼容或按新原型重构并更新测试。
