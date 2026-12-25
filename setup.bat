@echo off
rem One-time install: Python environment, database and web packages. Then use run.bat.
setlocal
cd /d "%~dp0"
where python >nul 2>nul || (echo Python is not installed. Get it from https://www.python.org/downloads/ & goto :fail)
where npm >nul 2>nul || (echo Node.js 22 is not installed. Get it from https://nodejs.org/ & goto :fail)
if exist "backend\.venv\Scripts\python.exe" powershell -NoProfile -ExecutionPolicy Bypass -File "scripts\stop.ps1"
powershell -NoProfile -ExecutionPolicy Bypass -File "scripts\setup.ps1" || goto :fail
echo.
echo Setup finished. Double-click run.bat to start ProspectFlow.
pause
exit /b 0
:fail
echo.
echo Setup did not finish. Read the message above.
pause
exit /b 1
