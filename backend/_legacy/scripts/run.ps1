param(
    [ValidateSet("dev", "test", "replay", "list", "stop")]
    [string]$Task = "dev",
    [string]$Scenario = "sustained_tension",
    [int]$Port = 8005,
    [switch]$Demo
)

# 颂钵 B 组后端常用命令封装。
# 用法：.\scripts\run.ps1 -Task dev
#       .\scripts\run.ps1 -Task stop            # 释放被占用的端口
#       .\scripts\run.ps1 -Task replay -Scenario sustained_tension -Demo

$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Push-Location (Join-Path $PSScriptRoot "..")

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
            mamba run -n songbo-b uvicorn app.main:app --host 127.0.0.1 --port $Port --reload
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
            mamba run -n songbo-b python -m pytest tests -q
        }
        "replay" {
            $extra = @("--scenario", $Scenario)
            if ($Demo) { $extra += "--demo" }
            mamba run -n songbo-b python -m scripts.replay_scenario @extra
        }
        "list" {
            mamba run -n songbo-b python -m scripts.replay_scenario --list
        }
    }
}
finally {
    Pop-Location
}
