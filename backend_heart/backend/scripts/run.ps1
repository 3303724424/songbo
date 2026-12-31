param(
    [ValidateSet("dev", "test", "replay", "list", "stop", "dbcheck", "migrate-logs")]
    [string]$Task = "dev",
    [string]$Scenario = "sustained_tension",
    [int]$Port = 8005,
    [switch]$Demo,
    [switch]$Lan,
    [switch]$Apply,
    [int]$LimitFiles = 0
)

# 颂钵 B 组后端常用命令封装。
# 用法：.\scripts\run.ps1 -Task dev
#       .\scripts\run.ps1 -Task stop            # 释放被占用的端口
#       .\scripts\run.ps1 -Task replay -Scenario sustained_tension -Demo

$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Push-Location (Join-Path $PSScriptRoot "..")

# 本机完成 MySQL 初始化后，沿用原启动命令；项目账号密码只从当前
# Windows 用户可解密的文件读取，不写入代码或命令行。
$localMySqlLoaded = $false
$localMySqlSecret = Join-Path $PSScriptRoot '..\data\mysql-local-app.pwd'
if (-not $env:SONGBO_DATABASE_BACKEND -and (Test-Path -LiteralPath $localMySqlSecret)) {
    Add-Type -AssemblyName System.Security
    $protectedBytes = [Convert]::FromBase64String((Get-Content -LiteralPath $localMySqlSecret -TotalCount 1))
    $plainBytes = [Security.Cryptography.ProtectedData]::Unprotect($protectedBytes, $null, [Security.Cryptography.DataProtectionScope]::CurrentUser)
    $env:SONGBO_MYSQL_PASSWORD = [Text.Encoding]::UTF8.GetString($plainBytes)
    $env:SONGBO_DATABASE_BACKEND = 'mysql'
    $env:SONGBO_MYSQL_HOST = '127.0.0.1'
    $env:SONGBO_MYSQL_PORT = '3306'
    $env:SONGBO_MYSQL_USER = 'songbo_app'
    $env:SONGBO_MYSQL_DATABASE = 'songbo'
    $localMySqlLoaded = $true
}

# 优先使用本项目虚拟环境。可执行文件与参数分开保存，避免 PowerShell
# 将 mamba 参数数组当作一个命令名称执行。
$mamba = Get-Command mamba -ErrorAction SilentlyContinue
$venvPython = Join-Path $PSScriptRoot "..\.venv\Scripts\python.exe"
if (Test-Path $venvPython) {
    $pythonCommand = (Resolve-Path $venvPython).Path
    $pythonPrefixArgs = @()
} elseif ($mamba) {
    $pythonCommand = $mamba.Source
    $pythonPrefixArgs = @("run", "-n", "songbo-b", "python")
} else {
    Write-Host "未找到 mamba，也未找到 .venv\Scripts\python.exe。" -ForegroundColor Red
    Write-Host "请安装 mamba（mamba create -n songbo-b）或创建虚拟环境后重试。" -ForegroundColor Red
    exit 1
}

# 返回监听指定端口的进程 PID，没有则返回 $null。
# 用 netstat 解析而非 Get-NetTCPConnection：后者在部分机器/权限下会抛错，
# 且这里只需"有/没有"，fail-open（查不到就当作没占用）比误拦更安全。
function Get-PortOwner([int]$p) {
    try {
        $m = netstat -ano |
            Select-String -Pattern "^\s*TCP\s+\S+:$p\s+\S+\s+LISTENING\s+(\d+)\s*$" |
            Select-Object -First 1
        if ($m) { return [int]$m.Matches[0].Groups[1].Value }
    } catch { }
    return $null
}

# PID -> 进程名，查不到就返回 "unknown"
function Get-ProcName([int]$procId) {
    try {
        $n = (Get-Process -Id $procId -ErrorAction Stop).ProcessName
        if ($n) { return $n }
    } catch { }
    return "unknown"
}

try {
    switch ($Task) {
        "dev" {
            # 默认 8005：8000/8001/8010 已被本机其它项目占用
            $owner = Get-PortOwner $Port
            if ($owner) {
                $name = Get-ProcName $owner
                Write-Host ""
                Write-Host "端口 $Port 已被占用：PID $owner ($name)" -ForegroundColor Yellow
                Write-Host "  这通常是上次没退干净的 uvicorn。二选一：" -ForegroundColor Yellow
                Write-Host "    1) 释放它：  .\scripts\run.ps1 -Task stop -Port $Port" -ForegroundColor Yellow
                Write-Host "    2) 换端口：  .\scripts\run.ps1 -Task dev -Port 8006" -ForegroundColor Yellow
                Write-Host ""
                exit 1
            }
            $hostAddr = if ($Lan) { "0.0.0.0" } else { "127.0.0.1" }
            $ccyBackend = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..\..\backend')).Path
            $reportApp = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\app')).Path
            Push-Location $ccyBackend
            try {
                & $pythonCommand @pythonPrefixArgs -B -m uvicorn app.miniprogram:app --host $hostAddr --port $Port --reload --reload-dir $ccyBackend --reload-dir $reportApp
                if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
            } finally {
                Pop-Location
            }
        }
        "stop" {
            $owner = Get-PortOwner $Port
            if (-not $owner) {
                Write-Host "端口 $Port 空闲，无需处理。" -ForegroundColor Green
                exit 0
            }
            $name = Get-ProcName $owner
            Write-Host "结束占用端口 $Port 的进程：PID $owner ($name)" -ForegroundColor Yellow
            Stop-Process -Id $owner -Force -ErrorAction SilentlyContinue
            Start-Sleep -Milliseconds 800
            if (Get-PortOwner $Port) {
                Write-Host "释放失败，请用管理员权限重试。" -ForegroundColor Red
                exit 1
            }
            Write-Host "端口 $Port 已释放。" -ForegroundColor Green
        }
        "test" {
            & $pythonCommand @pythonPrefixArgs -m pytest tests -q
        }
        "replay" {
            $extra = @("--scenario", $Scenario)
            if ($Demo) { $extra += "--demo" }
            & $pythonCommand @pythonPrefixArgs -m scripts.replay_scenario @extra
        }
        "list" {
            & $pythonCommand @pythonPrefixArgs -m scripts.replay_scenario --list
        }
        "dbcheck" {
            & $pythonCommand @pythonPrefixArgs -c "from app.records_db import create_records_repository; from app.manager import SessionManager; repo=create_records_repository(); manager=SessionManager(); print('MySQL 连接正常，体验记录表和会话事件表可用' if repo.__class__.__name__ == 'MySQLRecordRepository' else 'SQLite 连接正常')"
            if ($LASTEXITCODE -ne 0) { throw '数据库检查失败' }
        }
        "migrate-logs" {
            $migrationArgs = @('-m', 'scripts.migrate_session_logs_to_mysql')
            if ($Apply) { $migrationArgs += '--apply' }
            if ($LimitFiles -gt 0) { $migrationArgs += @('--limit-files', [string]$LimitFiles) }
            & $pythonCommand @pythonPrefixArgs @migrationArgs
            if ($LASTEXITCODE -ne 0) { throw '日志迁移失败' }
        }
    }
}
finally {
    if ($localMySqlLoaded) {
        foreach ($name in @('SONGBO_DATABASE_BACKEND','SONGBO_MYSQL_HOST','SONGBO_MYSQL_PORT','SONGBO_MYSQL_USER','SONGBO_MYSQL_PASSWORD','SONGBO_MYSQL_DATABASE')) {
            Remove-Item "Env:\$name" -ErrorAction SilentlyContinue
        }
    }
    Pop-Location
}
