#!/bin/sh
cd "$(dirname "$0")"
[ -d .venv ] || { python3 -m venv .venv && .venv/bin/pip install -r requirements.txt; }
WAYMARK_FAKE_BLIZZARD=1 WAYMARK_PUBLIC_URL=http://127.0.0.1:8800 WAYMARK_DATA_DIR=./data exec .venv/bin/uvicorn waymark_server.main:app --port 8800
