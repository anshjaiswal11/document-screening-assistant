# One-time setup. Everything installs inside this folder (no admin rights, nothing system-wide).
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location "$root\backend"
$python = ""
foreach ($candidate in @("3.12", "3.11", "3.10")) {
    try {
        $path = (& py "-$candidate" -c "import sys; print(sys.executable)" 2>$null)
        if ($LASTEXITCODE -eq 0 -and $path) { $python = $path.Trim(); break }
    } catch { }
}
if (-not $python) {
    throw "A supported Python 3.10, 3.11, or 3.12 installation is required. Python 3.14 is not yet supported by rapidocr-onnxruntime. Install Python 3.12, then re-run this script."
}
if (Test-Path ".venv\pyvenv.cfg") {
    $match = Select-String -Path ".venv\pyvenv.cfg" -Pattern '^version = (\d+\.\d+)' | Select-Object -First 1
    $venvVersion = if ($match) { $match.Matches[0].Groups[1].Value } else { "unknown" }
    if ($venvVersion -notin @("3.10", "3.11", "3.12")) {
        throw "The existing backend/.venv uses Python $venvVersion. Remove only backend/.venv, then re-run setup after installing Python 3.12."
    }
}
if (-not (Test-Path ".venv")) { & $python -m venv .venv }
.\.venv\Scripts\python -m pip install --upgrade pip
.\.venv\Scripts\python -m pip install -r requirements.txt
Set-Location "$root\frontend"
npm install --no-audit --no-fund
npm run build
Set-Location "$root\backend"
.\.venv\Scripts\python -m scripts.calibrate_forensics 80
Write-Host "`nSetup complete. Start the application with:  .\run_demo.ps1" -ForegroundColor Green
