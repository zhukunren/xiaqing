@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto check
py -3 -m venv .venv
if errorlevel 1 goto failed
goto install
:check
".venv\Scripts\python.exe" -c "import fastapi, uvicorn, websockets, python_multipart" >nul 2>nul
if not errorlevel 1 goto run
:install
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed
:run
".venv\Scripts\python.exe" run.py --open
if errorlevel 1 goto failed
exit /b 0
:failed
echo Startup failed. See README.md for setup instructions.
pause
exit /b 1
