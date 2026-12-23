# Deprecated / 已弃用
#
# 这个 PowerShell 版本已经废弃：Windows PowerShell 5.1 在读取不带 BOM 的 UTF-8
# 脚本时会把中文字符串解析错，导致语法错误。请改用 Python 版本：
#
#   mamba run -n songbo-b python -m scripts.demo_session
#   mamba run -n songbo-b python -m scripts.demo_session --scenario motion_artifact
#
# 保留此文件只为避免旧命令静默失败。

Write-Host "Deprecated: use 'mamba run -n songbo-b python -m scripts.demo_session'" -ForegroundColor Yellow
exit 1
