@echo off
rem Starts the hub AND the phone link in two windows. Double-click this. Keep both windows open.
cd /d "%~dp0"
start "HydroHomie hub" cmd /k start_hydrohomie.bat
timeout /t 8 /nobreak >nul
start "HydroHomie phone link" cmd /k start_phone_link.bat
echo.
echo Two windows opened. In the "phone link" window, find the address ending in .trycloudflare.com
echo Residents open that address followed by /app/   (the address changes every time you restart)
pause
