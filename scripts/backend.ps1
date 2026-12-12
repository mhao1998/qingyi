param(
  [ValidateSet('start', 'stop', 'restart', 'status')]
  [string]$Action = 'start'
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$BackendDir = Join-Path $Root 'backend'
$LogDir = Join-Path $Root 'data\logs'
$PidFile = Join-Path $Root 'data\backend.pid'
$OutLog = Join-Path $LogDir 'backend.out.log'
$Python = 'C:\Users\admin\AppData\Local\Programs\Python\Python313\python.exe'
$Port = 8010

function Get-BackendProcessId {
  if (Test-Path $PidFile) {
    $saved = Get-Content $PidFile -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($saved -and (Get-Process -Id $saved -ErrorAction SilentlyContinue)) { return [int]$saved }
  }
  $listener = Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue |
    Select-Object -First 1
  if ($listener) { return [int]$listener.OwningProcess }
  return $null
}

function Stop-Backend {
  $backendPid = Get-BackendProcessId
  if (-not $backendPid) {
    Write-Output "backend not running"
    return
  }
  Stop-Process -Id $backendPid -Force
  for ($i = 0; $i -lt 20; $i++) {
    if (-not (Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue)) { break }
    Start-Sleep -Milliseconds 250
  }
  if (Test-Path $PidFile) { Remove-Item $PidFile -Force }
  Write-Output "stopped pid $backendPid"
}

function Start-Backend {
  $running = Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue |
    Select-Object -First 1
  if ($running) {
    Write-Output "port $Port already in use by pid $($running.OwningProcess); run restart instead"
    return
  }
  New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
  $inner = "& '$Python' -m uvicorn app.main:app --host 127.0.0.1 --port $Port *>&1 | Out-File -FilePath '$OutLog' -Append"
  $command = "powershell -NoProfile -Command `"$inner`""
  # 通过 WMI 拉起独立进程，避免挂在当前终端/命令会话下，重启时不会产生后台任务失败通知
  $created = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{
    CommandLine      = $command
    CurrentDirectory = $BackendDir
  }
  if ($created.ReturnValue -ne 0) { throw "WMI start failed: $($created.ReturnValue)" }
  $listener = $null
  for ($i = 0; $i -lt 40; $i++) {
    Start-Sleep -Milliseconds 500
    $listener = Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue |
      Select-Object -First 1
    if ($listener) { break }
  }
  if (-not $listener) { throw "backend did not listen on $Port within 20s, check $OutLog" }
  $listener.OwningProcess | Set-Content $PidFile
  Write-Output "started pid $($listener.OwningProcess), log $OutLog"
}

function Show-Status {
  $backendPid = Get-BackendProcessId
  if (-not $backendPid) {
    Write-Output "backend not running"
    return
  }
  try {
    $health = (Invoke-WebRequest -Uri "http://127.0.0.1:$Port/health" -TimeoutSec 5).StatusCode
  } catch {
    $health = 'down'
  }
  Write-Output "pid $backendPid, port $Port, health $health"
}

switch ($Action) {
  'start' { Start-Backend }
  'stop' { Stop-Backend }
  'restart' { Stop-Backend; Start-Backend }
  'status' { Show-Status }
}
