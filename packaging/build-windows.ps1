[CmdletBinding()]
param(
    [switch]$SkipDependencies,
    [switch]$SkipInstaller
)

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$python = Join-Path $projectRoot ".venv\Scripts\python.exe"
$icon = Join-Path $PSScriptRoot "TropicoTunes.ico"

if (-not (Test-Path $python)) {
    throw "Ambiente .venv não encontrado. Crie-o com Python 3.11 ou 3.12 antes do build."
}

Set-Location $projectRoot
$buildWork = Join-Path ([IO.Path]::GetTempPath()) ("TropicoTunesBuild-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $buildWork -Force | Out-Null
$buildDist = Join-Path $buildWork "dist"

if (-not $SkipDependencies) {
    & $python -m pip install -r requirements.txt -r packaging\requirements-build.txt
    if ($LASTEXITCODE -ne 0) { throw "Falha ao instalar as dependências de build." }
}

if (-not (Test-Path $icon)) {
    Add-Type -AssemblyName System.Drawing
    $bitmap = New-Object System.Drawing.Bitmap 256, 256
    $graphics = [System.Drawing.Graphics]::FromImage($bitmap)
    $graphics.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
    $graphics.Clear([System.Drawing.Color]::FromArgb(23, 35, 28))
    $limeBrush = New-Object System.Drawing.SolidBrush ([System.Drawing.Color]::FromArgb(231, 255, 87))
    $creamBrush = New-Object System.Drawing.SolidBrush ([System.Drawing.Color]::FromArgb(244, 238, 227))
    $font = New-Object System.Drawing.Font "Arial", 135, ([System.Drawing.FontStyle]::Bold), ([System.Drawing.GraphicsUnit]::Pixel)
    $graphics.DrawString("T", $font, $creamBrush, 67, 46)
    $graphics.FillEllipse($limeBrush, 188, 46, 28, 28)
    $handle = $bitmap.GetHicon()
    $appIcon = [System.Drawing.Icon]::FromHandle($handle)
    $stream = [System.IO.File]::Create($icon)
    $appIcon.Save($stream)
    $stream.Close()
    $appIcon.Dispose()
    $font.Dispose()
    $creamBrush.Dispose()
    $limeBrush.Dispose()
    $graphics.Dispose()
    $bitmap.Dispose()
}

& $python -m PyInstaller `
    --noconfirm `
    --clean `
    --workpath $buildWork `
    --specpath $buildWork `
    --distpath $buildDist `
    --windowed `
    --onedir `
    --name TropicoTunes `
    --icon $icon `
    --version-file (Join-Path $PSScriptRoot "version_info.txt") `
    --add-data "$(Join-Path $projectRoot 'app\templates');app\templates" `
    --add-data "$(Join-Path $projectRoot 'app\static');app\static" `
    --collect-submodules email_validator `
    desktop_launcher.py
if ($LASTEXITCODE -ne 0) { throw "Falha ao gerar o executável." }

$releaseDir = Join-Path $projectRoot "release"
New-Item -ItemType Directory -Path $releaseDir -Force | Out-Null
$portableZip = Join-Path $releaseDir "Tropico-Tunes-Portable-Windows.zip"
if (Test-Path $portableZip) { Remove-Item -LiteralPath $portableZip -Force }
Start-Sleep -Milliseconds 800
tar.exe -a -c -f $portableZip -C (Join-Path $buildDist "TropicoTunes") .
if ($LASTEXITCODE -ne 0) { throw "Falha ao gerar o pacote portátil." }

if (-not $SkipInstaller) {
    $isccCandidates = @(
        "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
        "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
        "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
    )
    $iscc = $isccCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
    if (-not $iscc) {
        throw "Inno Setup 6 não encontrado. Instale com: winget install JRSoftware.InnoSetup"
    }
    & $iscc "/DMySourceDir=$(Join-Path $buildDist 'TropicoTunes')" packaging\TropicoTunes.iss
    if ($LASTEXITCODE -ne 0) { throw "Falha ao gerar o instalador." }
}

Write-Host "Build concluído. Entregáveis disponíveis em: $releaseDir"
