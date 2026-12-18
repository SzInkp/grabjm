@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  echo Python 3 was not found. Install Python 3 and enable the py launcher.
  pause
  exit /b 1
)
py -3 -m pip install -r requirements.txt
if errorlevel 1 (
  echo Dependency installation failed. Check your network and try again.
  pause
  exit /b 1
)
py -3 grabjm.py
if errorlevel 1 pause
endlocal
