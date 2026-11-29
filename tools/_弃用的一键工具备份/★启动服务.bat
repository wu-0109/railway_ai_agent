@echo off
chcp 65001 >nul
title Railway Agent V0.3 - Start
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0service.ps1" -Action start
echo.
echo (You may close this window; the server keeps running in background.)
pause
