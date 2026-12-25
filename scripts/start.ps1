# Starts PostgreSQL, the API, the background worker and the web app. Logs go to .\logs
# -Wait: return only once the web app answers through to the API. -Open: open it in the browser.
param([switch]$Wait, [switch]$Open)
$ErrorActionPreference = "Stop"
function Test-Port($port) { [bool](Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) }
function Show-App {
    if ($Wait) {
        $deadline = (Get-Date).AddSeconds(120)
        while ($true) {
            try { Invoke-WebRequest "http://localhost:5173/api/v1/auth/csrf" -UseBasicParsing -TimeoutSec 5 | Out-Null; break }
            catch { if ((Get-Date) -gt $deadline) { throw "the app did not answer within 120 seconds" }; Start-Sleep 2 }
        }
    }
    if ($Open) { Start-Process "http://localhost:5173" }
}
# Starting a second copy would leave two sets of servers fighting over the same ports.
if ((Test-Port 8000) -and (Test-Port 5173)) { Write-Host "Already running."; Show-App; exit 0 }
if ((Test-Port 8000) -or (Test-Port 5173)) { throw "Port 8000 or 5173 is in use. Run scripts\stop.ps1 and try again." }
$root = Split-Path -Parent $PSScriptRoot
$env:PYTHONUTF8 = "1"
$py = "$root\backend\.venv\Scripts\python.exe"
New-Item -ItemType Directory -Force "$root\logs" | Out-Null
& $py "$root\backend\scripts\devdb.py" start
if ($LASTEXITCODE -ne 0) { throw "database did not start" }
& $py "$root\backend\manage.py" migrate --noinput
if ($LASTEXITCODE -ne 0) { throw "migrations failed" }
function Start-Service_($name, $exe, $arguments, $dir) {
    $p = Start-Process -FilePath $exe -ArgumentList $arguments -WorkingDirectory $dir -PassThru -WindowStyle Hidden `
        -RedirectStandardOutput "$root\logs\$name.out.log" -RedirectStandardError "$root\logs\$name.err.log"
    $p.Id | Set-Content "$root\logs\$name.pid"
}
Start-Service_ "api" $py @("-m", "waitress", "--listen=127.0.0.1:8000", "--threads=8", "config.wsgi:application") "$root\backend"
Start-Service_ "worker" $py @("manage.py", "run_worker") "$root\backend"
Start-Service_ "web" "npm.cmd" @("run", "dev") "$root\frontend"
Write-Host "Web app:  http://localhost:5173"
Write-Host "API:      http://127.0.0.1:8000/api/v1/openapi.json"
Write-Host "Stop with scripts\stop.ps1"
Show-App
