$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$BuildPython = Join-Path $ProjectRoot "packaging\venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $BuildPython)) {
    throw "Build environment missing. Create packaging\venv with --system-site-packages, then install packaging\requirements-build.txt."
}
if (-not (Test-Path -LiteralPath (Join-Path $ProjectRoot "whisper-model\model.bin"))) {
    throw "Whisper model missing from whisper-model\. Copy the large-v3-turbo model folder there before building."
}
$env:PATH = (Join-Path $ProjectRoot "runtime") + ";" + $env:PATH
& $BuildPython -m PyInstaller --noconfirm --clean (Join-Path $ProjectRoot "packaging\nafas.spec") `
    --distpath (Join-Path $ProjectRoot "dist") `
    --workpath (Join-Path $ProjectRoot "packaging\build")
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed with exit code $LASTEXITCODE" }
Write-Host "Built: $(Join-Path $ProjectRoot 'dist\NafasStudio\NafasStudio.exe')"
