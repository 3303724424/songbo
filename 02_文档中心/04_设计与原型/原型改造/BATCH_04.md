# Batch 04 · 本地原型播放器（等待信号 / 静息基线 / 五音声浴 / 静默收尾 / 结束确认）

本批按 OpenPencil 页 `26:322` 的画框 `26:484` 等待信号、`26:485` 静息基线、`26:486` 声浴开始、`26:487` 暂停聆听、`26:488` 声浴进行中、`26:489` 五音声浴、`26:490` 静默收尾、`26:491` 结束确认，新增独立的纯本地原型播放器 `pages/listening/listening`。旧 `pages/player/player` 与 `utils/player-visuals`、旧单飞轮询测试保持原样不删除，便于未来重新接真实链路；新原型流程只进入 `pages/listening/listening`，不触碰旧后端会话/问卷接口/蓝牙/真实体征。

## 已完成

1. **新本地路由**：`app.json` 增加 `pages/listening/listening`；`devices` 页同步成功改为 `navigateTo('/pages/listening/listening')`，跳过改为 `redirectTo('/pages/listening/listening')`。旧 `pages/player/player` 保留为兼容历史路由，不在新流程默认路径中。
2. **集中纯状态机 `utils/prototype-listening.js`**：
   - 三阶段固定原型时长：`baseline 180s`、`bath 600s`、`closing 300s`；
   - `initialState({connected, guideId, volume})`：有模拟手环从 1/3 静息基线开始；无手环直接 2/3 五音声浴（跳过基线）；
   - `advance(state, deltaSeconds)` 时间推进、阶段自动转换、收尾完成；`toggleRunning` 播停；`cyclePhase` 手动切换阶段；`shouldPlayAudio` 阶段音频策略；`setVolume`；`buildEndSummary` 生成本地摘要；
   - `deriveView` 计算页面展示：标题、副标题、BPM、右侧心率状态、状态句、进度百分比、已用/剩余时间、引导信息与确认弹窗文案。
3. **主视觉与排版**：深绿底 + 暖碗摄影背景（复用仓库既有 `assets/cover-morning-light.jpg`，加暗绿叠层与暖色径向光）；顶栏“体验进行中 / 知心 ZHIXIN”、返回圆钮；居中大号衬线阶段标题；固定副标 `宫音《归心》 · 主音 宫 · 辅音羽 · 自然声`；输出胶囊“外放”；半透明深绿心率卡；细进度条与圆点；时间行 `00:12 / 2 / 3 · 五音声浴 / 剩余 09:48`；三圆控制（引导、主播放暂停、切换声音）；米色主按钮“结束体验”与描边“音量”按钮。
4. **等待信号 → 基线**：有模拟手环进入时前 3 个本地秒 `waiting=true`，BPM 显示 `—`，右文案“正在连接 / 等待心率信号”，底部“等待手环信号”；3 秒后显示 `73 bpm`、右文案“手环已连接 · 模拟 / 静息基线采集中”，底部“正在采集基线，请安静休息”。全部为固定演示值，不读取传感器。
5. **五音声浴**：基线到达 180 秒或手动切换进入 `2 / 3 · 五音声浴`，初始 `72 bpm`，状态“静息基线已建立，开始聆听《归心》”；进行中按 72→71→69 的固定演示趋势与“正在聆听 · 宫音《归心》”；`togglePlay` 后主按钮三角、状态“《归心》已暂停，轻触播放键继续”；恢复后继续计时与播放状态。
6. **静默收尾**：声浴 600 秒或手动切换进入 `3 / 3 · 静默收尾`，显示 `67 bpm`、右次行“静息基线 73 bpm”、状态“声浴已结束，静静感受余韵”；示例音频自动暂停停止；300 秒后置 `finished=true, running=false` 并 toast 本地完成提示。
7. **无设备跳过**：未连接/跳过设备时直接显示 `2 / 3 · 五音声浴`，BPM 为占位 `--`，右文案“未连接手环 · 跳过基线 / 仅聆听 · 不采集心率”，底部说明已跳过基线开始聆听；不伪造 BPM。`cyclePhase` 在无设备时只在 bath↔closing 间循环。
8. **手动切换阶段**：按原型标注“点击 · 切换阶段”，点时间行/阶段文字触发 `cycleStage()`：有设备 1/3→2/3→3/3→1/3；无设备 2/3↔3/3。便于本地演示跨阶段走查，不必真实等待 18 分钟。
9. **本地示例音频**：新页面直接使用一个 `InnerAudioContext` 循环 `/assets/singing-bowl-preview.wav`，非静默阶段运行/恢复时播放，暂停、进入静默收尾、页面隐藏、结束确认、卸载时暂停；`onUnload` destroy；`onShow` 若隐藏前仍在运行则恢复计时与音频。不创建多音轨或声称真实五音录音。
10. **音量、引导、切换声音、输出提示**：
    - 音量按钮打开深绿小面板，`slider 0–100` 改本地 `volume` 并同步 `audio.volume`；点面板标题“音量（点此收起）”或底部按钮可收起；
    - 左小圆钮切换本地“开场引导”玻璃卡片，显示当前 plan `guideId` 对应名称与原型引导句，默认隐藏；
    - 右小圆钮在颂钵/自然声展示模式切换并 toast 说明同一本地示例音频；
    - 输出胶囊“外放”点按只提示本地演示，不改真实路由。
