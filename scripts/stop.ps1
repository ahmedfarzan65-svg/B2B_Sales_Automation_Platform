# Stops only the processes started by start.ps1, then PostgreSQL.
$root = Split-Path -Parent $PSScriptRoot
foreach ($name in "web", "worker", "api") {
    $file = "$root\logs\$name.pid"
    if (Test-Path $file) {
        taskkill /PID (Get-Content $file) /T /F 2>$null | Out-Null
        Remove-Item $file
    }
}
& "$root\backend\.venv\Scripts\python.exe" "$root\backend\scripts\devdb.py" stop
