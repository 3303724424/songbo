# 后端 MOCK 数据与全场景联调指南

> 对应目录：`backend_heart/backend`。提交入库的是**工具、自动测试与文档**；生成的数据在 `backend/data/mock/`（已写入 `.gitignore`，不提交大 JSON/数据库），随时可按种子复现。

## 1. 为什么需要它

最新 `qianduan` 小程序已经接通后端，但本地默认数据库是空的，登录后看不到记录；真实音频库、背景声目录又被 `.gitignore` 排除在仓库外；`session` 状态、推荐与体验记录必须由真实状态机推进才有意义。

本机制**不另写一套假接口、也不绕过业务状态机**：

- 复用真实 `SessionManager` / `Session` / `StateEngine` / `Simulator` / `recommend` / `outcome`；
- 复用真实 `SQLiteRecordRepository`（`experience_records` 表）与 `SessionLogStore`（JSONL 日志）；
- 复用真实 `render_report`（PyMuPDF 填充 A4 报告模板）与 `auth.exchange` / `issue_token`；
- mock 工具只负责：确定性种子、场景脚本驱动、动态落盘、启动本地 FastAPI 服务、缺失素材时的确定性音频回退。

新增/改动文件：

| 文件 | 作用 |
| --- | --- |
| `app/mock_data.py` | 注入时钟/环境、用户与问卷生成、15 个流程驱动（进程内 `InProcessAdapter` + HTTP `HttpAdapter`）、种子数据集生成/重置/水合、API 冒烟检查 |
| `app/mock_service.py` | `create_mock_app`：数据集自动生成/复用、种子会话回放、`GET /api/mock/info`、缺失音频/背景声的确定性 WAV 回退中间件 |
| `scripts/mock_data.py` | CLI：`list / generate / info / drive / smoke / serve / reset` |
| `tests/test_mock_data.py` | 自动测试：15 流程、确定性、SQLite/日志/PDF 落盘、API 冒烟、HTTP 路由驱动、音频回退、CLI |
| `MOCK_DATA.md` | 本文件 |
| `app/auth.py`（小改） | `issue_token(user_id, now=None)` 支持注入签发时间，默认行为不变 |
| `app/manager.py`（小改） | `SessionManager.create(req, session_id=None)` 支持确定性会话 ID，默认行为不变 |
| `.gitignore`（小改） | 忽略 `data/mock/` |

## 2. 安装依赖（一次性）

在 `backend_heart/backend` 目录下，用独立虚拟环境（不要提交 venv）：

```powershell
cd D:\projects\Agent_test\trae\songbo_proj_rebuild\草稿箱\songbo-qianduan\backend_heart\backend
$venv = '..\..\..\..\_build_assets\mock-backend-venv'
uv venv $venv --python 3.13
uv pip install --python "$venv\Scripts\python.exe" -r requirements.txt
$py = "$venv\Scripts\python.exe"

# 只有运行仓库里原有的 hardware/ppg_engine 测试（tests/test_ppg_signal.py）才需要：
uv pip install --python "$venv\Scripts\python.exe" -r requirements-hardware.txt
```

也可以直接用任何已装好 `requirements.txt`（FastAPI、pydantic、uvicorn、httpx、pytest、PyMuPDF）的 Python。下文 `& $py` 可替换成你的解释器。

## 3. 最常用命令

### 3.1 启动 mock 服务（给前端联调 / 小程序用）

```powershell
& $py -m scripts.mock_data serve --port 8005 --reset   # 重置并生成数据集后启动
& $py -m scripts.mock_data serve --port 8005           # 复用已有 data/mock（保留上次测试新增的记录）
```

- 默认监听 `127.0.0.1:8005`，与小程序 `songbo-miniprogram/utils/api.js` 的 `DEFAULT_BASE_URL` 一致。
- 真机/局域网：`--host 0.0.0.0 --port 8005`，并在小程序里设置 `wx.setStorageSync('songbo_api_base_url', 'http://<电脑局域网IP>:8005')`（`api.js` 支持该 storage 键）。
- 启动横幅会打印：3 个预置账号的 `key / nickname / deviceId / loginCode / userId / token / 记录数`、预置会话、地址；运行中也可以：

