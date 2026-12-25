# One-time setup: Python 3.12 environment, portable PostgreSQL, database schema, frontend packages.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$env:PYTHONUTF8 = "1"
function Invoke-Step($exe, $arguments) { & $exe @arguments; if ($LASTEXITCODE -ne 0) { throw "$exe failed" } }
# uv is run as a Python module, so it works even when pip's Scripts folder is not on PATH.
& python -c "import uv" 2>$null
if ($LASTEXITCODE -ne 0) { Invoke-Step "python" @("-m", "pip", "install", "uv") }
$py = "$root\backend\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) { Invoke-Step "python" @("-m", "uv", "venv", "--python", "3.12", "$root\backend\.venv") }
Invoke-Step "python" @("-m", "uv", "pip", "install", "--python", $py, "-r", "$root\backend\requirements.txt", "pytest", "pytest-django")
Invoke-Step "npm" @("ci", "--prefix", "$root\infra\pg")
Invoke-Step "npm" @("ci", "--prefix", "$root\frontend")
Invoke-Step $py @("$root\backend\scripts\devdb.py", "start")
Invoke-Step $py @("$root\backend\manage.py", "migrate", "--noinput")
Write-Host "Setup complete. Run scripts\start.ps1"
