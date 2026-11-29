@echo off
chcp 936 >nul
cd /d "%~dp0"
title 终止服务 - 铁路信号演示
setlocal enabledelayedexpansion
echo.
echo  ==========================================================
echo    终止后台服务（端口 8000）
echo  ==========================================================
echo.
set "FOUND="
for /f "tokens=2,4,5" %%a in ('netstat -ano') do if /i "%%b"=="LISTENING" call :kill8000 %%a %%c
echo.
if defined FOUND (
  echo    已向服务进程发送终止命令。
) else (
  echo    说明：刚才没有服务在 8000 端口运行，无需终止。
)
echo.
echo    正在复核端口 8000 ...
ping -n 2 127.0.0.1 >nul
set "STILL="
for /f "tokens=2,4,5" %%a in ('netstat -ano') do if /i "%%b"=="LISTENING" call :mark8000 %%a
if defined STILL (
  echo    结果：端口仍被占用，请在服务窗口按 Ctrl+C。
) else (
  echo    结果：端口 8000 已释放，服务已停止。
)
echo.
echo  ==========================================================
echo    完成。要重新演示，请运行 start_windows.bat
echo  ==========================================================
echo.
echo  按任意键关闭本窗口 ...
pause
exit /b 0

:kill8000
set "ADDR=%~1"
if "%ADDR::8000=%"=="%ADDR%" goto :eof
set "FOUND=1"
echo    正在结束进程 PID %2 ...
taskkill /PID %2 /F /T >nul 2>&1
goto :eof

:mark8000
set "ADDR=%~1"
if "%ADDR::8000=%"=="%ADDR%" goto :eof
set "STILL=1"
goto :eof
