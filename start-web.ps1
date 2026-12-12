# 已废弃：统一入口改为 scripts\dev.ps1
# 用法：.\scripts\dev.ps1 start -Only frontend
Write-Host "start-web.ps1 已废弃，转发到 scripts\dev.ps1 start（前端 5173）" -ForegroundColor Yellow
& (Join-Path $PSScriptRoot 'scripts\dev.ps1') start -Only frontend
