@echo off
rem T-001 start.bat: single-port production mode - build frontend first, then serve from backend on 127.0.0.1:8787.
setlocal
cd /d %~dp0

if not exist backend\.venv\Scripts\python.exe (
  echo [setup] creating python venv...
  python -m venv backend\.venv
  backend\.venv\Scripts\python.exe -m pip install -q --upgrade pip
  backend\.venv\Scripts\python.exe -m pip install -q -r backend\requirements.txt
)

pushd frontend
if not exist node_modules call npm install
call npm run build
if errorlevel 1 (
  echo [error] frontend build failed
  popd
  exit /b 1
)
popd

backend\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8787 --app-dir backend
endlocal
