param(
  [ValidateSet('all', 'backend', 'frontend')]
  [string]$Only = 'all'
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot

if ($Only -in @('all', 'backend')) {
  Push-Location (Join-Path $Root 'backend')
  try {
    # -t . 让测试按包导入，tests/__init__.py 才会把数据库指到临时目录
    py -3.11 -m unittest discover -s tests -t . -v
    if ($LASTEXITCODE -ne 0) { throw '后端单测失败' }
  } finally {
    Pop-Location
  }
}

if ($Only -in @('all', 'frontend')) {
  Push-Location (Join-Path $Root 'frontend')
  try {
    npm run typecheck
    if ($LASTEXITCODE -ne 0) { throw '前端类型检查失败' }
    npm test
    if ($LASTEXITCODE -ne 0) { throw '前端单测失败' }
    npm run build
    if ($LASTEXITCODE -ne 0) { throw '前端构建失败' }
  } finally {
    Pop-Location
  }
}
