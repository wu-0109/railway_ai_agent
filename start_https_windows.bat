@echo off
rem 比赛/分享专用：HTTPS 启动，平板和笔记本才能使用麦克风。
cd /d "%~dp0"
setlocal
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8

echo.
echo   === 比赛专用：HTTPS 服务 ===
echo.

.venv\Scripts\python.exe make_cert.py
if errorlevel 1 (
  echo   [ERROR] 证书生成失败。请确认已安装 cryptography 或 openssl。
  pause
  exit /b 1
)

.venv\Scripts\python.exe -c "import langgraph, langgraph.checkpoint.sqlite" >nul 2>&1
if errorlevel 1 (
  echo   [fix] 正在补装 LangGraph 依赖 ...
  .venv\Scripts\python.exe -m pip install -r requirements-langgraph.txt
)

echo.
.venv\Scripts\python.exe lan_url.py --https
echo.
echo   首次在平板/笔记本打开时，浏览器会提示"证书不受信任"：
echo     点「高级」-^> 「继续前往」即可，之后麦克风可用。
echo.

.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --ssl-keyfile certs\key.pem --ssl-certfile certs\cert.pem

echo.
echo   Service stopped.
pause
