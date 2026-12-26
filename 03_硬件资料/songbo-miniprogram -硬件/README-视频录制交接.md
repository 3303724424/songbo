# 钵语知心小程序 · 视频录制交接说明（README）

这份说明面向录制同学：拿到压缩包后，按顺序做完下面几步，就能在本机起后端、在微信开发者工具里打开小程序、跑通完整流程，**不需要再改前后端接口或做额外对接**。

> 适用范围：Windows 10/11 + PowerShell 7 + 微信开发者工具。
> 包内路径一律以解压后的项目根目录 `songbo-miniprogram\` 为准。

---

## 0. 三个压缩包怎么用

音频总量约 4.96 GiB，单包会超过 4 GB（Windows 资源管理器解压可能失败），所以拆成「1 个代码包 + 2 个音频分卷」：

| 压缩包 | 内容 | 解压后大约 |
| --- | --- | --- |
| `songbo-miniprogram-code.zip` | 小程序源码、后端、文档、脚本、项目配置、本 README | 约 25 MB |
| `songbo-miniprogram-audio-main.zip` | 336 条主音轨（`颂钵音频_放松分档` 下 D0~D3） | 约 3.74 GiB |
| `songbo-miniprogram-audio-background-guide.zip` | 21 条背景音 + 1 条引导音 | 约 1.22 GiB |

合计 358 个音频文件，全部来自三个清单的实际引用，多一个都没有。

**合并方式：把三个包都解压到同一个目录。** 每个包都带顶层目录 `songbo-miniprogram/`，解压后会自动合并，不会互相覆盖。顺序无所谓。

解压完成后应该是：

```text
<你的目录>\
└── songbo-miniprogram\
    ├── README.md                     ← 本文件
    ├── project.config.json
    ├── project.private.config.json
    ├── miniprogram\                  ← 小程序源码
    ├── backend\                      ← FastAPI 后端
    ├── docs\                         ← 启动指南、算法说明
    ├── scripts\                      ← 一键启动 / 开发者工具脚本
    └── 颂钵\                         ← 音频素材（来自 audio 包）
        ├── 颂钵音频_放松分档\
        ├── 颂钵音频_分类_v4\
        └── 音频\引导\
