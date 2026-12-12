# 启动前端工作台
# 用法：cd D:\workspace\yf-listing-agent; .\start-web.ps1

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location (Join-Path $Root "frontend")

if (-not (Test-Path "node_modules")) {
    Write-Host "安装前端依赖 ..."
    npm install
}

Write-Host "启动前端 http://127.0.0.1:5173 ..."
npm run dev -- --host 127.0.0.1 --port 5173