```powershell
curl http://127.0.0.1:8005/api/mock/info        # 或浏览器打开
& $py -m scripts.mock_data info --json          # 直接读本地 dataset.json + SQLite
```

- 观测面板：`http://127.0.0.1:8005/`；Swagger：`/docs`。
- **预置账号用于登录、记录与报告 API 联调**：当前小程序按原型还原了「我的／体验记录」页面（不显示登录与 PDF 下载入口），所以预置记录需直接走 HTTP 验证；以后重新接入登录 UI 时，只需让浏览器/小程序登录请求携带同一 `deviceId` 即可复用这些账号。

```powershell
# 开发模式登录：code 任意；userId 由 deviceId 稳定推导
$login = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8005/api/auth/wechat -ContentType 'application/json' -Body '{"code":"mock-code-demo","deviceId":"mock-device-demo"}'
Invoke-RestMethod -Uri http://127.0.0.1:8005/api/records -Headers @{ Authorization = "Bearer $($login.token)" }
```

`GET /api/records` 返回该账号的预置记录（demo 默认 4 条：recover-high、recover-low、sustained-high、sustained-low）；token 也可直接从 `/api/mock/info` 或启动横幅取。`deviceId=null` 的任意新设备登录会创建全新的 `wx_*` 账号（无预置记录，可自行保存记录测试）。

### 3.2 生成 / 重置数据

```powershell
& $py -m scripts.mock_data generate                          # 默认 seed=20260101，3 用户 × 4 记录，21 个流程会话，3 份 PDF
& $py -m scripts.mock_data generate --seed 42 --users 2 --records-per-user 6 --no-reports
& $py -m scripts.mock_data generate --seed 20260101 --now "2026-12-28T12:00:00+08:00"
& $py -m scripts.mock_data reset                             # 清空 data/mock 下 SQLite/会话日志/JSON/报告
```

- **动态生成**：`--seed` 决定记录 ID、问卷答案（Q1–Q8）、五音方案在时间轴上的落点；`--now`（epoch 秒/毫秒或 ISO 8601，不带时区按 UTC+8）决定所有记录的时间与令牌 `exp`。同一 `seed + now + users + records-per-user` 重复生成，`records.json` 字节级一致、`dataset.json.flows` 一致。
- 不传 `--now` 时以生成时刻为 now（记录时间相对 now 往前推 1 天、2 天…）。
- 生成物（均在 `data/mock/`，已 gitignore）：

```text
data/mock/
  dataset.json            # manifest：seed/now/users/token/recordIds/runs/flows/recordIndex
  records.json            # 全部记录（含 userId、userKey）
  records/<userKey>.json  # 每用户记录副本，可直接给前端 mock 用
  mock.sqlite3            # 真实 experience_records 表（按 user_id 隔离）
  sessions/*.jsonl        # 真实会话日志（可经 /api/sessions/{id}/log|trace|export 查看）
  reports/<userKey>-latest.pdf   # 真实 PDF 报告（render_report 生成，含心率/紧绷曲线）
  .hydrate/               # serve 时回放种子会话用的临时日志（不污染 sessions/）
```

- 默认 3 个用户 × 4 条记录的配方轮转：

| 用户 | 记录 0 | 记录 1 | 记录 2 | 记录 3 |
| --- | --- | --- | --- | --- |
| `demo`（颂钵体验官） | recover-high（更放松一些） | recover-low（没有明显变化） | sustained-high（没有明显变化） | sustained-low（没有明显变化） |
| `tester`（联调测试员） | recover-low | sustained-high | sustained-low | questionnaire-only（纯问卷） |
| `guest`（复测访客） | sustained-high | sustained-low | questionnaire-only | preview（声音试听） |

