@echo off
cd /d "%~dp0"
if not exist .venv (python -m venv .venv && .venv\Scripts\pip install -r requirements.txt)
set WAYMARK_FAKE_BLIZZARD=1
set WAYMARK_PUBLIC_URL=http://127.0.0.1:8800
set WAYMARK_DATA_DIR=%~dp0data
start "" http://127.0.0.1:8800/dev/phone
.venv\Scripts\uvicorn waymark_server.main:app --port 8800
pause
