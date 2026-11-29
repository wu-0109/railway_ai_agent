@echo off
cd /d "%~dp0"
set WORKFLOW_ENGINE=langgraph
echo.
echo   Backend URL (LangGraph) : http://127.0.0.1:8000/
echo   Keep this window OPEN. Press Ctrl+C to stop.
echo.
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
echo.
echo   Backend stopped.
pause
