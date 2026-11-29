@echo off
chcp 65001 >nul
title Railway Agent V0.3 - Stop
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0service.ps1" -Action stop
echo.
pause