- 记录结构对齐后端会话/保存接口：`id / sessionId / at / durationSeconds / timeline / heartRateTimeline / dataMode / title / fiveTonePlan / playedAudioHistory / questionnaire / backgroundKind / feedback`，另加 `mock: true` 标识。当前原型对齐版小程序的复测页只保存本机样稿档案并向 `self-report/close` 提交自评；若后续恢复远端档案页，可直接消费这里的预置记录。`simulated_device` 记录由真实状态机按小程序真实入参（`demoMode:false`、`totalSeconds:780`）驱动：**心率曲线 ~270–310 点、紧绷曲线 5–7 点、已播放音频、Q1–Q8 五音方案**全部有值；`questionnaire` 记录心率曲线为空但保留紧绷曲线；`preview` 无生理曲线也不伪造。
- 默认不把 mock PPG 会话写成 `dataMode: real_device` 的体验记录（避免把合成 PPG 标成「真实手环」）；PPG 只在流程驱动/测试中覆盖，见下。
- `reset` 只清理 mock 输出目录；安全策略：目录名不含 `mock` 时拒绝（需 `--force`），永不触碰 `data/songbo.sqlite3` 真实库。
- `serve` 默认复用已有数据集；`--reset` 强制重生成；显式传 `--seed/--now/--users/--records-per-user` 且与已有 manifest 不一致时也会重生成。

### 3.3 自测所有场景 / 冒烟

```powershell
& $py -m scripts.mock_data list                                    # 列出 8 固定场景 + 7 边界流程
& $py -m scripts.mock_data drive --scenario all                    # 进程内驱动全部 15 个流程并逐项断言（约 2 秒）
& $py -m scripts.mock_data drive --scenario heart_rate_high,low_quality
& $py -m scripts.mock_data drive --scenario all --mode http --base-url http://127.0.0.1:8005
& $py -m scripts.mock_data smoke                                   # 临时目录内做 62 项 API 冒烟（不污染 data/mock）
& $py -m scripts.mock_data smoke --base-url http://127.0.0.1:8005  # 对已启动服务冒烟（会写入一条 smoke-* 记录）
```

`drive` 任何一项检查失败都会以非 0 退出并打印 `- 检查名: 实际值`；`--json` 可输出机器可读结果。

## 4. 场景与边界清单（15 个流程）

固定场景直接来自 `app/scenarios.py`，流程断言固定 `flowSeed=7`（可在函数调用时改，但 CLI `--seed` 用于流程随机种子）。下表“观测结果”是当前真实状态机在默认参数下的行为：

