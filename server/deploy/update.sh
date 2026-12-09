#!/usr/bin/env bash
# Install a newer Waymark server: copy the new waymark-server folder to the VPS, then
#   sudo bash waymark-server/deploy/update.sh
# Keeps .env, the database and the HTTPS certificates. Takes a backup first.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Run it with sudo"; exit 1; }
SRC="$(dirname "$(cd "$(dirname "$0")" && pwd)")"
DEST=/opt/waymark
cd "$DEST/deploy" && ./backup.sh || true
if [ "$SRC" != "$DEST" ]; then
  rsync -a --exclude deploy/.env --exclude deploy/backups "$SRC"/ "$DEST"/ 2>/dev/null || {
    cp "$DEST/deploy/.env" /tmp/waymark.env; cp -r "$SRC"/. "$DEST"/; cp /tmp/waymark.env "$DEST/deploy/.env"; rm /tmp/waymark.env; }
fi
cd "$DEST/deploy" && docker compose up -d --build
sleep 5; docker compose ps
