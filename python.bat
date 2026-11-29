@echo off
rem Lock python to supported 3.13 so PATH 3.15 cannot corrupt .venv
setlocal
set "BASE=C:\Users\1\.workbuddy\binaries\python\versions\3.13.12\python.exe"
if not exist "%BASE%" set "BASE=C:\Users\1\AppData\Local\Programs\Python\Python313\python.exe"
set "VENV=%~dp0.venv\Scripts\python.exe"
echo(%* | findstr /i /c:"-m venv" >nul
if not errorlevel 1 (
  "%BASE%" %*
  exit /b %errorlevel%
)
if exist "%VENV%" (
  "%VENV%" %*
) else (
  "%BASE%" %*
)
exit /b %errorlevel%
