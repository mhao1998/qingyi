# 免 Maven 重打 MCP 镜像（应急路径，正式构建仍走 mcp-platform/Dockerfile）。
# 用法：powershell -ExecutionPolicy Bypass -File scripts\rebuild_mcp_image.ps1
# 流程：前端 dist -> 从现有镜像取出 jar -> 清空旧 static 覆盖新 dist -> 重打包 jar -> docker build
# 前置：宿主机需要 Node 18+ / npm 与 Docker；不需要 JDK / Maven。
#       python:3.13-slim 镜像本地没有时会自动拉取（需要网络）。
# 注意：BOOT-INF/lib 下的嵌套 jar 必须保持 Stored（不压缩），否则 Spring Boot 启动器无法加载依赖，
#       因此重打包借用 python:3.13-slim 容器完成（宿主机无需 JDK/Maven）。
param(
    [string]$SourceImage = 'qingyi-mcp-platform:local',
    [string]$TargetImage = 'qingyi-mcp-platform:prebuilt',
    [string]$JarName = 'bear-mcp-single.jar'
)

$ErrorActionPreference = 'Stop'

$root = Split-Path -Parent $PSScriptRoot
$platform = Join-Path $root 'mcp-platform'
$web = Join-Path $platform 'admin-web'
$work = Join-Path $env:TEMP ("mcp-prebuilt-" + (Get-Date -Format 'yyyyMMdd-HHmmss'))
New-Item -ItemType Directory -Path $work -Force | Out-Null
$helper = $null

try {
    Write-Output "[1/4] build admin-web dist"
    if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
        throw '未找到 npm：这条应急路径需要宿主机 Node 18+ / npm'
    }
    Push-Location $web
    try {
        npm run build
        if ($LASTEXITCODE -ne 0) { throw 'npm run build failed' }
    } finally { Pop-Location }
    if (-not (Test-Path (Join-Path $web 'dist\index.html'))) {
        throw "admin-web dist 未生成：$web\dist\index.html 不存在"
    }

    Write-Output "[2/4] extract jar from $SourceImage"
    $containerId = docker create $SourceImage
    if ($LASTEXITCODE -ne 0) { throw "docker create $SourceImage failed" }
    try {
        docker cp "${containerId}:/app/$JarName" (Join-Path $work $JarName)
        if ($LASTEXITCODE -ne 0) { throw 'docker cp jar failed' }
    } finally {
        docker rm $containerId | Out-Null
    }

    Write-Output "[3/4] replace static and repack jar"
    # 重打包依赖 python:3.13-slim（嵌套 jar 需 Stored），本地没有就拉一次
    docker image inspect python:3.13-slim *> $null
    if ($LASTEXITCODE -ne 0) {
        Write-Output '      python:3.13-slim 不在本地，开始拉取…'
        docker pull python:3.13-slim | Out-Null
        if ($LASTEXITCODE -ne 0) { throw 'docker pull python:3.13-slim failed' }
    }
    $stage = Join-Path $work 'stage'
    Copy-Item (Join-Path $work $JarName) (Join-Path $work 'source.zip') -Force
    Expand-Archive -Path (Join-Path $work 'source.zip') -DestinationPath $stage -Force
    $static = Join-Path $stage 'BOOT-INF\classes\static'
    if (Test-Path $static) { Remove-Item $static -Recurse -Force }
    New-Item -ItemType Directory -Path $static -Force | Out-Null
    Copy-Item (Join-Path $web 'dist\*') $static -Recurse -Force

    $repackPy = @'
import os
import zipfile

stage, out = '/w/stage', '/w/out.jar'
with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED, allowZip64=True, strict_timestamps=False) as zf:
    for root, _, files in os.walk(stage):
        rel = os.path.relpath(root, stage).replace(os.sep, '/')
        if rel != '.':
            entry = zipfile.ZipInfo(rel + '/')
            entry.compress_type = zipfile.ZIP_STORED
            zf.writestr(entry, b'')
        for name in files:
            path = os.path.join(root, name)
            arc = name if rel == '.' else rel + '/' + name
            stored = arc.startswith('BOOT-INF/lib/') and arc.endswith('.jar')
            zf.write(path, arc, zipfile.ZIP_STORED if stored else zipfile.ZIP_DEFLATED)

# 产物校验：新前端必须真的进了 jar，否则直接失败，避免打出一个「看起来成功」的旧镜像
with zipfile.ZipFile(out) as check:
    names = check.namelist()
    static_entries = [name for name in names if name.startswith('BOOT-INF/classes/static/')]
    if 'BOOT-INF/classes/static/index.html' not in names:
        raise SystemExit('校验失败：jar 内缺少 BOOT-INF/classes/static/index.html')
    nested = [item for item in check.infolist()
              if item.filename.startswith('BOOT-INF/lib/') and item.filename.endswith('.jar')]
    if not nested or any(item.compress_type != zipfile.ZIP_STORED for item in nested):
        raise SystemExit('校验失败：BOOT-INF/lib 下嵌套 jar 必须全部 Stored')
    print('校验通过：static 条目 %d 个，嵌套 jar %d 个（全部 Stored）' % (len(static_entries), len(nested)))
'@
    $repackScript = Join-Path $work 'repack.py'
    [IO.File]::WriteAllText($repackScript, $repackPy, (New-Object Text.UTF8Encoding($false)))

    $helper = (docker create --entrypoint sh python:3.13-slim -c "sleep 900").Trim()
    if ($LASTEXITCODE -ne 0) { throw 'docker create python helper failed' }
    docker start $helper | Out-Null
    docker exec $helper mkdir -p /w | Out-Null
    docker cp $stage "${helper}:/w/stage"
    if ($LASTEXITCODE -ne 0) { throw 'docker cp stage failed' }
    docker cp $repackScript "${helper}:/w/repack.py"
    docker exec $helper python /w/repack.py
    if ($LASTEXITCODE -ne 0) { throw 'repack failed' }
    $repacked = Join-Path $work 'repacked.jar'
    docker cp "${helper}:/w/out.jar" $repacked
    if ($LASTEXITCODE -ne 0) { throw 'docker cp out.jar failed' }

    Write-Output "[4/4] docker build $TargetImage"
    $buildContext = Join-Path $work 'context'
    New-Item -ItemType Directory -Path $buildContext -Force | Out-Null
    Copy-Item $repacked (Join-Path $buildContext $JarName) -Force
    Copy-Item (Join-Path $platform 'Dockerfile.prebuilt') (Join-Path $buildContext 'Dockerfile') -Force
    docker build -t $TargetImage $buildContext
    if ($LASTEXITCODE -ne 0) { throw 'docker build failed' }

    Write-Output "done: $TargetImage"
    if ($TargetImage -ne 'qingyi-mcp-platform:local') {
        Write-Output "next: docker tag $TargetImage qingyi-mcp-platform:local; docker compose up -d --no-build --force-recreate mcp-platform"
    } else {
        Write-Output "next: docker compose up -d --no-build --force-recreate mcp-platform"
    }
} finally {
    if ($helper) { docker rm -f $helper | Out-Null }
    Remove-Item $work -Recurse -Force -ErrorAction SilentlyContinue
}
