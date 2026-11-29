@echo off
chcp 936 >nul
cd /d "%~dp0"
title 打开演示网页 - 铁路信号演示
set "URL=http://127.0.0.1:8000/"
echo.
echo  ==========================================================
echo    演示网址 DEMO URL
echo.
echo    %URL%
echo.
echo    健康检查 : %URL%api/health
echo    橙色流程 : %URL%api/orange/health
echo  ==========================================================
echo.
curl --noproxy "*" -s -o nul -w "   health HTTP status : %%{http_code}\n" http://127.0.0.1:8000/api/health
if errorlevel 1 echo   提示：服务窗口还没开，请先运行 start_windows.bat
echo.
echo    正在用默认浏览器打开 ...
start "" "%URL%"
echo    已打开。若浏览器没弹出，把上面的网址复制进浏览器即可。
echo.
echo  按任意键关闭本窗口 ...
pause
