# Rebuild Mira.IDE (standalone Windows build) and zip it. Run from anywhere:
#   powershell -ExecutionPolicy Bypass -File build_cfg\build.ps1
# Output: <build output>\Mira.IDE\dist\Mira.IDE\  and  <build output>\Mira.IDE\Mira.IDE-win64-<version>.zip
#   (build output defaults to <pocket root>\_ship-out\Mira.IDE, gitignored; zips are never committed.
#   Override with MIRA_BUILD_OUT.)
# PyInstaller bundles its own Python 3.12 runtime, so the zip needs no Python on the user's PC.
# The exe opens Mira in a DECK HOST window (Maker_CC\ROM_DECK\shell\deck_host.py is frozen in, in-process: pywebview + WebView2).
# That source must exist next to this repo's Maker_MIRA (or set MIRA_DECK_SHELL). The user's PC needs the WebView2 runtime
# (built into Windows 11 and current Windows 10); the exe says so if it is missing. It never falls back to a browser by itself.
$ErrorActionPreference = "Stop"
$Root = Split-Path $PSScriptRoot -Parent
Set-Location $Root
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..\..")).Path
$Out = if ($env:MIRA_BUILD_OUT) { $env:MIRA_BUILD_OUT } else { Join-Path $RepoRoot "_ship-out\Mira.IDE" }
$Version = (Get-Content (Join-Path $PSScriptRoot "VERSION") -Raw).Trim()
$Venv = Join-Path $PSScriptRoot ".venv"
if (-not (Test-Path "$Venv\Scripts\pyinstaller.exe")) {
  py -3.12 -m venv $Venv
  if ($LASTEXITCODE) { throw "venv (Python 3.12) failed" }
  & "$Venv\Scripts\python.exe" -m pip install -q "pyinstaller>=6.10,<7"
  if ($LASTEXITCODE) { throw "pip install pyinstaller failed" }
}
& "$Venv\Scripts\python.exe" -c "import importlib.util,sys;sys.exit(0 if importlib.util.find_spec('webview') else 1)"
if ($LASTEXITCODE) {
  & "$Venv\Scripts\python.exe" -m pip install -q "pywebview>=5.0,<7"   # what Deck Host itself needs (shell\requirements.txt)
  if ($LASTEXITCODE) { throw "pip install pywebview failed" }
}
$Py = & "$Venv\Scripts\python.exe" -c "import sys;print('%d.%d' % sys.version_info[:2])"
if ($Py -ne "3.12") { throw "build venv is Python $Py, want 3.12" }
Remove-Item (Join-Path $Out "dist"), (Join-Path $Out "work") -Recurse -Force -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force $Out | Out-Null
& "$Venv\Scripts\pyinstaller.exe" --noconfirm --distpath (Join-Path $Out "dist") --workpath (Join-Path $Out "work") build_cfg\mira_ide.spec
if ($LASTEXITCODE) { throw "pyinstaller failed" }
$Zip = Join-Path $Out "Mira.IDE-win64-$Version.zip"
Remove-Item $Zip -Force -ErrorAction SilentlyContinue
Compress-Archive -Path (Join-Path $Out "dist\Mira.IDE") -DestinationPath $Zip -CompressionLevel Optimal
"built: $Zip ($((Get-Item $Zip).Length) bytes)"