# qingyi 一键启动（Phase 1）
# 用法：cd D:\workspace\yf-listing-agent; .\start.ps1

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Venv = Join-Path $Root ".venv"
$Python = Join-Path $Venv "Scripts\python.exe"

if (-not (Test-Path $Python)) {
    Write-Host "创建虚拟环境 .venv ..."
    if (Get-Command py -ErrorAction SilentlyContinue) {
        py -3.11 -m venv $Venv
    } else {
        python -m venv $Venv
    }
}

Write-Host "安装最小依赖 ..."
& $Python -m pip install --upgrade pip
& $Python -m pip install -r (Join-Path $Root "backend\requirements.txt")

Write-Host "启动后端 http://127.0.0.1:8010 ..."
Write-Host "前端另开一个终端执行 .\start-web.ps1"
& $Python -m uvicorn app.main:app --app-dir (Join-Path $Root "backend") --host 127.0.0.1 --port 8010 --reload
