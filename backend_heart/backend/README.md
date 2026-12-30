# 心率颂钵推荐后端

项目只接收和分析心率，使用真实数据校准的阈值把状态分为三类：

- 心率 `< 60 BPM`：低缓，推荐温和唤醒类颂钵音频。
- 心率 `60～100 BPM`：平静，不主动播放。
- 心率 `> 100 BPM`：躁动，推荐镇静类颂钵音频。

体动、信号质量和设备连接状态仅作为数据门禁，不参与心率分类。
每个场景自身包含基准心率及变化过程，创建会话时只需选择场景。

## 启动

体验记录通过 `app/records_db.py` 的 `RecordRepository` 接口访问。本机默认使用项目内的 `data/songbo.sqlite3`；可用 `SONGBO_DATABASE_PATH` 更改本机文件位置。上线选择 MySQL，现有接口和小程序页面无需切换。请将数据库和 `data/sessions` 纳入定期备份，不要把真实数据提交到代码仓库。

本机已经完成 MySQL 初始化时，`data/mysql-local-app.pwd` 存放当前 Windows 用户加密的项目账号密码；原来的 `./scripts/run.ps1 -Task dev -Port 8005` 会自动使用本机 MySQL。运行 `./scripts/run.ps1 -Task dbcheck` 可检查连接。`root` 密码不保存在项目中。把项目复制到服务器时，不要复制该本机密码文件；服务器使用下面的环境变量配置自己的 MySQL 账号。

MySQL 模式下，新会话事件写入同一个 `songbo` 库的 `session_events` 表；`experience_records` 保存用户选择保留的体验记录。历史 JSONL 日志可分批迁移，复跑会按 `(session_id, seq)` 跳过重复事件，原文件不会删除：

```powershell
.\scripts\run.ps1 -Task migrate-logs
.\scripts\run.ps1 -Task migrate-logs -Apply
```

第一行只扫描，第二行实际写入。迁移脚本会报告损坏的 JSONL 行。原始日志文件应作为备份保留到核对总数完成之后；原有内存会话重启恢复与用户归属校验仍需在上线前完善。

