@echo off
chcp 65001 >nul
title Railway Agent - ONE CLICK LAUNCHER (KEEP THIS WINDOW OPEN)
cd /d "%~dp0"
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8

set "PY="
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
if not defined PY if exist "C:\Users\1\Desktop\python\python.exe" set "PY=C:\Users\1\Desktop\python\python.exe"
if not defined PY set "PY=python"

"%PY%" launch.py

echo.
echo Service stopped. Press any key to close this window.
pause >nul
