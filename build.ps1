# Builds dist\Resumidor (PyInstaller) and dist\Resumidor-Setup-<version>.exe (Inno Setup 6).
# Usage: .\build.ps1 [-Python <python.exe of a clean venv>] [-Dist <out dir>] [-Work <temp dir>]
param([string]$Python = "python", [string]$Dist = "dist", [string]$Work = "build")
# Native tools write progress to stderr; failures are checked via $LASTEXITCODE.
$ErrorActionPreference = "Continue"
Set-Location $PSScriptRoot

$version = (Select-String -Path resumidor.pyw -Pattern '__version__ = "(.+)"').Matches[0].Groups[1].Value
Write-Host "Building Resumidor $version"

& $Python -m pip install -q --disable-pip-version-check -r requirements.txt pyinstaller
if ($LASTEXITCODE) { throw "pip install failed" }
& $Python -m PyInstaller --noconfirm --clean --windowed --distpath $Dist --workpath $Work --name Resumidor `
    --icon assets\icon.ico --add-data "assets\icon.ico;assets" --add-data "assets\icon.png;assets" `
    --collect-data faster_whisper --collect-binaries ctranslate2 `
    --exclude-module torch --exclude-module tensorflow --exclude-module matplotlib `
    --exclude-module PIL --exclude-module numpy.tests --exclude-module PyInstaller `
    resumidor.pyw
if ($LASTEXITCODE) { throw "PyInstaller failed" }

$iscc = @(
    (Get-Command iscc -ErrorAction SilentlyContinue).Source,
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
) | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
if (-not $iscc) { throw "Inno Setup 6 (ISCC.exe) not found" }
& $iscc /Q "/DAppVersion=$version" "/DDistDir=$((Resolve-Path $Dist).Path)" "/O$((Resolve-Path $Dist).Path)" installer.iss
if ($LASTEXITCODE) { throw "Inno Setup failed" }
Get-Item "$Dist\Resumidor-Setup-$version.exe"
