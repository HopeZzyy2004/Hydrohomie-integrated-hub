@echo off
rem One-time setup for a new hub PC. Double-click once. Safe to run again.
cd /d "%~dp0"

rem Find a real Python (the Microsoft Store "python" shortcut does not count).
set "PY="
py -3.13 --version >nul 2>nul && set "PY=py -3.13"
if not defined PY py -3.12 --version >nul 2>nul && set "PY=py -3.12"
if not defined PY py -3 --version >nul 2>nul && set "PY=py -3"
if not defined PY python --version >nul 2>nul && set "PY=python"
if not defined PY (
  echo Python is not installed. Install Python 3.13 from python.org, then run this again.
  pause
  exit /b 1
)
echo Using: %PY%
%PY% --version

if not exist ".venv\Scripts\python.exe" %PY% -m venv .venv
if not exist ".venv\Scripts\python.exe" (
  echo Could not create the .venv folder. Install Python 3.13 from python.org and run this again.
  pause
  exit /b 1
)
set "VPY=%~dp0.venv\Scripts\python.exe"

"%VPY%" -m pip install --upgrade pip
"%VPY%" -m pip install -r requirements.txt || (echo Install failed. Check your internet. & pause & exit /b 1)
"%VPY%" scripts\make_env.py || (pause & exit /b 1)
"%VPY%" manage.py migrate || (pause & exit /b 1)
"%VPY%" manage.py collectstatic --noinput
echo.
echo Create the administrator login (you will type a username and password):
"%VPY%" manage.py createsuperuser
"%VPY%" manage.py check_ready
echo.
echo Setup done. Start the hub with start_everything.bat
pause