| key | 类型 | 驱动方式与主要断言 | 当前结果（seed=7） |
| --- | --- | --- | --- |
| `steady` | 固定场景 | demo；基线后 50s 内不触发建议；情绪 `calm`、`playSound=false`、推荐为空；提交基线自评；关闭 | ended；outcome `not_attempted`；15 项检查 |
| `heart_rate_high` | 固定场景 | demo；触发建议（agitated、锁定推荐 `13-30Hz拍频`/`beta`）；accept 后持续播放；第 60s 就医提示 `心率偏高，请注意`；第 180s 进入 `intervention_retesting` 再回 running；stop → 复测；自评 → ended | 建议于 clock=22s；trend `未观察到明显变化`；outcome `no_clear_change`、`conclusive=False`、`needsFollowUp=False`；基线/播放后自评差值 -3/+3；37 项检查 |
| `heart_rate_low` | 固定场景 | 同上，情绪 `low`，锁定推荐 `0.5-4Hz拍频`/`delta`，提示 `心率偏低，请注意` | 建议于 clock=47s；同 `no_clear_change`；37 项检查 |
| `high_recover_after_playback` | 固定场景 | demo；agitated → accept → 30s 后自动 `post_session` → 持续复测到 `趋势更平稳`；情绪回到 calm、心率 60–100；自评结束 | clock=132s 达 `趋势更平稳`；outcome `improved`（`conclusive=False`）；22 项检查 |
| `low_recover_after_playback` | 固定场景 | demo；low → accept → 自动结束后复测；等待恢复后断言情绪 calm、心率 60–100、trend 为允许值、outcome 已计算且模拟不可下结论 | clock=177s；outcome `no_clear_change`（见 §7 已知边界）；23 项检查 |
| `motion_artifact` | 固定场景 | demo；推进到 `data_unavailable`；gate=`motion_artifact`、标题 `体动过强`；无 judgementName/ratingMessage；无情绪/推荐/建议 | ended；`not_attempted`；12 项检查 |
| `low_quality` | 固定场景 | 同上；gate=`low_signal_quality`、标题与 judgementName 均为 `不可判定场景`、ratingMessage/qualityReason 均精确为 `本次评级未生成：输入信号不足` | ended；`not_attempted`；13 项检查 |
| `disconnect` | 固定场景 | 同上；gate=`device_not_connected`、文案 `本次评级未生成：数据没取全` | ended；`not_attempted`；13 项检查 |
| `decline_after_suggestion` | 边界 | 触发建议后 `decline` → `steady` 且静音；再推进 80s 不二次建议；关闭 | suggestionCount 保持 1；outcome `not_attempted`、`played=false`；20 项检查 |
| `voice_guide_flow` | 边界 | `accept withVoiceGuide=true` → `intervention_guiding`；30s 不推进颂钵计时（elapsed=0）；`resume` → running 开始计时；跑完恢复链路 | 最终 `improved`；22 项检查 |
| `pause_resume_stop` | 边界 | 播放 5s → pause 后 6s elapsed 仍为 5 → resume 2s → elapsed=7 → stop → 复测 → 自评 | ended；outcome 计算且模拟不可下结论；23 项检查 |
| `custom_duration_flow` | 边界 | `demoMode=false, totalSeconds=600`；179 帧基线未完成且心率点 179 个；第 180s 基线完成即建议；accept 后 180s 进入 `intervention_retesting`；继续到结束 | ended，clock=600，心率曲线 599 点且全部 `at<600`，紧绷曲线非空；12 项检查 |
| `questionnaire_only_flow` | 边界 | `demoMode=false, dataMode=questionnaire, totalSeconds=240`；180s 基线完成 → suggested；不记录心率点；240s 结束 | ended，clock=240，`heartRateTimeline=[]`，紧绷曲线 3 点；6 项检查 |
| `ppg_real_device_flow` | 边界 | 持续向真实 `/api/ppg/realtime` 喂新鲜 PPG 包（HR/HRV）：设备 `connected/signalUsable/hrvReady`；创建 `sourceMode=ppg,dataMode=real_device,totalSeconds=600`；180s 基线（centers 含 HR+HRV）→ 建议 → accept → 第 180s 周期复测 → 复测后回到 running、`/emotion` 的 `recommendation.targetBeatBand == "theta"`；stop → 30s 复测 → 自评 | clock=424；trend `未观察到明显变化`；outcome `no_clear_change`、`conclusive=True`、`needsFollowUp=True`；19 项检查 |
| `radar_source_flow` | 边界 | 逐帧 `POST /api/frames`（radar）驱动 steady；第 5 帧重复发送被拒绝；检查 `dataIsSimulated=false`、`latestFrame.sourceMode=radar`、`/api/source` 计数与 `droppedDuplicates>=1` | ended；emotion `calm`；9 项检查 |

说明：

- **新增固定场景**：只要加进 `app/scenarios.py`，`drive --scenario all` 会自动包含它；未写专门脚本的新场景会走通用流程（推进 160s、校验情绪/不可判定文案/可关闭），建议在 `app/mock_data.py` 的 `_FLOW_HANDLERS` 里补一个更细的脚本。
- 默认参数（`config.py`）：`demoMode=true` 时基线 12s、非平静情绪持续 5s 提示、声景 30s 自动结束、复测窗口 10s、就医提示 60s；**周期复测间隔固定 180s**。`demoMode=false` 且传 `totalSeconds` 时，基线固定先等 180s、复测窗口 30s、就医提示 300s。`seed` 只影响模拟心率噪声，不影响本表关键时序（seed=7 已固化验证）。
- 体验记录配方（`recordMode=true`）按小程序真实入参 `demoMode=false, totalSeconds=780` 驱动：180s 基线结束时建议（此帧为 calm，`requested_playback` 给 8–13Hz `BF-ALPHA-*`）→ accept → 播放 60/80/100s → 手动 stop → 30s 复测 → 自评，故记录里有完整曲线；它验证的是记录数据链路，不替代上表的场景断言。

