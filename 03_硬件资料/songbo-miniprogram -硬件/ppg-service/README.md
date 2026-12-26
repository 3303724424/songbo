# PPG 心率 / HRV 实时服务

基于 Cheez STM32 + BLE 脉搏传感器的数据采集、心率与 HRV 计算、HTTP 接口服务。

## 环境

- Windows 10/11（蓝牙连接必须是 Windows 本机，不支持 Linux 服务器直连设备）
- Python 3.10 及以上
- 已安装 [uv](https://docs.astral.sh/uv/)：`pip install uv`

## 三步跑起来

```powershell
# 1. 装依赖（按 uv.lock 锁定版本，保证和别人环境完全一致）
uv sync

# 2. 启动服务（蓝牙）
uv run python ppg_api.py --source ble

# 3. 浏览器打开接口文档
# http://127.0.0.1:8765/docs
```

走串口的话：

```powershell
uv run python ppg_api.py --source serial --port COM5
```

## 接口

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 设备状态、已接收行数 |
| GET | `/api/latest` | 最新一帧心率/HRV，立即返回 |
| GET | `/api/stream` | SSE 持续推送，每秒一帧 |
| WS | `/ws` | WebSocket 持续推送 |
| GET | `/api/wave?seconds=10` | 最近 N 秒原始 PPG 波形 |
| GET | `/api/session?seconds=60` | 阻塞采集，返回标准 HRV 报告 |

返回示例：

```json
{
  "ts": 1796367247.345,
  "state": "ok",
  "hr": 82.6,
  "hrv": {"rmssd": 172.5, "sdnn": 198.2, "pnn50": 73.3, "beats": 16, "window_sec": 20.7},
  "device": {"hr": 75, "spo2": 100},
  "signal": {"quality": 70, "ppg_mean": 302.7, "ppg_pp": 84, "fs_eff": 128.7},
  "rows": 2662
}
```

字段说明：

- `state`：`warming_up`（启动后前 8 秒）/ `ok` / `no_signal`
- `hr`：由原始波形计算的心率，单位为 bpm
- `hrv.rmssd` / `sdnn` / `pnn50`：HRV 指标，单位为毫秒 / 毫秒 / 百分比
- `signal.quality`：0–100，**低于 40 的数据不建议使用**
- `signal.ppg_pp`：波形峰峰值，低于 300 说明传感器没贴好

## 客户端读取

```python
import httpx, json

# 轮询
print(httpx.get("http://127.0.0.1:8765/api/latest").json()["hr"])

# 流式
with httpx.stream("GET", "http://127.0.0.1:8765/api/stream") as r:
    for line in r.iter_lines():
        if line.startswith("data: "):
            frame = json.loads(line[6:])
            print(frame["hr"], frame["hrv"]["rmssd"])
```

## 把数据推给别人

如果对方后端在云服务器，主动推送（蓝牙只能本机取数）：

```powershell
uv run python ppg_push.py --url http://对方地址/api/ppg/realtime --token 密钥
```

断网时最多缓存 600 帧，恢复后自动补传。

对方需要实现的接收接口：`POST /api/ppg/realtime`，Header 带 `X-Token`，Body 即上面那一帧 JSON。

## 文件说明

| 文件 | 作用 |
|---|---|
| `ppg_engine.py` | 采集 + 滤波 + 峰值检测 + HRV 计算（核心算法） |
| `ppg_api.py` | FastAPI 服务，对外提供接口 |
| `ppg_push.py` | 数据上行推送，带断线重传 |
| `ppg_recorder.py` | 蓝牙录制 CSV 的小工具 |
| `pyproject.toml` / `uv.lock` | 依赖定义与锁定版本 |
| `requirements.txt` | pip 用户的备用安装方式 |

## 常见问题

**扫不到 cheez_ble**：模块绿灯常亮说明已被别的设备占用（比如插着 USB 蓝牙接收器），拔掉后灯闪才在广播。

**`ppg_pp` 上不去**：传感器要压在有脉搏的位置，指腹稍用力按住，保持 10 秒以上。

**端口被占用**：`uv run python ppg_api.py --port-number 8766`。

**HRV 数值很大**：少于 30 秒的数据算不出可信的 RMSSD，且手腕有动作会明显虚高，测量时保持静止。