```

> 顺序无所谓：先解 code 再解两个 audio 分卷，或反过来，都可以。
> 如果只拿到 code 包，小程序仍能跑，但音频会降级成本地试听音；请向项目维护者再要两个 audio 分卷。

---

## 1. 包内有什么 / 没包含什么

**包含：**

- `miniprogram/`：小程序全部源码（页面、自定义 tabBar、工具、包内图片与保底试听音）。
- `backend/`：FastAPI 后端（算法、会话、静态观测面板、测试、脚本、数据 JSON、算法文档）。
- `docs/`：`启动与预览指南.md`、`后端算法与技术架构_通俗版.md`。
- `scripts/`：`start.ps1`（起后端）、`devtools.ps1`（调开发者工具）。
- `project.config.json`、`project.private.config.json`。
- `颂钵/`：**只放三个清单引用到的文件**，多一个都没有。
  - `audio_catalog.json` → 336 条主音轨（`.wav`，D0~D3 四档）
  - `background_catalog.json` → 21 条背景音（`.mp3`）
  - `guide_catalog.json` → 1 条人声引导（`guide.mp3`）
  - 合计 358 个文件，约 4.96 GiB。

**刻意排除（不影响按本 README 启动）：**

- `backend/.venv/`：虚拟环境请在本机重建（见第 3 步），跨机器复制反而容易坏。
- `backend/__pycache__/`、`backend/.pytest_cache/`、各处的 `__pycache__/`：编译/测试缓存。
- `backend/data/sessions/`：本机历史会话日志（约 300 MB），属于运行产物。
- `.screenshots/`：本地验收截图。
- `node_modules/`：本项目没有 npm 依赖，也没有该目录。
- `.trae/mcp.json`：**含明文访问 token，绝对不能外发，已整体剔除**。需要 CLI 自动化的同学请自行配置 MCP（见 7.5）。
- `颂钵/` 下未入清单的素材、历史快照和 `颂钵.7z`：不参与运行。

---

## 2. 环境依赖

| 依赖 | 要求 | 用途 |
| --- | --- | --- |
| Windows | 10 / 11 | 运行环境 |
| PowerShell | 7+（推荐） | 运行 `scripts/*.ps1` |
| Python | 3.11+（3.13 也可） | 跑后端 |
| 微信开发者工具 | 已安装并登录 | 导入、编译、模拟器、预览 |
| 开发者工具服务端口 | 已开启（默认 9420） | 仅 `scripts/devtools.ps1` 的 CLI 自动化需要；纯手工导入不需要 |

检查 Python：

```powershell
python --version
# 期望 Python 3.11.x 或更高
```

---

## 3. 第一步：创建虚拟环境并启动后端

在项目根目录 `songbo-miniprogram\` 打开 PowerShell 7。

### 3.1 首次安装（只做一次）

```powershell
cd .\backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
cd ..
```

依赖只有：`fastapi`、`uvicorn[standard]`、`pydantic`、`pytest`、`httpx`。

> 如果 `python -m venv` 报错，请先安装 Python 3.11+ 并勾选 “Add python.exe to PATH”。
> 如果 pip 下载慢，可加国内镜像：
> `.\.venv\Scripts\python.exe -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple`

### 3.2 启动（每次录制前）

```powershell
# 在项目根目录 songbo-miniprogram\ 下
.\scripts\start.ps1
```

脚本会自动优先使用 `backend\.venv\Scripts\python.exe`，默认监听：

- 地址：`http://127.0.0.1:8005`
- 端口：**8005**
- 前台运行，按 `Ctrl+C` 结束。

也可以手动启动（等价）：

```powershell
cd .\backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8005
```

常用参数：

```powershell
.\scripts\start.ps1 -Port 8006          # 换端口（小程序默认地址也要跟着改，见 7.4）
.\scripts\start.ps1 -Background         # 后台起，另开窗口看日志
.\scripts\start.ps1 -Background -WithDevtools   # 后台起，并顺手打开开发者工具
.\scripts\start.ps1 -Stop -Port 8005    # 释放 8005 端口
```

启动后可以先看这三个地址：

| 地址 | 内容 |
| --- | --- |
| `http://127.0.0.1:8005/` | 观测面板（实时数据、放松度、推荐、状态机） |
| `http://127.0.0.1:8005/docs` | 交互式 API 文档 |
| `http://127.0.0.1:8005/api/health` | 健康检查 |

> 后端启动时会先探测端口；8005 被占用会直接提示占用进程 PID，不会只丢一个 10048。

---

## 4. 第二步：验证 health（关键一步）

**保持后端窗口运行**，另开一个 PowerShell 7：

```powershell
Invoke-RestMethod http://127.0.0.1:8005/api/health |
  Format-List status, version, algorithmVersion, audioFilesMissing, audioAssetRoot, processId
```

正常应看到：

```text
status            : ok
version           : 0.11.0
algorithmVersion  : b-engine-0.11.0
audioFilesMissing : 0
audioAssetRoot    : ../颂钵/颂钵音频_放松分档
processId         : <当前后端进程号>
```

判断标准：

- `status = ok`：后端起来了。
- `audioFilesMissing = 0`：336 条主音轨全部能找到，播放不会降级。
- `audioFilesMissing > 0`：主音轨路径没对上，先看第 7.6 节。
- `audioAssetRoot` 是本包预设的**相对路径** `../颂钵/颂钵音频_放松分档`，只要按第 0 节把音频解压到 `songbo-miniprogram\颂钵\` 就不用改。

> 背景音和引导音不参与 `audioFilesMissing` 计数；它们缺失时播放器会自动跳过，不会报错。
> 但本包已把它们全部放进 audio 包，正常不会缺。

---

## 5. 第三步：在微信开发者工具里导入并打开

### 5.1 手动导入（推荐）

1. 打开微信开发者工具，选择「导入项目」。
2. **目录选择项目根目录**（就是包含 `project.config.json` 的那一层）：
   ```text
   <你的目录>\songbo-miniprogram
   ```
   **不要选 `miniprogram\` 子目录。**
3. AppID 填 `project.config.json` 里的 `wx8e985c32c4249e4d`；如果当前登录账号没有该 AppID 权限，可以改成你自己的测试 AppID。
4. 不使用云服务。
5. 导入后打开「详情 → 本地设置」，确认：
   - 已勾选「不校验合法域名、web-view（业务域名）、TLS 版本以及 HTTPS 证书」；
   - 本包 `project.private.config.json` 已写入 `"urlCheck": false`。
6. 确认 `project.config.json` 中的 `miniprogramRoot` 是：
   ```json
   "miniprogramRoot": "miniprogram/"
   ```
   这是小程序不黑屏、能找到 `app.json` 的关键。
7. 点击「编译」，模拟器应进入小程序首页。

### 5.2 用脚本打开（可选，需要开启服务端口）

```powershell
.\scripts\devtools.ps1 -Action status     # 查看登录态 / 服务端口
.\scripts\devtools.ps1 -Action open       # 导入并打开项目窗口
.\scripts\devtools.ps1 -Action compile    # 让模拟器重新编译
.\scripts\devtools.ps1 -Action preview    # 推到手机预览（需登录 + AppID 权限）
.\scripts\devtools.ps1 -Action qr         # 生成预览二维码
```

如果脚本找不到 CLI：

```powershell
$env:WECHATIDE_CLI = '你的微信开发者工具安装目录\wechatide.cmd'
```

并在开发者工具「设置 → 安全设置」里开启服务端口（默认 9420），第一次调用弹窗点「允许」。

---

## 6. 第四步：跑通完整流程

后端保持运行，模拟器里按下面的路径走一遍：

1. 启动页 → 首页；
2. 首页进入体验/定制流程（体验前问卷、偏好、演示设备连接）；
3. 进入播放方案页 → 播放页；
4. 播放页会请求后端创建会话（后端日志里能看到 `POST /api/sessions`），并轮询放松度/推荐；
5. 播放结束 → 体验后自评；
6. 回到「记录」页查看本次记录。

验收清单：

- [ ] `project.config.json` 的 `miniprogramRoot` 为 `miniprogram/`；
- [ ] `.\scripts\start.ps1` 能启动后端，无 10048；
- [ ] `/api/health` 返回 `status=ok`、`audioFilesMissing=0`；
- [ ] `http://127.0.0.1:8005/` 能打开观测面板；
- [ ] 开发者工具编译后模拟器正常显示首页，无黑屏/白屏；
- [ ] 进入播放页后能听到声音（优先后端推荐音频）；
- [ ] 播放结束能提交自评，并在「记录」页看到记录；
- [ ] 后端窗口或日志目录里能看到本次会话的 `.jsonl` 日志。

日志默认位置：

```text
%TEMP%\songbo-sessions\<sessionId>.jsonl
```

查看：

```powershell
Get-ChildItem (Join-Path $env:TEMP 'songbo-sessions') -ErrorAction SilentlyContinue
```

想固定日志目录：

```powershell
$env:SONGBO_LOG_DIR = 'D:\songbo-logs'
.\scripts\start.ps1
```

---

## 7. 常见问题

### 7.1 模拟器黑屏 / 白屏 / 提示找不到 app.json

1. 导入的必须是**项目根目录**，不是 `miniprogram\`；
2. 确认 `project.config.json` 中 `"miniprogramRoot": "miniprogram/"`；
3. 确认 `miniprogram\app.json` 存在；
4. 关闭项目窗口，删除旧项目缓存后重新导入；
5. 点击「详情 → 本地设置」确认没有开启奇怪的编译插件。

### 7.2 小程序连不上后端

按顺序排查：

1. 后端是否在跑：`Invoke-RestMethod http://127.0.0.1:8005/api/health`；
2. 模拟器里默认地址是 `http://127.0.0.1:8005`（写在 `miniprogram/utils/api.js` 的 `DEFAULT_BASE_URL`）；
3. 如果改过后端端口，需要同步改这个默认地址，或在开发者工具控制台执行：
   ```js
   wx.setStorageSync('songbo_api_base', 'http://127.0.0.1:8006')
   ```
4. 开发者工具是否已关闭合法域名校验（见 7.3）。

> 后端不可用时小程序不会崩：播放、计时、自评、本机记录照常，播放会回退到包内 `miniprogram/assets/singing-bowl-preview.wav`。

### 7.3 域名校验 / 请求被拦截

- 开发者工具「详情 → 本地设置」勾选「不校验合法域名、web-view（业务域名）、TLS 版本以及 HTTPS 证书」；
- 本包 `project.private.config.json` 已设置 `"urlCheck": false`；
- 如果重新导入后又被打开，重新勾选即可。

### 7.4 端口被占用（10048）

```powershell
.\scripts\start.ps1 -Stop -Port 8005    # 结束占用 8005 的进程
.\scripts\start.ps1 -Port 8006          # 或换端口
```

换端口后，记得同步改小程序的后端地址（`miniprogram/utils/api.js` 或上面的 `wx.setStorageSync`）。

> 如果 `/api/health` 的 `version` 还是旧版本，说明 8005 上跑的是残留旧进程，用 `-Stop` 清掉再起。

### 7.5 MCP / CLI 授权

- 本包**没有包含 `.trae/mcp.json`**（里面有明文 token，已安全剔除）。
- 纯手工导入、编译、预览**不需要 MCP**。
- 如果要用 Trae 的 MCP 或 `scripts/devtools.ps1` 自动控制开发者工具：
  1. 在 Trae 里自行配置 MCP（token/地址请向项目维护者另行获取）；
  2. 微信开发者工具「设置 → 安全设置」开启服务端口（默认 9420）；
  3. 第一次调用会在工具里弹授权框，点「允许」；
  4. 返回 `loginExpired=true` 时，用 `.\scripts\devtools.ps1 -Action status` 按提示扫码登录。
- CLI 必须在**可访问桌面的普通 Windows 终端**里运行；CI/无桌面沙箱里会返回 `terminated` 或超时。

### 7.6 `audioFilesMissing` 不为 0 / 点播放没声音

说明清单登记的文件在磁盘上找不到：

1. 确认 `颂钵\颂钵音频_放松分档\` 下有 `D0_轻度放松`、`D1_中度放松`、`D2_深度放松`、`D3_极深放松` 四个目录；
2. 确认 audio 包确实解压到了 `songbo-miniprogram\颂钵\`（不是多套了一层）；
3. 确认后端是从 `backend\` 目录启动的（`start.ps1` 会自动处理）；
4. 如果你把音频挪到了别处，需要同步修改三个清单里的 `audioRoot`：
   - `backend\app\data\audio_catalog.json`
   - `backend\app\data\background_catalog.json`
   - `backend\app\data\guide_catalog.json`

   `audioRoot` 支持相对路径（相对后端启动目录 `backend\`）或绝对路径。例如音频放在 `D:\songbo-audio\颂钵\`：
   ```json
   "audioRoot": "D:/songbo-audio/颂钵/颂钵音频_放松分档"
   ```
   改完重启后端，再看 `audioFilesMissing` 是否为 0。

> 说明：背景音里有 6 条（`D0-001`、`D0-004`、`D1-001`、`D1-002`、`D1-003`、`D3-002`）因为时长超过 2400 秒或体积超过 64 MB，按后端预算不会被选中播放。它们仍在清单里、也打进了包（不影响 `audioFilesMissing`），只是当前规则下不会被播到。

### 7.7 运行脚本提示「禁止运行脚本」

```powershell
Set-ExecutionPolicy -Scope Process Bypass
# 或
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start.ps1
```

### 7.8 预览报 `APPID_ERROR`

当前登录的微信账号没有 `wx8e985c32c4249e4d` 的开发权限：

- 换有权限的账号登录；或
- 把 `project.config.json` 的 `appid` 改成你自己的测试 AppID。

### 7.9 中文乱码

- 使用 PowerShell 7；
- `scripts/start.ps1` 已设置 `PYTHONUTF8=1`、`PYTHONIOENCODING=utf-8` 和控制台 UTF-8；
- 旧版 PowerShell 5.1 可能解析无 BOM 的 UTF-8 脚本出错，建议升级到 7。

### 7.10 Python 依赖安装失败

```powershell
cd .\backend
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

如果某个 wheel 在你的 Python 版本上不可用，改用 Python 3.11 重建虚拟环境：

```powershell
cd .\backend
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 7.11 真机预览时连不上后端

真机里的 `127.0.0.1` 指手机自己，不是电脑。需要：

1. 后端监听所有网卡：`.\scripts\start.ps1 -BindHost 0.0.0.0`；
2. 用 `ipconfig` 查电脑局域网 IP；
3. 在小程序里设置：
   ```js
   wx.setStorageSync('songbo_api_base', 'http://192.168.1.20:8005')
   ```
4. 手机和电脑连同一个 Wi-Fi，Windows 防火墙放行 8005；
5. 手机浏览器能打开 `http://192.168.1.20:8005/api/health` 再试。

---

## 8. 参考文档

- `docs\启动与预览指南.md`：更完整的启动、预览、排错说明。
- `docs\后端算法与技术架构_通俗版.md`：算法与架构科普。
- `backend\README.md`：后端细节、脚本、测试。
- `http://127.0.0.1:8005/docs`：运行期交互式 API 文档。
- `http://127.0.0.1:8005/`：观测面板。

---

## 9. 还给对方（录制同学）需要自备的东西

- 本机安装 Python 3.11+、PowerShell 7、微信开发者工具并登录；
- 用有该 AppID 权限的微信账号，或准备一个自己的测试 AppID；
- 三个压缩包都要解压合并到同一目录（只拿 code 包时音频会降级）；
- 如需 CLI 自动化，自行配置 MCP / 开启开发者工具服务端口并完成授权。

除此之外，不需要再做前后端接口对接。