11. **结束确认弹层**：点“结束体验”停表并暂停音频、压暗背景，显示米色圆角弹窗：铜棕叶线图标、标题“结束体验”、两行“确定结束本次体验吗？结束后将记录本次感受。”，底部分隔双按钮“继续体验”（深绿）/“结束”（铜棕）。点“继续体验”仅在原状态仍运行时恢复计时与音频；点“结束”写 `globalData.session` 与 `lastPrototypeSession` 的本地摘要（`demo:true, source:'local-prototype-player', mode:'local-demo', trackTitle, guideId, phaseId/Title, elapsedSeconds, connected/simulatedDevice, finished, heartRateRecorded:false, backendSessionId:null`），toast“本次体验已记录（本地演示）”，返回/回首页；等待 Batch 5 复盘/记录页接入。
12. **诚实边界标识**：页面不出现 `wx.request`、`utils/api`、`/api/sessions`、`/api/questionnaire-plan`、蓝牙 API；所有 BPM 仅 UI 模拟值；底部无额外真实测量标识文字但核心文案明确“模拟”“不采集心率”，本地结束摘要记录 `heartRateRecorded:false`。旧 `player-polling` 测试未改且继续通过。

## 改动文件

- `songbo-miniprogram/app.json`：注册新本地播放器路由，旧 `player` 保留。
- `songbo-miniprogram/pages/listening/listening.{js,json,wxml,wxss}`（新增）：本地原型播放器页面。
- `songbo-miniprogram/utils/prototype-listening.js`（新增）：播放器文案、阶段配置、本地状态机、BPM 推导、结束摘要。
- `songbo-miniprogram/assets/prototype/icons/heart-line.svg`、`speaker-line.svg`、`leaf-line.svg`（新增小图标）。
- `songbo-miniprogram/pages/devices/devices.js`：同步成功→新播放器、跳过→新播放器。
- `songbo-miniprogram/tests/prototype-listening.test.js`（新增）：纯状态机、页面运行时、定时器、音频、弹层与边界。
- `songbo-miniprogram/tests/hardware-routing.test.js`：设备同步/跳过目标改为新本地播放器。
- `02_文档中心/04_设计与原型/原型改造/BATCH_04.md`（本文件）。
- AOCI 已由独立 `chore(aoci)` 提交维护：87→**93 条 Entry**，覆盖 96 个基线文件，本批修改/新增 9 条，治理对齐。

## 验证结果

