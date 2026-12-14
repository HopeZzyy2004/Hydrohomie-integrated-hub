@echo off
rem Gives phones temporary HTTPS access to only /app/ and /api/app/.
rem The restricted Caddy proxy prevents this tunnel from exposing staff pages or APIs.
where.exe caddy >nul 2>nul
if errorlevel 1 (
    echo Caddy is required. Install Caddy, then run this file again.
    pause
    exit /b 1
)
where.exe cloudflared >nul 2>nul
if errorlevel 1 (
    echo cloudflared is required. Install cloudflared, then run this file again.
    pause
    exit /b 1
)
start "HydroHomie resident-app proxy" caddy run --config "%~dp0CaddyFile.phone-link" --adapter caddyfile
timeout /t 3 /nobreak >nul
curl.exe --silent --fail http://127.0.0.1:8444/api/app/health >nul
if errorlevel 1 (
    echo The restricted proxy could not reach the hub. Start start_hydrohomie.bat first.
    pause
    exit /b 1
)
echo.
echo  On your phone, open the address below WITH  /app/  at the end, for example https://xxxx.trycloudflare.com/app/
echo.
cloudflared tunnel --url http://127.0.0.1:8444
pause
