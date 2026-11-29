@echo off
chcp 65001 >nul
title Railway Agent V0.3 - Restart
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0service.ps1" -Action restart
echo.
echo (Use this after editing .env or orange-voice.js)
pause
