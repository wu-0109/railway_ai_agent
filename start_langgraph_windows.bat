@echo off
cd /d "%~dp0"
set WORKFLOW_ENGINE=langgraph
echo.
echo   Local URL  : http://127.0.0.1:8000/
echo   LAN URL    : http://192.168.1.102:8000/  (same Wi-Fi, for phone / tablet / friend)
echo   Keep this window OPEN. Press Ctrl+C to stop.
echo.
.venv\Scripts\python.exe -c "import langgraph, langgraph.checkpoint.sqlite" >nul 2>&1
if errorlevel 1 (
  echo   [fix] LangGraph missing, installing requirements-langgraph.txt ...
  .venv\Scripts\python.exe -m pip install -r requirements-langgraph.txt
)
.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000
echo.
echo   Backend stopped.
pause
