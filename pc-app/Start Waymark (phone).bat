@echo off
title Waymark towards Forever (phone)
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 waymark_local.py --phone %*
) else (
  python waymark_local.py --phone %*
)
echo.
pause
