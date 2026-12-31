# 五音颂钵体验系统 · 后端（当前版本）

> v1.0.0 / 推荐契约4.1.0 / 2026-12-30 技术文档修订
> 本目录 backend_finally/backend 为当前实现目录。外层 app 与 _legacy 不作为当前推荐算法依据。

## 启动
在本目录执行：
```powershell
python -m pip install -r requirements.txt
./start_real_band.ps1
# 或
python -m uvicorn app.main:app --host 127.0.0.1 --port 8005
```
体验端 http://127.0.0.1:8005/ ，管理页 /admin，在线 API /docs，健康 /api/health。真实 cheez_ble 需要正常 Windows 用户开启蓝牙；模拟模式用于软件演示，不能当人体数据。

## 当前流程
绑定/连接手环 → 模式 A 完整八题或模式 B 此刻目的与感受 → 180 秒采集 → 五音百分制加权排名 → 紧绷度播放参数 → 40 分钟六阶段三音轨 → 用户反馈与体验报告。演示时长30/120秒。状态 wait_device/questionnaire/baseline/recommend/playing/report，切换时可能 transition。

## 数据来源与推荐
真实 BLE ADC、HR、硬件 HRV（默认125 Hz，第三列不是血氧）；ADC 经 RRest v3 Python 适配得到 BR，经独立 PPG-PRV 算法提供对照。硬件 HRV 未确认 RMSSD 定义，仅暂代兼容字段；SpO2 未接入。真实 BLE 不模拟补帧。体动本期仅预留，不采、不算、不调用。
| 推荐维度 | A | B |
|---|---:|---:|
| 完整问卷 |60%|0|
| 目的/感受 |0|25%/20%|
| HR |10%|15%|
| HRV |8%|12%|
| BR |7%|8%|
| 六气 |10.5%|14%|
| 时段 |4.5%|6%|
按 weighted_score.py 百分制查表加权排序；缺 HRV/BR 权重并入已有 HR。旧 wuyin 乘法权重不是当前选音算法。紧绷度独立，用 HR/HRV 相对个人基线变化配合问卷；只调整起始音量、留白。模式 B 的紧绷度仍兼容旧算法，未单独验证。

## 播放和报告
音频库 data/audio_library.json，素材 data/uploads；当前索引中两条 voice、无 bowl 条目，实际可播资产以文件存在及 catalog 为准。auto 优先库音源，缺失用合成钵音占位；背景+颂钵+引导语音三轨。真实报告显示已测指标，SpO2 和静息度缺失保持 null。现有总分代码仍依赖静息度，缺失时严格真实模式总分为空；依赖静息度的自适应状态也不完整。本次文档修订未改代码，不宣称已实现无体动总分与全自适应。

## 文档
**从 [当前技术文档索引](docs/00_当前版本技术文档索引.md) 开始。**
- [总技术链路](docs/对应关系_生理指标_五音_紧绷程度_颂钵音频.md)
- [设备接入](docs/设备接口对接.md)、[BLE](docs/BLE_cheez_ble.md)、[生理链路](docs/生理链路对接说明.md)、[RRest 呼吸率](docs/PPG呼吸率_RRest_v3.md)
- [双模式权重](docs/双模式加权评分说明.md)、[紧绷度](docs/紧绷程度算法说明.md)
- [三音轨与自适应](docs/三音轨与自适应播放.md)、[音频接口](docs/颂钵音频接口.md)、[体验报告](docs/体验报告与效果评价.md)
- [HTTP API](docs/接口文档.md)、[接入预留](docs/接入预留说明.md)、[体动预留](docs/体动算法说明.md)、[测试清单](docs/测试与待验证清单.md)
旧文档参阅 docs/legacy_20261230_before_review/，原论文和许可保留。

## 代码结构
```text
app/api/                  路由、字段模型
app/core/weighted_score.py 双模式主推荐
app/core/ppg.py            PPG/PRV
app/core/respiration_rrest.py + respiration_stability.py  BR
app/core/phy.py + tension.py 个体基线、紧绷度
app/core/activity.py       体动预留
app/core/adaptive.py       自适应预留依赖（缺体动时分类不可用）
app/core/three_track.py + bowl_synth.py 三轨组合、模拟音
app/services/ble.py        设备接收
app/services/session.py    会话、推荐、播放
app/services/report.py     体验报告
app/static/                体验端、管理端
data/                      文件型数据、音频、会话
tests/                     功能测试
```
测试：python -m pytest -q tests。当前系统为研究原型，真实测量精度、选音有效性需实验验证；非医疗诊断/治疗系统。

## 微信小程序联调

从本目录把依赖装到用于联调的 Python 环境，再启动端口 8005。小程序继续使用原来的服务地址。

```powershell
Set-Location D:\git\songbo\backend
..\backend_heart\backend\.venv\Scripts\python.exe -m pip install -r requirements.txt
Set-Location ..\backend_heart\backend
.\scripts\run.ps1 -Task dev -Port 8005
```

打开 `http://127.0.0.1:8005/api/health`，其中 `algorithm` 应显示 `ccy`。电脑上的微信开发者工具可以直接用这个地址。真机调试时启动命令加 `-Lan`，小程序使用电脑的局域网地址。

USB 采集网关继续推送到 `/api/ppg/realtime`。选模拟手环时，`ccy` 生成带模拟标记的数据。选真实手环时，基线需要足够的新鲜采样。PDF 依赖本机 WPS、Word 或 LibreOffice。

