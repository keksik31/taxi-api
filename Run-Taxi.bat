@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto install
py -3.13 -m venv .venv
if exist ".venv\Scripts\python.exe" goto install
if exist "%USERPROFILE%\PycharmProjects\taxi-api\.venv\Scripts\python.exe" "%USERPROFILE%\PycharmProjects\taxi-api\.venv\Scripts\python.exe" -m venv .venv
if exist ".venv\Scripts\python.exe" goto install
python -m venv .venv
if errorlevel 1 goto failed
:install
".venv\Scripts\python.exe" -m pip --disable-pip-version-check install -q -r requirements.txt
if errorlevel 1 goto failed
".venv\Scripts\python.exe" local_setup.py --demo
if errorlevel 1 goto failed
echo Swagger: http://127.0.0.1:8000/docs
".venv\Scripts\python.exe" -m uvicorn main:app --host 127.0.0.1 --port 8000
if errorlevel 1 goto failed
exit /b 0
:failed
echo Taxi API startup failed. See the error above.
pause
exit /b 1
