# 颂钵小程序运行指南（Windows 本地开发）

> 范围说明：本指南用于**可选的后端、MySQL 与手环网关联调**。当前五音交互版前端（`songbo-miniprogram/`）可直接在微信开发者工具中导入并纯本地运行，不需要先执行本指南。前端启动、构建和测试请优先看根 [README.md](README.md)。

本指南对应仓库 `D:\projects\Agent_test\trae\songbo_proj_rebuild\草稿箱\songbo-qianduan`。在微信开发者工具中打开的是 **`D:\projects\Agent_test\trae\songbo_proj_rebuild\草稿箱\songbo-qianduan\songbo-miniprogram`**，不需要新建项目，也不要导入 `03_硬件资料` 或 `04_历史版本与原型` 中的副本。

仓库不包含已安装的 Python `.venv` 或本机加密 MySQL 配置。切换到其他电脑或首次联调时，请在 `backend_heart\backend` 运行 `python -m venv .venv`，安装 `requirements.txt`（真实硬件/MySQL 见 README 的对应依赖）；若已有旧的 `data\mysql-local-app.pwd`，它会被 Git 忽略，仅当前 Windows 用户可解密。

## 一、日常启动：只用问卷或模拟手环

1. 确认 Windows 的 **MySQL84** 服务正在运行。可以按 `Win + R`，输入 `services.msc`，找到 `MySQL84`；若状态不是“正在运行”，右键选择“启动”。本机加密数据库配置已复制到新目录，并由 Git 忽略；当前 Windows 用户可继续连接原有 `songbo` 库。
2. 打开 **PowerShell 窗口一**，运行：

   ```powershell
   cd D:\projects\Agent_test\trae\songbo_proj_rebuild\草稿箱\songbo-qianduan\backend_heart\backend
   .\scripts\run.ps1 -Task dbcheck
   .\scripts\run.ps1 -Task dev -Port 8005
   ```

   `dbcheck` 应显示“MySQL 连接正常”。第二条命令启动后，窗口保持打开，看到 `Uvicorn running on http://127.0.0.1:8005` 和 `Application startup complete` 即可。**不要在此窗口再输入其他命令。**
3. 在电脑浏览器打开 `http://127.0.0.1:8005/api/health`。能看到 JSON 响应说明后端可访问。
4. 打开微信开发者工具，导入 `D:\projects\Agent_test\trae\songbo_proj_rebuild\草稿箱\songbo-qianduan\songbo-miniprogram`，确认项目路径一致，点击顶部 **编译**。本地调试如提示 `request:fail url not in domain list`，在开发者工具的“详情 → 本地设置”勾选 **不校验合法域名、TLS 版本以及 HTTPS 证书**。
5. 在小程序中填写问卷。没有设备时选“不连接手环”；想演示生理数据时选“模拟手环”。这两种模式**不需要**启动硬件网关窗口。

后端代码修改后，`-Task dev` 使用自动重载；小程序页面代码修改后，点击开发者工具的 **编译**。如果修改的是配置、依赖或遇到状态异常，按 `Ctrl+C` 停止窗口一，再重新运行后端启动命令。

## 二、使用 USB 串口手环

先完成上面的后端启动，然后：

1. 将手环接入电脑并佩戴。在 Windows“设备管理器 → 端口 (COM 和 LPT)”查看 **USB-SERIAL CH340** 对应的端口号，例如 `COM5`。端口号每次插拔可能变化。
2. 关闭 SerialPlot、串口监视器以及其他正在打开该 COM 端口的软件；同一时间只能有一个采集程序读取端口。
3. 打开 **PowerShell 窗口二**，把命令中的 `COM5` 换成实际端口：

   ```powershell
   cd D:\projects\Agent_test\trae\songbo_proj_rebuild\草稿箱\songbo-qianduan\backend_heart\backend
   .\.venv\Scripts\python.exe hardware\bridge.py --source serial --port COM5
   ```

4. 等待网关输出 `ok：心率=...`。出现 `warming_up` 表示还在积累信号；持续 `disconnected` 则检查端口、波特率、设备输出、佩戴和是否被其他程序占用。只看到“硬件网关已启动”**不等于**已经收到有效心率。
5. 打开 `http://127.0.0.1:8005/api/devices/ppg`。确认 `connected` 为 `true`，且 `lastFrame.heartRateBpm` 有数值，再到小程序的设备页选择“连接真实手环”。HRV 需要更长的有效采样窗口，`hrvReady` 暂时为 `false` 不代表心率连接失败。

蓝牙模式只有在电脑具备可用蓝牙适配器、设备支持该协议时才使用：将窗口二命令换成 `.\.venv\Scripts\python.exe hardware\bridge.py --source ble`。USB 和蓝牙网关不要同时运行。

## 三、电脑模拟器与手机调试的服务地址

电脑上的微信开发者工具模拟器默认请求 `http://127.0.0.1:8005`，一般无需修改地址。**不要在 PowerShell 输入 `wx.setStorageSync(...)`**；这是小程序环境的 JavaScript。

如果改用手机预览，手机与电脑需在同一局域网。后端用下面的命令重新启动，以允许局域网访问：

```powershell
cd D:\projects\Agent_test\trae\songbo_proj_rebuild\草稿箱\songbo-qianduan\backend_heart\backend
.\scripts\run.ps1 -Task dev -Port 8005 -Lan
```

用 `ipconfig` 查电脑的局域网 IPv4 地址，例如 `192.168.1.23`。然后在**微信开发者工具调试器的 Console** 中设置：

```javascript
wx.setStorageSync('songbo_api_base_url', 'http://192.168.1.23:8005')
```

重新编译后，先用手机浏览器测试 `http://电脑实际IP:8005/api/health`。如果手机无法访问，检查 Windows 防火墙和网络是否互通。手机调试使用的本地 HTTP 地址仅适合开发；正式发布需要可访问的 HTTPS 服务及小程序合法域名配置。

回到电脑模拟器时，可在开发者工具调试器 Console 执行 `wx.removeStorageSync('songbo_api_base_url')`，再重新编译。不同设备上的本地存储互不相同。

## 四、常见问题

| 现象 | 处理 |
| --- | --- |
| `端口 8005 已被占用` | 先确认是不是已有后端正在运行；打开 `/api/health` 验证。确实需要重启时，在后端目录执行 `.\scripts\run.ps1 -Task stop -Port 8005`，再运行 `-Task dev`。 |
| 数据库检查失败 | 检查 `MySQL84` 服务；确认仍用创建本机数据库时的 Windows 用户启动 PowerShell。本机密码文件绑定该 Windows 用户。 |
| 小程序提示“后端未连接” | 检查窗口一没有退出、浏览器 `/api/health` 可打开、开发者工具的合法域名校验设置与服务地址。 |
| 小程序提示“手环未连接” | 检查窗口二是否输出 `ok`，以及 `/api/devices/ppg` 是否为 `connected: true`。USB 已插上不等于心率数据有效。 |
| 只有自然声或报告生成失败 | 保持后端运行；检查后端窗口有无报错，重新编译小程序。报告 PDF 从后端接口生成。 |

退出时先停止体验，再分别在网关窗口和后端窗口按 `Ctrl+C`。MySQL 服务可保持运行，下次无需重新建库。
