# cheez_ble 真实手环接入

目标设备：cheez_ble，MAC CC:00:09:13:07:27。后端使用 Bleak 安装的 Windows WinRT 绑定连接并枚举可通知/指示的 GATT 特征，只接收成功解析为三列的通知。

## 启动

在 Windows 正常登录用户的 PowerShell 中进入本目录的上一级（包含 app、requirements.txt 的 backend 目录）：

```powershell
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8005
```

打开 http://127.0.0.1:8005/ ，开始体验，默认选择真实手环 cheez_ble，设置实际 PPG 采样率及 HRV 定义后点击连接。蓝牙必须在系统设置中开启，手环应保持广播，避免同时被其他手机或软件占用。不需要网页端 Web Bluetooth。

若连接失败，先在正常登录的 Windows 用户 PowerShell 中运行 `python -m app.services.ble --seconds 10`，它将展示 GATT 通知特征 UUID 和前 20 个实际通知的字节内容（不会生成模拟数据）。测试时不同时运行网页采集，避免争用手环。

## 数据合同及限制

- 设备三列：`ADC,HR,HRV`，例如 `1234,75,35`（示例值，非实测）。
- 已根据实际通知确认使用 ASCII CSV 换行拼接模式（默认），通知特征 UUID 为 0000fff2-0000-1000-8000-00805f9b34fb；支持一条记录跨通知分片，以及一条通知包含多条记录。仍可手动选择完整包模式。
- 固件未贴皮肤时 HRV 保持预设值 100。请在正确佩戴后开始采集；当前协议没有独立佩戴状态字段，所以单个 100 不能可靠区分预设值与真实测量值。
- HR 直接进入现有心率字段；系统功能测试暂采用第三列硬件 HRV，默认假设单位为 ms，映射至既有 rmssd 接口（`hrvSource=device_hrv`），并保留 `deviceHrv` 原值。尚未确认硬件指标定义、单位及准确性，不能等同于已经验证的 RMSSD。每批超过半数记录的 HRV 必须有效且非 100，才使用有效值的中位数，否则评分输入为 null；真实的 100 也可能被保守排除。硬件 HRV 不进入 SpO2。
- 固件已确认 125 Hz，真实模式默认采用此采样率。ADC 原样进入最近 60 秒缓存，至少 30 秒波形后用 Butterworth 带通滤波、双极性脉搏峰检测、亚采样峰定位、异常间期剔除及质量判定，从相邻有效脉搏间期计算 RMSSD（ms）、SDNN 和 pNN50。结果仅作独立对照，位于 `ppgHrv`，不替代硬件 HRV。
- ADC 接收速率与配置采样率相差超过 15% 时暂停计算并重新缓存。由于协议没有逐样本时间戳或序号，不能完全排除丢样，因此这是研究用 PPG 脉率变异性（PRV）估计，不等同于 ECG 临床 HRV。
- 有效硬件 HRV 和心率可直接进入真实基线，无需等待 PPG 波形窗口；独立按原有呼吸算法估算 BR。
- 每秒最多生成约一个 band 生理帧。真实模式不填充模拟数据，也禁止回放。基线需实际有效帧达到预计时长的 75% 且最近帧未过期；断开时不会用假帧补足。
- 设备未提供血氧、体动时为 null；真实报告不使用演示默认值，完整指标不足时总分不显示。
- 正常 Windows 用户已现场验证 GATT 通知和连续采集；自动化进程没有 GATT 访问权限。界面显示连接状态、收到的记录数及最新值，失败可重试或调整帧格式。

## 接口

POST /api/sessions/{id}/ble/connect

```json
{"fs": 125, "hrvUnit":"ms", "framing":"line", "characteristic":"0000fff2-0000-1000-8000-00805f9b34fb"}
```

GET /api/sessions/{id}/ble/status：连接、特征、包数、最后数据时间及错误。POST /api/sessions/{id}/ble/disconnect：断开。GET /api/sessions/{id}/vitals：最新指标与基线帧数。

## 2026-12-30 修订：当前使用范围
GET /api/sessions/{id}/ble/waveform 返回最近8秒实际 ADC（接收停止时空数组），不返回模拟或陈旧波形。BR 通过 RRest v3 三路融合及5秒时序验证；历史显示值不参加评分。体动与静息度仅预留，不采集、不调用 /activity；SpO2 同样缺失。真实 BLE 报告缺静息度时现代码总分为空，不能填假值或称无体动新权重已实现。既往现场验证记录保留，但不代表本次文档修订重新验证了实际设备。
