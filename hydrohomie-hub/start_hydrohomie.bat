@echo off
rem Starts the HydroHomie hub. Double-click this file and leave the window open.
cd /d "%~dp0"
if exist ".venv\Scripts\activate.bat" (
  call ".venv\Scripts\activate.bat"
) else if exist "..\.venv\Scripts\activate.bat" (
  call "..\.venv\Scripts\activate.bat"
) else (
  echo Could not find the .venv folder. Run the setup steps in docs\mobile-app.md first.
  pause
  exit /b 1
)
set DJANGO_SETTINGS_MODULE=hydrohomie.settings
echo.
echo HydroHomie hub is starting. Keep this window open. Dashboard: http://127.0.0.1:8000/
echo Resident app: http://127.0.0.1:8000/app/
echo.
python manage.py collectstatic --noinput --clear >nul
python serve.py
pause
