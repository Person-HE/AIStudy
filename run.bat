@echo off
rem T-001 run.bat: dev mode - start uvicorn (127.0.0.1:8787, --reload) and vite (5173, proxy /api->8787) in parallel.
setlocal
cd /d %~dp0

if not exist backend\.venv\Scripts\python.exe (
  echo [setup] creating python venv...
  python -m venv backend\.venv
  backend\.venv\Scripts\python.exe -m pip install -q --upgrade pip
  backend\.venv\Scripts\python.exe -m pip install -q -r backend\requirements.txt -r backend\requirements-dev.txt
)

start "aistudy-backend" cmd /k "cd /d %~dp0backend && .venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8787 --reload"

if not exist frontend\node_modules (
  pushd frontend
  call npm install
  popd
)
start "aistudy-frontend" cmd /k "cd /d %~dp0frontend && npm run dev"

echo backend: http://127.0.0.1:8787  frontend(dev): http://127.0.0.1:5173
endlocal
