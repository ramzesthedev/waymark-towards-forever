@echo off
title Waymark towards Forever
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 waymark_local.py %*
) else (
  python waymark_local.py %*
)
echo.
pause
