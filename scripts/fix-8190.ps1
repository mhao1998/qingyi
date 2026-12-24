# 修复 MCP 平台 8190 端口映射
# 背景：Hyper-V 的 winnat 服务会把 8190 划进 TCP 保留段（例如 8125-8224），
# 导致 docker compose 无法把 mcp-platform 映射到宿主机，报 "bind: An attempt was made
# to access a socket in a way forbidden by its access permissions"。
# 用法：右键「以管理员身份运行」PowerShell，执行 .\scripts\fix-8190.ps1
# 流程：停 winnat → 重建 mcp-platform → 恢复 winnat；中间任何一步失败都会恢复 winnat。

$ErrorActionPreference = 'Stop'
$Port = 8190
$Root = Split-Path -Parent $PSScriptRoot
$ComposeFile = Join-Path $Root 'docker-compose.yml'

function Test-Admin {
  ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Test-PortListening([int]$p) {
  [bool](Get-NetTCPConnection -State Listen -LocalPort $p -ErrorAction SilentlyContinue | Select-Object -First 1)
}

if (-not (Test-Admin)) {
  Write-Host '需要管理员权限，正在请求提权（请在 UAC 弹窗点「是」）...' -ForegroundColor Yellow
  Start-Process powershell -Verb RunAs -ArgumentList @(
    '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$PSCommandPath`""
  )
  exit
}

# 端口已经在监听说明映射是好的，不需要动 winnat
if (Test-PortListening $Port) {
  $ownerPid = (Get-NetTCPConnection -State Listen -LocalPort $Port | Select-Object -First 1).OwningProcess
  Write-Host ("端口 {0} 已在监听（pid {1}），无需修复。" -f $Port, $ownerPid) -ForegroundColor Green
  Read-Host '按回车关闭'
  exit 0
}

Write-Host '[1/3] 停止 winnat，释放被保留的端口 ...'
net stop winnat 2>&1 | Out-Host
if ($LASTEXITCODE -ne 0) {
  Write-Host '停止 winnat 失败，请确认当前窗口以管理员权限运行。' -ForegroundColor Red
  Read-Host '按回车关闭'
  exit 1
}

$ok = $false
try {
  Write-Host '[2/3] 重建 mcp-platform 容器 ...'
  docker compose -f $ComposeFile --project-name yf-listing-agent up -d --no-deps --force-recreate mcp-platform 2>&1 | Out-Host
  if ($LASTEXITCODE -ne 0) { throw "docker compose 退出码 $LASTEXITCODE" }

  $deadline = (Get-Date).AddSeconds(60)
  while ((Get-Date) -lt $deadline -and -not (Test-PortListening $Port)) { Start-Sleep -Milliseconds 500 }
  if (-not (Test-PortListening $Port)) { throw "容器已启动，但宿主机 $Port 仍无监听" }

  Write-Host ("      {0} 已映射到宿主机。" -f $Port) -ForegroundColor Green
  $ok = $true
} catch {
  Write-Host ("      修复失败：{0}" -f $_.Exception.Message) -ForegroundColor Red
} finally {
  Write-Host '[3/3] 恢复 winnat ...'
  net start winnat 2>&1 | Out-Host
}

if ($ok) {
  Write-Host ''
  Write-Host '完成：http://127.0.0.1:8190' -ForegroundColor Green
  Read-Host '按回车关闭'
  exit 0
}
Read-Host '按回车关闭'
exit 1
