@echo off
cd /d "%~dp0"
echo ==========================================================
echo   STEP 1   python --version
echo ==========================================================
call python.bat --version
echo.
echo   STEP 2   python -m venv .venv
call python.bat -m venv .venv
if errorlevel 1 goto :fail
echo.
echo   STEP 3   .venv\Scripts\python.exe -m pip install -r requirements-langgraph.txt
.venv\Scripts\python.exe -m pip install -r requirements-langgraph.txt
if errorlevel 1 goto :fail
echo.
echo   SETUP OK.  Now start the backend:
echo   .venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
echo.
pause
exit /b 0
:fail
echo   SETUP FAILED. See the message above.
pause
exit /b 1