## 5. 接口覆盖

`smoke`（`smoke_test_client`，62 项检查，进程内可用 `scripts.mock_data smoke`，真实服务用 `--base-url`）与 `pytest` 覆盖：

| 类别 | 接口 | 覆盖点 |
| --- | --- | --- |
| 基础 | `GET /`、`/api`、`/api/health`、`/api/scenarios`、`/api/settings`、`/api/heart-rate/calibration`、`/api/emotion/labels` | 版本/规则自检、8 场景清单、三标签且仅 calm `playSound=false`、阈值 60/100 |
| 问卷 | `POST /api/questionnaire-plan` | Q1–Q8 完整走 `questionnaire_v3_1`（返回 trackId/audioId/title）；非法答案 422；旧版 `goal/event` 分支（见 §7） |
| 登录/记录 | `POST /api/auth/wechat`、`GET/POST /api/records` | dev 模式 userId 稳定、30 天 token；无 token 401；预置记录按用户返回；保存/覆盖/列表；非法 `at` 422；记录过大 413 由原代码保证 |
| 报告 | `POST /api/reports/pdf` | 真实渲染返回 `%PDF`（含五音/问卷附页，>2KB）；曲线字段非法 422 |
| 音频 | `GET /api/audio/catalog`（`emotion/limit`）、`/api/audio/{id}/file`、`/api/audio/{id}/mobile`、`/api/five-tone/{id}/file`、`/api/audio/guide`、`/api/audio/guide/{morning|moon|fire|random}`、`/api/companion/{kind}`、`/api/companion/{kind}/{index}/file` | 目录 336 条/筛选/limit/字段；五音 mp3、人声引导；真实音频缺失时由 mock 服务回退为合成 WAV（真实素材存在则走原文件）；未知 id/类型 404 |
| 会话 | `POST /api/sessions`、`GET /api/sessions`、`GET /api/sessions/{id}`、`POST .../start|tick|intervention|baseline-self-report|self-report|close`、`GET .../emotion|recommendation|outcome`、`GET /api/outcomes?verdict&followUp` | 完整状态机（见 §4）；推荐锁定与 `/recommendation` 上限；自评对照；`outcomes` 汇总/过滤/模拟不进入 `needsFollowUp`；`played`/`not_attempted` |
| 日志 | `GET /api/sessions/{id}/log|trace|export` | 事件计数、链路追溯、NDJSON 导出；`/api/sessions` 可见种子会话（hydrate 后 `/sessions/{id}` 可查） |
| 数据入口 | `POST /api/frames`、`POST /api/frames/batch`、`GET /api/source`、`GET /api/devices/ppg`、`POST /api/ppg/realtime`、`WS /ws/sessions/{id}` | 首帧接受/重复帧拒绝/批量/空批 400；source 状态；PPG 状态形状、合法包接受、重复包拒绝、过期包 422；WebSocket 推送 `SessionView`（由 `tests/test_mock_data.py` 覆盖） |
| 仅 mock | `GET /api/mock/info` | seed/now/用户/token（按当前时间重签）/记录数/流程摘要/内存会话/回退开关/登录提示 |

> 备注：`/api/audio/catalog` 的 `total` 动态取 `len(load_catalog().items)`（当前 336）；`GET /api/audio/catalog` 不要求真实文件存在，文件接口才依赖磁盘素材或 mock 回退。

## 6. 固定场景以外，还覆盖了哪些边界

