# 已废弃：统一入口改为 scripts\dev.ps1
# 用法：.\scripts\dev.ps1 start   （或 restart -Only backend）
Write-Host "start.ps1 已废弃，转发到 scripts\dev.ps1 start（后端 8010）" -ForegroundColor Yellow
& (Join-Path $PSScriptRoot 'scripts\dev.ps1') start -Only backend
