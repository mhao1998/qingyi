# Local smoke runner: API matrix + optional Playwright page checks.
# Usage:
#   .\scripts\smoke.ps1                 # API + UI against running services
#   .\scripts\smoke.ps1 -ApiOnly        # API only
#   .\scripts\smoke.ps1 -UiOnly         # page checks only
param(
  [switch]$ApiOnly,
  [switch]$UiOnly,
  [string]$ApiBase = 'http://127.0.0.1:8010',
  [string]$UiBase = 'http://127.0.0.1:5173'
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot

if (-not $UiOnly) {
  Write-Output "== API smoke: $ApiBase"
  & py -3.11 (Join-Path $Root 'scripts\smoke_api.py') --base-url $ApiBase
  if ($LASTEXITCODE -ne 0) { throw 'API smoke failed' }
}

if (-not $ApiOnly) {
  Write-Output "== UI smoke: $UiBase"
  & py -3.11 (Join-Path $Root 'scripts\smoke_ui.py') --base-url $UiBase
  if ($LASTEXITCODE -ne 0) { throw 'UI smoke failed' }
}