- **模式**：`demoMode` 压缩时序 vs 真实时长（`totalSeconds`、30s 复测窗口、180s 周期复测）；`sourceMode`：`simulation`、`radar`、`ppg`；`dataMode`：`simulated_device`、`questionnaire`、`real_device`（仅流程验证，不写预置记录）。
- **操作**：`accept`（无/有人声引导）、`resume`（结束引导）、`pause`、`resume`、`stop`、`decline`、`baseline-self-report`、`self-report`、`close`、`tick`（含手动快进）。
- **门禁文案**：`motion_artifact` / `low_quality` / `disconnect` 三种 `data_unavailable`，以及 `steady` 平静不推荐、`calm` 的 `recommendation endpoint items=[]`。
- **结果评估**：`improved`（high_recover）、`no_clear_change`（持续高低、低恢复、PPG）、`not_attempted`（未播放/拒绝/门禁关闭）、`insufficient_data`（复测不足 5 条，由 `outcome.py` 原测试覆盖）、`needsFollowUp`（仅 PPG 流程产生真实 `conclusive=True` 的行）。
- **存储/报告**：按用户隔离、重复保存幂等、记录时间排序、PDF 渲染、重置幂等。

## 7. 已知边界与不替代项（重要）

1. **真实硬件不 mock**：真实 PPG 传感器、蓝牙/串口采集（`hardware/ppg_engine.py`、`bridge.py`、`bleak`/`pyserial`）不在本工具范围。`ppg_real_device_flow` 只是把合成的**新鲜 PPG 包**通过真实 `POST /api/ppg/realtime` → `to_frame` → `PPGAdapter` → `ppg_hub` → 真实会话链路处理，用来验证「设备在线→基线(HR+HRV)→周期复测→结论」这条后端契约。后端按 `sourceMode=ppg` 把它视为真实数据（`dataIsSimulated=False`、`outcome.conclusive=True`），所以该**种子流程会话**会出现在 `/api/outcomes?verdict=no_clear_change&followUp=true` 里——这是流程验证数据，不是对任何人的评估；预置体验记录里**不会**写入 `dataMode=real_device`。
2. **真实微信登录不替代**：`create_mock_app` / CLI 会把当前进程的环境切到 mock 模式（`SONGBO_ENV=test`、`SONGBO_DATABASE_BACKEND=sqlite`、移除 `WECHAT_APPID/WECHAT_SECRET`、固定 `SONGBO_AUTH_SECRET`，或 `--auth-secret`），因此 `/api/auth/wechat` 永远走 dev 模式（deviceId → 稳定 userId）。真实 `jscode2session` 需要真实 AppID/Secret 与真实 wx.login code，本地 mock 不伪造微信服务端。
3. **MySQL/生产库不替代**：mock 只用 SQLite（`data/mock/mock.sqlite3`），不连接本机/线上 MySQL，也不读写 `backend/data/songbo.sqlite3`（真实本地体验库）。不要把 mock 生成的固定签名密钥用于生产。
4. **仓库里没有真实颂钵音频库**：`backend_heart/音频001_拍频分区/`、`故事/`、`自然/` 被 `.gitignore` 排除（体积大、版权素材在本地保管）。干净 clone 下：
   - `GET /api/audio/catalog` 正常返回 336 条元数据（`/api/health.audioFilesMissing` 仍如实报缺失数）；
   - `GET /api/audio/{id}/file|mobile` 与 `/api/companion/{kind}` 在 **mock 服务**（`serve` 默认开启 `audioFallback`）里返回**确定性合成 WAV**（1.2–2.0s 双分音、16-bit/8kHz 单声道），响应带 `X-Mock-Fallback: audio`；`/api/companion/{kind}` 返回 `fallback: true` 与 2 条占位目录。可用 `serve --no-audio-fallback` 关闭，关闭后恢复原接口的 404/空目录。
   - 合成音频只是让前端播放器/进度/自动续播能跑通，**不是真实颂钵素材**；有真实素材的机器上中间件不生效，始终返回真实文件。
   - 五音曲目 `01_gong..05_zhi`、开场引导（`guide_01..03`）与 `人声引导.mp3` 在仓库内，始终由原接口返回真实 mp3。
