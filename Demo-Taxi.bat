@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run Run-Taxi.bat first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" demo_flow.py
set "TAXI_DEMO_EXIT=%errorlevel%"
pause
exit /b %TAXI_DEMO_EXIT%
