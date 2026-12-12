# 启动 5180 统一网关：静态原型 + /admin 管理台 + /api 代理到 8190
# 用法：cd D:\workspace\yf-listing-agent; .\start-gateway.ps1

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) {
    $Python = "python"
}

Write-Host "统一网关: http://localhost:5180/agents.html"
Write-Host "MCP 管理台: http://localhost:5180/admin/"
& $Python (Join-Path $Root "gateway.py")
