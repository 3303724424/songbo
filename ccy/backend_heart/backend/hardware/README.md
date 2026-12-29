# 当前项目的硬件接入

本次以 `03_硬件资料/songbo-miniprogram -硬件/ppg-service` 的 Cheez PPG 协议和信号处理为基础，接入现有 `backend_heart/backend`。没有复制交接项目的前端，没有替换现有音频库。

## 连接方式

当前实现是 **手环/PPG 模块 → Windows 电脑蓝牙或串口 → 本地后台 → 现有微信小程序**。
手机不直接连接 BLE；电脑充当硬件网关。该开发版本只支持一个活动 PPG 设备，不能用来区分多位同时使用者。

协议来自交接材料：设备名 `cheez_ble`，通知特征 `0000FFF2-0000-1000-8000-00805F9B34FB`；串口为 115200 波特。串口网关支持每行一个原始 PPG 数值，也支持三列 `ppg,hr,spo2`。单列模式由波形计算心率和 HRV，设备没有给血氧时血氧留空。其他二进制协议需另写适配器。

## 启动

首次安装（当前工作环境已安装）：

```powershell
cd D:\project\songbo\backend_heart\backend
.\.venv\Scripts\python.exe -m pip install -r requirements-hardware.txt
```

窗口一启动后台。更新代码后需重启旧后台；8005 被占用时先停止原来那个后台进程。

```powershell
cd D:\project\songbo\backend_heart\backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8005
```

窗口二启动硬件网关，打开电脑蓝牙与设备电源，佩戴传感器：

```powershell
cd D:\project\songbo\backend_heart\backend
.\.venv\Scripts\python.exe hardware\bridge.py --source ble
```

默认扫描唯一一个 `cheez_ble`。存在多个设备时用实际地址指定：

```powershell
.\.venv\Scripts\python.exe hardware\bridge.py --source ble --address "CC:00:09:13:07:27"
```

上面的地址来自交接材料，不保证是你当前设备的地址。串口接入则用下面的替代命令，将 COM5 改成设备管理器中的端口：

```powershell
.\.venv\Scripts\python.exe hardware\bridge.py --source serial --port COM5
```

两种采集方式只运行一种。不要同时启动原材料的 ppg_api、ppg_push 或串口绘图程序占用同一设备。网关断连会重试；后台重启后只发送最新数据，不重放积压包。

微信开发者工具打开原项目 `D:\project\songbo\songbo-miniprogram` 并重新编译。在原有问卷后的连接页，点击“连接手环” → “连接真实手环”。只有后台收到新鲜有效数据才显示成功。没有设备时可以明确选择“使用模拟手环演示”，或不连接手环。

电脑模拟器继续用 `http://127.0.0.1:8005`；手机调试需与电脑同一局域网，把现有 `songbo_api_base_url` 配成电脑局域网地址。`wx.setStorageSync` 在微信开发者工具调试器的 Console 中执行，不能在 PowerShell 中执行。局域网 HTTP 为本地调试方式，微信发布版仍需合规的 HTTPS 服务域名配置。

## 数据检查

打开 `http://127.0.0.1:8005/api/devices/ppg`：

- `connected`：近 3 秒内有有效 PPG 心率，且信号质量至少 60。
- `hrvReady`：HRV 窗口至少 30 秒且有效心搏数至少 20。
- `lastFrame`：心率、RMSSD、血氧、质量与来源；过期时为空。

网关 POST `/api/ppg/realtime`。默认仅允许本机写入；跨电脑采集需在后台与采集窗口均设置同一个 `SONGBO_PPG_TOKEN` 环境变量，并指定 `--url`。这是本地单设备网关协议，不是多用户设备绑定服务。

## 保留的体验流程

1. 不连接手环：只按问卷推荐，保留人声、颂钵和所选背景音，不伪造生理数据。
2. 模拟手环：保留原模拟演示数据与推荐流程，记录仍标记“模拟手环”。
3. 真实手环：使用独立 PPG 数据源；引导和校准颂钵播放期间采集基线，总基线窗口仍为 180 秒。引导不足 180 秒时颂钵与背景继续播放。
4. 正式播放每 180 秒进入 30 秒复测窗口。收集时不停止旧音频，窗口结束且有效数据足够才发布新推荐，沿用原播放器的交叉淡入淡出。数据不足保持原曲。
5. 用户选择的总体验时长仍包含引导与基线；结束后保存现有心率曲线与紧绷程度记录。未完成有效基线时不补造紧绷曲线。

## 算法迁入与修正

- 真实硬件使用心率 + HRV 的个人基线，稳健中心为中位数，尺度为 MAD、相对下限与绝对下限的最大值。心率尺度下限 3 bpm，RMSSD 下限 5 ms。
- 心率上升、HRV 下降定义为不利偏离，权重为 0.7/0.3。紧绷分沿用现有 0–10 表示方法；血氧仅记录，不直接决定紧绷分或拍频。
- 推荐采用联合偏离而非仅凭绝对心率或复测轮数。保留现有拍频音库：偏离大于 0.8σ 使用 theta，0.3–0.8σ 使用 alpha；其余结合问卷目标选择。它是项目工程映射，未把交接材料的 D0–D3 音库直接搬入，也未经真实用户效果验证。
- 修复 BLE 跨通知分行丢包；按实测有效采样率设计滤波；保留 RR 原始相邻关系计算 RMSSD，不把剔除伪影后的不相邻心搏硬拼起来。
- HRV 不足 30 秒不用于评估；陈旧、重复、异常范围和断连数据不参与基线/复测；断连不会自动切到模拟数据。
- COM5 的 SerialPlot 实测约 122 samples/s，但数据按约 3 秒批次送达。网关现在按样本序号重建 125 Hz 近似时间轴，并允许 6 秒无新批次后才判断连；这适配当前观察到的批次节奏。仍需实测设备输出是否会丢样、批间是否固定，以及据此校准心率/HRV。合成信号测试不能代替实机标定。

## 验证

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_hardware.py tests/test_ppg_signal.py tests/test_custom_flow.py tests/test_emotion.py -q
node ..\..\songbo-miniprogram\tests\hardware-routing.test.js
node ..\..\songbo-miniprogram\tests\player-polling.test.js
```

尚未对真实手环、手机蓝牙或实际音频混播做实机验收。需要现场验证佩戴后数据更新、拔下设备后状态变为未连接、180 秒基线以及复测期间音频连续性。
