# Starts PostgreSQL, the API, the background worker and the web app. Logs go to .\logs
$ErrorActionPreference = "Stop"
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
Start-Service_ "api" $py @("manage.py", "runserver", "127.0.0.1:8000", "--noreload") "$root\backend"
Start-Service_ "worker" $py @("manage.py", "run_worker") "$root\backend"
Start-Service_ "web" "npm.cmd" @("run", "dev") "$root\frontend"
Write-Host "Web app:  http://localhost:5173"
Write-Host "API:      http://127.0.0.1:8000/api/v1/openapi.json"
Write-Host "Stop with scripts\stop.ps1"
