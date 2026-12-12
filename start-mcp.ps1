# 已废弃：统一入口改为 scripts\dev.ps1
# 用法：.\scripts\dev.ps1 start -Only mcp-platform,mcp-admin
Write-Host "start-mcp.ps1 已废弃，转发到 scripts\dev.ps1 start（MCP 平台 8190 + 管理台 5174）" -ForegroundColor Yellow
& (Join-Path $PSScriptRoot 'scripts\dev.ps1') start -Only mcp-platform,mcp-admin