5. **旧版问卷分支 `goal/event`**：`POST /api/questionnaire-plan` 不带完整 Q1–Q8 时走旧分支，要求本机存在「标题含“颂钵”且拍频为 alpha/theta 的真实音频文件」。干净环境没有音频库 → 原后端返回 `503 所选拍频区间暂无音频`（冒烟按此断言）；有真实音频库时断言 `200` + `beatBand=theta`。小程序实际只发 Q1–Q8（完整分支），不受影响。
6. **目录 `emotion` 字段与 `/recommendation` 的已知口径差异**（既有实现，未修改）：
   - 当前 `audio_catalog.json` 按拍频分区命名，`13-30Hz(beta)` 条目标为 `emotion=down`、`0.5-4Hz(delta)` 标为 `emotion=high`；会话推荐按 `targetBeatBand` 过滤，所以躁动会话锁定 `13-30Hz拍频/beta`（`BF-BETA-*`）、低缓会话锁定 `0.5-4Hz拍频/delta`（`BF-DELTA-*`）。流程断言因此检查 `folder/beatBand`，不按目录 `emotion` 文案判断“镇静/唤醒”。
   - `GET /api/sessions/{id}/recommendation` 与 `SessionView.recommendations`/`GET .../emotion` 的 `recommendation` 是两条计算路径：前者（`api.py`）调用 `recommend()` 时**没有传** `targetBeatBand`，排序可能与会话锁定的推荐不同；播放器/面板应以 `SessionView.recommendedAudioId`、`SessionView.recommendations` 或 `/emotion` 里的 `recommendation.items` 为准（前端 `backend-player-controller.js` 正是读 `status.recommendations[0]` 与 `/emotion` 的推荐）。
7. **`low_recover_after_playback` 的 `outcome`**：当前算法中，偏低场景触发时 `trigger_score=0`（压力分只统计正向偏离），复测压力分恒非负，永远高于判定线 `min(-0.4, 1.2)= -0.4`，故该场景即使心率回到 60–100、情绪恢复 `calm`，`outcome.verdict` 仍是 `no_clear_change`（趋势也停在 `未观察到明显变化`）；这是现有算法口径，不是 mock 数据缺失。`high_recover_after_playback` 在 demo + seed 7 下于 clock=132s 达到 `趋势更平稳` → `improved`。
8. **`totalSeconds`（小程序真实入参）路径**：`demoMode=false` 且传 `totalSeconds` 时，后端的建议在 180s 基线完成时立即出现（不等待情绪持续），此时是 `calm`，但 `requested_playback=True` 会给出 8–13Hz `BF-ALPHA-*` 方案；播放期间 recommendation 被锁定，用户 `stop` 后才进入 30s 复测并刷新情绪/推荐（如 high 场景会切到 `BF-BETA-*`）。自定义时长到点直接 `ended`，不会自动生成 `outcome`/`trend`（测试 `test_custom_flow.py` 同口径）。复刻小程序流程时请以 `demoMode=false + totalSeconds` 为准；上表固定场景断言使用 `demoMode=true` 是仓库既有测试的约定，用来在几秒内验完状态机。
9. **种子会话与重启**：`serve` 会把 `dataset.json` 里的 21 个流程会话回放到内存（`app.state.mock_hydrated_sessions`），因此 `/api/sessions`、`/api/outcomes`、`/api/sessions/{seedId}` 可直接看到它们（均为 `ended`，日志来自 `sessions/*.jsonl`）。回放使用 `data/mock/.hydrate/` 作为临时日志目录；对这些已结束种子会话再次 `self-report` 等追加事件不会写进 `sessions/` 的原始日志（`/api/sessions/{id}/log` 仍读原日志）。要交互测试请新建会话（随机 ID）或使用 `drive`。
10. **令牌有效期**：`generate` 生成的 token 的 `exp = now + 30 天`；`serve` 启动横幅、`/api/mock/info`、`info` 命令都会按**当前时间**重新签发，避免旧数据集令牌过期。若用 `--now` 生成很久以前的时间并直接拿 `dataset.json` 里的旧 token 调接口，会按真实时间过期——请用 `serve` 返回的 token。
11. **`drive --mode http` 与后台 1s 时钟**：`serve` 启用 FastAPI lifespan 的 1s 自动 tick，手动 `/tick` 与之叠加；流程断言对时钟做了容忍（如 `>=600`、轮询目标状态），实测 15/15 通过。进程内 `TestClient`（未进入 lifespan）无后台 tick，时钟精确。
12. **`drive`/`smoke` 写操作**：`drive --mode http` 会在目标服务的内存里新建 15 个会话（不写 `records`）；`smoke --base-url` 会写一条 `smoke-*` 记录到目标库（方便验证保存链路），进程内 `smoke` 用临时目录不污染 `data/mock`。