| 检查 | 结果 |
| --- | --- |
| 全量 JS `node --check` | 通过，0 失败。 |
| 全量 JSON 解析 | 通过，0 失败。 |
| `node tests/prototype-listening.test.js` | exit 0：阶段配置/时间格式、等待信号、基线→声浴→收尾→完成、BPM 演示序列、无设备跳过、循环切换、音量钳制、结束摘要、页面定时器、音频播停/销毁、隐藏恢复、音量、引导、切换声音、结束确认取消/确认均通过。 |
| `node tests/hardware-routing.test.js` | exit 0：设备同步→navigateTo listening、跳过→redirectTo listening。 |
| `node tests/player-polling.test.js` | exit 0（旧播放器未改，兼容保留）。 |
| `node tests/profile-record-stats.test.js`、`prototype-shell.test.js`、`prototype-survey.test.js` | 均 exit 0。 |
| `git diff --check` | 提交前通过。 |
| `aoci status` / `aoci check` | 93 条 Entry 覆盖 96 个基线文件；治理已对齐；E 规模不符 0/93；C7+ 条目 S 覆盖 27/27。 |
| 微信开发者工具官方模拟器 | **通过**：在 `mvp-04-player` worktree 打开真实项目；注入模拟已同步设备并 reLaunch 新播放器，截图核对深绿主视觉/心率卡/进度/控制；观察 3 秒后 BPM 由 `—`→`73`；实际点阶段文字切到五音声浴（72 bpm、2/3、剩余10:00），实际点主按钮进入暂停（三角图标/暂停状态句）；实际点音量显示滑块；实际点结束体验弹出原型确认框，点“继续体验”关闭；再次打开点“结束”返回首页并写 `globalData.session` 为本地摘要（`heartRateRecorded:false`、`backendSessionId:null`）；再次以未连接状态进入验证直接 2/3、BPM `--`、未连接/仅聆听文案；`wechatide_logs` console errors 为空。 |

## 当前已知边界与待确认

1. **背景素材**：新播放器复用 `cover-morning-light.jpg` 并加暗绿暖光叠层，不是原型画框中逐像素的金色铜钵俯拍波纹图；后续若提取/提供该主视觉原片可仅替换背景素材不改状态机。
2. **BPM 与心率**：全部为固定演示值（73/72/71/69/67），仅驱动 UI；没有采集、没有 HRV、没有医疗判断；`globalData.devices.heartRate` 保持 false，结束摘要 `heartRateRecorded:false`。等待信号只持续前 3 个本地秒，无真实重连/失败态。
3. **音频**：仍为通用 `singing-bowl-preview.wav` 循环示例，非真正 10 分钟声浴、非真实五音多音轨；静默收尾停止播放。右小圆钮切换声音仅为展示模式+toast，不提供真实不同录音；输出胶囊仅提示。
4. **阶段时长**：遵循原型 3/10/5 分钟，完整体验需真实等待 18 分钟；本地演示可用点阶段行手动循环。未与 Batch 2 自选 20/40 分钟或 Batch 3 静态方案数字动态绑定，仍按固定原型样稿，待产品确认。
5. **引导字幕**：左小圆钮提供本地引导卡片（原型引导句），默认隐藏；未实现逐句滚动字幕/语音引导/多语言；引导选择取 `globalData.plan.guideId`，缺省晨光入林。
6. **结束后的流程**：目前写本地 `globalData.session`/`lastPrototypeSession` 并返回；Batch 5 复盘/记录页尚未接入，不跳旧 `review`；`beforeLevel/afterLevel` 留空，不伪造前后测量。
7. **旧播放器兼容**：旧 `pages/player/player`、`utils/player-visuals` 与旧 `player-polling` 测试保留不动；新流程不经过旧后端/硬件链路，未来真实联调需明确恢复开关，不在本批范围。
8. **AOCI 已收尾**：本批 9 个受影响源码文件已通过机器签发批次更新，最终 93 条 Entry 覆盖 96 个基线文件，治理对齐；文档与素材不纳入前端语义索引。

## 下一批计划

Batch 5：按原型记录/复盘与「我的」剩余子页实现本地历史列表、体验详情、前后自评与收藏联动；读取 `lastPrototypeSession`/本地 storage 演示记录，不向旧后端拉取；同时把结束确认“记录本次感受”接到本地复盘页。
