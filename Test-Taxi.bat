@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run Run-Taxi.bat first to prepare Python.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m pip --disable-pip-version-check install -q -r requirements-test.txt
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m pytest -q
if errorlevel 1 goto failed
pause
exit /b 0
:failed
echo See the test output above.
pause
exit /b 1
