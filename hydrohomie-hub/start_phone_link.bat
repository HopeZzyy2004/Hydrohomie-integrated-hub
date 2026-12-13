@echo off
rem Gives the hub a temporary HTTPS address so phones can open the resident app.
rem Start start_hydrohomie.bat first. Look for the https://....trycloudflare.com address below,
rem then open that address followed by /app/ on the phone. Keep this window open.
echo.
echo  On your phone, open the address below WITH  /app/  at the end, for example https://xxxx.trycloudflare.com/app/
echo.
cloudflared tunnel --url http://127.0.0.1:8000
pause