## 8. 测试与验证记录

本次在独立 venv（Python 3.13，`requirements.txt` + `scipy`）中实测：

```text
$ python -m scripts.mock_data list
共 15 个可驱动流程：固定场景 8 个 + 边界流程 7 个

$ python -m scripts.mock_data drive --scenario all
[PASS] steady ... [PASS] radar_source_flow
合计：15/15 个流程全部检查通过（约 1.6s）

$ python -m scripts.mock_data smoke
合计：62/62 项 API 冒烟检查通过

$ python -m scripts.mock_data serve --port 8765   # 真实 uvicorn + 后台 1s tick
$ python -m scripts.mock_data drive --scenario all --mode http --base-url http://127.0.0.1:8765
合计：15/15 个流程全部检查通过（约 7s）
$ python -m scripts.mock_data smoke --base-url http://127.0.0.1:8765
合计：62/62 项 API 冒烟检查通过

$ python -m pytest -q tests/test_mock_data.py
8 passed
```

- `tests/test_mock_data.py` 的 8 个测试：流程注册表、进程内 15 流程、生成确定性与动态性、PDF/重置、mock 应用完整 API 链路（含 WebSocket、`/api/mock/info`、followUp 边界）、**经真实 HTTP 路由（TestClient）驱动全部 15 流程**、音频回退开关、CLI 子进程（list/generate/info/drive/reset）。
- 全量 `python -m pytest -q`：**65 passed, 3 failed**（57 个既有通过 + 8 个新增通过；3 个失败在改动前基线就存在且与本改动无关）：`tests/test_ppg_signal.py` 2 项（硬件 `PPGEngine`，依赖 scipy 环境）与 `tests/test_scenarios.py::test_simulator_frame_only_has_heart_rate_physiology` 1 项（`VitalFrame` 已新增 `deviceHeartRateBpm` 字段，旧断言未同步）。改动前基线为 57 passed / 3 failed。

## 9. 排障速查

| 现象 | 处理 |
| --- | --- |
| 启动报端口占用 | `serve --port 8006`，并同步小程序 `songbo_api_base_url`；或 `scripts/run.ps1 -Task stop -Port 8005`（仓库既有脚本） |
| 原型版小程序里没有预置远端记录 | 当前「体验记录」按原型读取本机档案（含固定样稿与本次新存记录），没有登录/PDF入口；请用上面的 `Invoke-RestMethod` 或 `curl -H "Authorization: Bearer <token>" http://127.0.0.1:8005/api/records` 验证预置远端记录 |
| 请求 401 | token 过期（>30 天）或用了 `dataset.json` 旧 token；从启动横幅或 `/api/mock/info` 复制新 token |
| 播放没声音 | 先看 `/api/health.audioFilesMissing`；mock 服务默认有回退（响应头 `X-Mock-Fallback: audio`），用真实素材请放回 `backend_heart/音频001_拍频分区/` 等目录并重启 |
| 想从头再来 | 先停掉占用同一 `data/mock/` 的 `serve` 进程，再 `python -m scripts.mock_data reset`（或 `serve --reset`）；只清 `data/mock/`。服务运行期间不要并行执行 `generate/reset` 同一目录，否则会替换它正在读的 SQLite/会话日志 |
| 记录里只有问卷没有曲线 | 正常：`dataMode=questionnaire` 不生成心率曲线；`preview` 也没有生理曲线；`simulated_device` 记录才有完整曲线 |
