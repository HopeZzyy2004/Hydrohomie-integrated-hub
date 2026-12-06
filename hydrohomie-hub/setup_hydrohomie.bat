@echo off
rem One-time setup for a new hub PC. Double-click once. Safe to run again.
cd /d "%~dp0"
where python >nul 2>nul || (echo Python is not installed. Get it from python.org and tick "Add Python to PATH". & pause & exit /b 1)
if not exist ".venv\Scripts\activate.bat" python -m venv .venv
call ".venv\Scripts\activate.bat"
python -m pip install --upgrade pip
pip install -r requirements.txt || (echo Install failed. Check your internet. & pause & exit /b 1)
python scripts\make_env.py
python manage.py migrate || (pause & exit /b 1)
python manage.py collectstatic --noinput
echo.
echo Create the administrator login (you will type a username and password):
python manage.py createsuperuser
python manage.py check_ready
echo.
echo Setup done. Start the hub with start_hydrohomie.bat
pause
