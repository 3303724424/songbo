# 颂钵小程序 · 当前项目

本目录是当前项目的统一入口。微信小程序、Python 后端、硬件接入、报告模板和需求资料放在同一个文件夹内。旧版 Git 目录保存在 `99_历史代码/原Git目录/`，原有 `.git` 历史保留。

## 目录

| 路径 | 用途 |
| --- | --- |
| `songbo-miniprogram/` | 当前微信小程序；在微信开发者工具中导入这个目录 |
| `backend_heart/backend/` | 当前 FastAPI 后端、数据库访问、报告生成和硬件网关 |
| `backend_heart/故事/`、`自然/`、`音频001_拍频分区/` | 播放所需的本机音频素材 |
| `01_需求与报告模板/` | 问卷、网页报告及 A4 PDF 样板原件 |
| `02_文档中心/` | 项目文档、研究资料和上线检查 |
| `03_硬件资料/` | 手环交接材料、PPG 服务样例和串口工具；重复的旧小程序未复制 |
| `04_历史版本与原型/` | 原项目中的历史版本与原型 |
| `05_素材与采集数据/` | 原项目中的其他素材与采集资料 |
| `99_历史代码/` | 整理前此 Git 目录中的旧版独立后端与小程序 |

## 本机运行

1. 本机新目录已建立独立的 `.venv` 并安装所需依赖；以后在其他电脑重新获取代码时，可在 `backend_heart/backend/` 运行 `py -m venv .venv`，再运行 `.\.venv\Scripts\python.exe -m pip install -r requirements-mysql.txt -r requirements-hardware.txt`。
2. 启动本机 MySQL。原项目的本机加密数据库配置已复制到新目录，并被 Git 忽略；当前 Windows 用户可继续连接原有的 `songbo` 库。数据库内容仍在 MySQL 中，不会随项目文件夹复制到其他电脑。
3. 在 PowerShell 运行：

   ```powershell
   cd D:\git\songbo\backend_heart\backend
   .\scripts\run.ps1 -Task dbcheck
   .\scripts\run.ps1 -Task dev -Port 8005
   ```

4. 在微信开发者工具中导入 `D:\git\songbo\songbo-miniprogram`，点击“编译”。

详见 [Windows 运行指南](项目运行指南-Windows.md)、[当前项目文件与数据清单](02_文档中心/当前项目文件与数据清单.md) 和 [后端说明](backend_heart/backend/README.md)。

## 整理说明

此次只复制当前项目，没有删除 `D:\project\songbo`。虚拟环境、缓存、会话日志和重复的 14 GB 原始压缩备份没有复制。本机加密数据库配置仅在本机保留，不进入 Git。音频文件已放入目录供本机运行，但被 `.gitignore` 排除；若需要上传代码仓库，应单独规划音频存储或 Git LFS。当前 Git 分支和远端未改动，也未提交或推送。

整理后已通过 MySQL 连接检查，五套 A4 PDF 都能生成。后端测试为 57 通过、3 失败；原目录复测也出现相同的 3 项失败（两项 PPG 信号状态、一项模拟心率字段），因此不是复制引入的问题。
