# 当前项目入口

本层包含历史后端 app/ 与最新内层 backend/。2026-12-30 技术审查以 **backend/** 为当前运行与文档目录，不要从本层 app 启动，也不要将本层 docs/ 的 v0.11.0 文件作为验收依据。

- [当前后端 README](backend/README.md)
- [当前技术文档索引](backend/docs/00_当前版本技术文档索引.md)
- [总技术文档](backend/docs/对应关系_生理指标_五音_紧绷程度_颂钵音频.md)

进入 backend/ 后运行 python -m uvicorn app.main:app --host 127.0.0.1 --port 8005。体动本期仅预留，未修改算法代码。外层原 README 保存在内层文档归档目录。
