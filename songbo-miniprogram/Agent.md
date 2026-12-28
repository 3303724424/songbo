# 钵语知心小程序 · 工程交接与 Agent 协作说明

> 更新时间：2026-12-28。适用于 `qianduan` 分支当前 V5 三阶段流程版本；下方旧 README 若与该说明冲突，以本文件和当前源码/测试为准。

## 当前版本

- 技术栈：原生微信小程序，无 npm 运行时依赖；页面 JS/WXML/WXSS/JSON，逻辑 CommonJS。
- 主流程：`首页「开始匹配」→ 设备与数据 → 五音问卷 Q1–Q8 + 时长 → 匹配完成页 → 你的五音方案 → 聆听 → 复测 → 返首页/档案`。
- 三阶段流程条已统一：**设备准备（设备页，第1段）→ 五音匹配（问卷/时长/完成页，第2段）→ 方案确认（方案页，第3段）**。共享样式在 `styles/prototype.wxss` 的 `.onboarding-steps`；已完成暖金、当前铜棕、未到浅米，三段均有文字标签。
- 已合入远端“手环改动”：设备页运行时文案为“选择是否连接手环，然后填写问卷。”/“继续填写问卷”，支持模拟手环与本机硬件采集服务；连接/同意/确认仍都属于第1阶段，确认后进入下一阶段，不是同一页点三次。
- 档案页合并后采用远端“手环改动”的真实体验记录库：每条记录来自 `utils/records-store`（后端或本机真实保存），卡片按钮“下载体验报告 PDF”→`downloadReport`→加固后的 `utils/report-download.js`（`%PDF-`校验、写文件、`wx.openDocument`）。`utils/archive-report.js` 为旧原型本机档案适配器保留给复用；不再宣称旧纯本机样例列表仍是当前主界面。
- 数据诚实边界：真实体验记录仅展示实际保存的曲线/反馈，数据不足显示暂无曲线；旧原型档案若经适配器导出，缺失字段仍留空不伪造。
- 问卷/方案 5 处批注：首页圆形玻璃搜索入口、方案叶脉 SVG、问卷全题型响应式舒展、复测标题/主按钮层级、设备三阶段进度与文案。

## 关键文件

| 路径 | 责任 |
|---|---|
| `app.json/app.js/app.wxss/app.wxss` | 路由、启动水合、全局样式 |
| `pages/devices/` + `utils/prototype-device-plan.js` | 设备三态、弹层、同意门禁、引导/按钮文案 |
| `pages/survey/` + `utils/prototype-survey.js` | 八题问卷、Q7不适筛查、Q8试听、时长、完成后端调用 |
| `pages/plan/` | 最新版个性化方案页、开场引导/背景声、三阶段第3段 |
| `pages/listening/` + `utils/prototype-listening.js` | 本地聆听状态机、音量/结束确认、完成度 |
| `pages/review/` + `utils/prototype-records.js` | 复测保存、本机档案、历史回放 |
| `pages/records/` + `utils/archive-report.js` + `utils/report-download.js` | 选中记录、适配PDF请求、写文件打开 |
| `styles/prototype.wxss` | 共享原型视觉与三阶段进度组件 |
| `backend_heart/backend/app/report_template_pdf.py` | 五音模板填充、可选 `displayTone`、缺失字段占位 |
| `tests/*.test.js` | Node 内置测试 + 轻量 wx/Page fixture |

## 验证

在仓库根目录执行：

```powershell
node --test songbo-miniprogram/tests/*.test.js
```

当前 **40/40 通过**。覆盖历史原型页、PDF下载器(8)、档案适配(5)、档案页入口(5)、设备时序文案(2)、三阶段贯通(4)等。

后端 MOCK 可选；PDF下载/全流程需要本地 MOCK 服务运行在 `127.0.0.1:8005`：

```powershell
cd backend_heart/backend
python -m scripts.mock_data serve --port 8005 --reset
```

后端专项：`python -m scripts.mock_data drive --scenario all` 15/15、`smoke` 62/62、`pytest -q tests/test_mock_data.py` 8 passed；全量 pytest 历史基线仍有3项硬件/旧字段失败（PPG信号2+旧 simulator 断言1），不是 MOCK/前端引入。

## Agent 注意

- 修改前先读当前测试；保持设备前置、三阶段统一、PDF不伪造数据等既定约束。
- 真机主流程需运行 MOCK；保存一次体验会增本地档案。用 `wx.clearStorageSync()` 只清测试存储，不要清仓库文件。
- 小程序不依赖 `_build_assets`；视频/对比页面制作脚本在工作区父级 `_build_assets/e2e_video`，非前端运行时依赖。本轮本地合入`origin/qianduan`的`0c5c842 手环改动`及合并提交`b5f047f`，冲突2文件按远端真实体验记录实现解决，并更新过时测试断言。
- 不提交密钥/凭据；本次及历史构建从用户环境读取凭据且不打印。
- 只维护 `qianduan`；除非用户明确要求，不推送 `main`、不强推。提交前 `git diff --check` 并跑46项测试。
