@echo off
setlocal
cd /d "%~dp0"
if not exist "..\private\tmp" mkdir "..\private\tmp"
set "TEMP=%CD%\..\private\tmp"
set "TMP=%TEMP%"
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"
set "LC_ALL=C"
set "PY=python"
if exist "..\private\venv\Scripts\python.exe" set "PY=..\private\venv\Scripts\python.exe"
"%PY%" -m afnight.preflight
if errorlevel 1 pause
endlocal
