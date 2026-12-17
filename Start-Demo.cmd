@echo off
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0backend"
if not exist ".venv\Scripts\python.exe" (
  echo backend\.venv is missing. See README.md "Quick start" and run "uv sync" first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" scripts\demo.py %*
if errorlevel 1 pause
