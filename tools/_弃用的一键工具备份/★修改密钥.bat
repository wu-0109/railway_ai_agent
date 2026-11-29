@echo off
chcp 65001 >nul
title Railway Agent V0.3 - Edit API Keys
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0service.ps1" -Action config
echo.
pause
