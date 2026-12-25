@echo off
rem Starts database, API, worker and web app, then opens the app in the browser.
setlocal
cd /d "%~dp0"
if not exist "backend\.venv\Scripts\python.exe" (echo Run setup.bat first. & pause & exit /b 1)
powershell -NoProfile -ExecutionPolicy Bypass -File "scripts\start.ps1" -Wait -Open
if errorlevel 1 (echo. & echo The app did not start. See the logs folder. & pause & exit /b 1)
echo.
echo ProspectFlow is running at http://localhost:5173
echo Keep this window open. Press any key to stop the app.
pause >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "scripts\stop.ps1"
