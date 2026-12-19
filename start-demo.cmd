@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  call uv sync --frozen
  if errorlevel 1 goto failed
)
if not exist "frontend\dist\index.html" (
  pushd frontend
  call npm ci
  if errorlevel 1 goto failed
  call npm run build
  if errorlevel 1 goto failed
  popd
)
echo Home Lab - http://127.0.0.1:8765 - Keep this window open.
".venv\Scripts\python.exe" demo.py
if errorlevel 1 goto failed
exit /b 0
:failed
echo Setup or launch failed. Check README.md.
pause
exit /b 1