MySQL 数据库需先创建（推荐 `utf8mb4` 字符集），后端会在启动时创建 `experience_records` 和 `session_events` 表。安装依赖：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-mysql.txt
```

在启动后端的同一个 PowerShell 窗口配置环境变量；以下值需替换成实际服务器和专用数据库账号，密码不要提交到仓库：

```powershell
$env:SONGBO_DATABASE_BACKEND = 'mysql'
$env:SONGBO_MYSQL_HOST = '数据库主机'
$env:SONGBO_MYSQL_PORT = '3306'
$env:SONGBO_MYSQL_USER = '数据库用户名'
$env:SONGBO_MYSQL_PASSWORD = '数据库密码'
$env:SONGBO_MYSQL_DATABASE = 'songbo'
```

如果本机 SQLite 已有体验记录，先预览迁移数量，再在配置好 MySQL 后执行迁移；该脚本不删除 SQLite 文件，可重复运行：

```powershell
.\.venv\Scripts\python.exe scripts\migrate_sqlite_records_to_mysql.py
.\.venv\Scripts\python.exe scripts\migrate_sqlite_records_to_mysql.py --apply
```

上线时还需设置 `SONGBO_ENV=production`、`WECHAT_APPID`、`WECHAT_SECRET` 和足够随机且固定的 `SONGBO_AUTH_SECRET`。生产模式未选择 MySQL 会拒绝启动。密钥不可写入仓库；更换签名密钥会使已登录用户需要重新登录。当前会话事件虽已存入 MySQL，运行中会话状态仍在内存，用户归属校验与重启恢复能力仍需完善。

```powershell
cd D:\projects\Agent_test\trae\songbo_proj_rebuild\草稿箱\songbo-qianduan\backend_heart\backend
.\scripts\run.ps1 -Task dev -Port 8005
```

打开 <http://127.0.0.1:8005> 查看演示页面。

## 8 个固定场景

| 场景键 | 场景名称 | 预期结果 |
| --- | --- | --- |
| `steady` | 平稳场景 | 平静，不播放 |
| `heart_rate_high` | 心率持续偏高场景 | 心率持续大于 120，判定躁动并推荐镇静音频 |
| `heart_rate_low` | 心率持续偏低场景 | 心率持续小于 60，判定低缓并推荐唤醒音频 |
| `high_recover_after_playback` | 偏高播放后恢复场景 | 演示躁动、镇静类音频、恢复到平静的完整流程 |
| `low_recover_after_playback` | 偏低播放后恢复场景 | 演示低缓、温和唤醒类音频、恢复到平静的完整流程 |
| `motion_artifact` | 体动场景 | 体动门禁拦截，不生成评级 |
| `low_quality` | 低质量信号场景 | 不可判定场景；`本次评级未生成：输入信号不足` |
| `disconnect` | 断连场景 | 不可判定场景；`本次评级未生成：数据没取全` |

## 推荐算法

推荐只从 247 个真实颂钵音频中选择。排序综合：

```text
0.50 × 心率状态与音频类别适配
+ 0.22 × 心率偏离强度匹配
+ 0.16 × 目标状态匹配
+ 0.12 × 音频分类代表性
- 重复与多样性惩罚
+ 推荐稳定加分
```

心率刚越界时选择较温和的音色；偏离越明显，选择更强的镇静或唤醒音色。
提示弹窗出现后及播放期间锁定推荐，确保页面显示与实际播放文件一致。
当前音频播放结束后，播放器会从同一调节类型的真实音频库中随机选择另一首续播，
不会立即重复当前曲目；用户可随时点击“停止播放”进入复测。

## 主要接口

| 用途 | 接口 |
| --- | --- |
| 服务与音频自检 | `GET /api/health` |
| 真实数据校准信息 | `GET /api/heart-rate/calibration` |
| 8 个场景 | `GET /api/scenarios` |
| 创建会话 | `POST /api/sessions` |
| 上传心率帧 | `POST /api/frames` |
| 当前状态与推荐 | `GET /api/sessions/{id}/emotion` |
| 音频文件 | `GET /api/audio/{audioId}/file` |

心率帧示例：

```json
{
  "timestamp": 1730000000000,
  "sourceMode": "radar",
  "heartRateBpm": 78,
  "motionLevel": 0.05,
  "signalQuality": 95,
  "deviceStatus": "connected",
  "fieldSources": {"heartRateBpm": "radar"}
}
```

## MOCK 数据与全场景联调（本地无数据时）

仓库已带一套可复现的本地 mock 数据工具（不改业务逻辑、复用真实状态机/存储）：

```powershell
cd backend_heart\backend
python -m scripts.mock_data serve --port 8005 --reset   # 启动 mock 服务（默认端口与小程序一致）
python -m scripts.mock_data drive --scenario all        # 进程内自测 15 个场景/边界流程
python -m scripts.mock_data smoke                       # 关键 API 链路冒烟
python -m scripts.mock_data list                        # 查看场景与边界清单
```

启动后会打印预置账号、`deviceId`、登录用 `loginCode`、令牌与会话；默认 3 个账号各 4 条带完整心率/紧绷曲线的体验记录，覆盖全部 8 个固定场景与 7 个边界流程（拒绝、人声引导、暂停恢复、自定义 600s、仅问卷、mock PPG 真实手环链路、雷达入口），生成物在 `backend/data/mock/`（已 `.gitignore`）。完整命令、重置方式、接口覆盖与已知边界见 [MOCK_DATA.md](MOCK_DATA.md)。

## 测试

```powershell
python -m pytest -q
```

mock 工具专项测试：`python -m pytest -q tests/test_mock_data.py`（需 `requirements.txt`；运行硬件 PPG 信号测试还需 `requirements-hardware.txt` 中的 scipy 等）。

系统用于放松辅助，不提供医疗诊断，也不承诺颂钵音频的治疗效果。
# 小程序体验报告

体验结束页与历史记录页调用 `POST /api/reports/pdf`。服务按实际推荐的五音曲目选择 `app/data/report_templates/word/` 中的 Word 模板，把本次体验记录填进独立文本框，再转换为 PDF。原 A4 PDF 保存在同一目录的上一级，作为模板背景与边框的设计基准。缺失的生理指标和自评分不会用样板数值补齐。有问卷答案时，PDF 包含问卷附页。

本机 Windows 默认使用 WPS。请用已能打开 WPS 的 Windows 用户运行后端。设置 `SONGBO_REPORT_OFFICE=word` 可选择 Microsoft Word，设置为 `libreoffice` 可选择 LibreOffice。非 Windows 默认使用 LibreOffice，可用 `SONGBO_REPORT_SOFFICE` 指定程序路径。转换环境应安装与报告一致的中文字体，必要时同时配置 `SONGBO_REPORT_FONT_FILE` 和 `SONGBO_REPORT_FONT_FAMILY`。本项目的 WPS 导出已实测，切换转换程序前需重新验收五套版面。

从后端目录用虚拟环境执行 `python -m scripts.build_word_report_templates` 可重建五份模板。设置 `SONGBO_TEST_WORD_EXPORT=1` 后运行 `python -m pytest tests/test_word_reports.py`，可分别检查有手环与无手环报告的文字和图表边界。

