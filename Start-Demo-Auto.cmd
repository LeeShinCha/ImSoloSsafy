@echo off
rem One-click demo: installs what is missing (uv, portable PostgreSQL 16) and opens the demo.
rem Add --reset after the file name to recreate the fake members.
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\demo-windows.ps1" %*
if errorlevel 1 pause
