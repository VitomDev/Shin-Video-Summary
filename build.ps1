# Builds the app (PyInstaller) and the Windows installer (Inno Setup 6).
# Usage: .\build.ps1 [-Python <python.exe of a clean venv>] [-Dist <out dir>] [-Work <temp dir>]
# Output: <Dist>\DestilSetup.exe
param([string]$Python = "python", [string]$Dist = "dist", [string]$Work = "build")
# Native tools write progress to stderr; failures are checked via $LASTEXITCODE.
$ErrorActionPreference = "Continue"
Set-Location $PSScriptRoot

$version = (Select-String -Path destil\__init__.py -Pattern '__version__ = "(.+)"').Matches[0].Groups[1].Value
Write-Host "Building Destil Video $version"

& $Python -m pip install -q --disable-pip-version-check -r requirements.txt pyinstaller
if ($LASTEXITCODE) { throw "pip install failed" }
& $Python -m unittest discover -s tests -t .
if ($LASTEXITCODE) { throw "Tests failed" }
& $Python tools\gen_notices.py
if ($LASTEXITCODE) { throw "Notices failed" }
# Deno solves YouTube's JS challenges for yt-dlp; shipped in bin\ so it works without Node or Deno installed.
$deno = (& $Python -c "import deno; print(deno.find_deno_bin())").Trim()
if ($LASTEXITCODE -or -not (Test-Path $deno)) { throw "Deno binary not found (pip install deno)" }

& $Python -m PyInstaller --noconfirm --clean --windowed --distpath $Dist --workpath $Work --name "Destil Video" `
    --icon assets\icon.ico --add-data "assets\icon.ico;assets" --add-data "assets\icon.png;assets" `
    --add-data "THIRD_PARTY_NOTICES.md;." --add-data "LICENSE;." `
    --collect-data faster_whisper --collect-binaries ctranslate2 --collect-all yt_dlp_ejs --copy-metadata yt-dlp --copy-metadata yt-dlp-ejs `
    --add-binary "$deno;bin" `
    --exclude-module torch --exclude-module tensorflow --exclude-module matplotlib `
    --exclude-module PIL --exclude-module numpy.tests --exclude-module PyInstaller `
    destil_video.pyw
if ($LASTEXITCODE) { throw "PyInstaller failed" }

$iscc = @(
    (Get-Command iscc -ErrorAction SilentlyContinue).Source,
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
) | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
if (-not $iscc) { throw "Inno Setup 6 (ISCC.exe) not found" }
$distFull = (Resolve-Path $Dist).Path
& $iscc /Q "/DAppVersion=$version" "/DDistDir=$distFull" "/O$distFull" installer.iss
if ($LASTEXITCODE) { throw "Inno Setup failed" }
Get-Item "$Dist\DestilSetup.exe"
