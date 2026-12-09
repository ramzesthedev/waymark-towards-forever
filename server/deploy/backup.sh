#!/bin/sh
# Daily copy of the database (cron: 15 4 * * * /opt/waymark/deploy/backup.sh). Keeps 14 days.
set -e
cd "$(dirname "$0")"
mkdir -p backups
docker compose exec -T api python -c "import sqlite3;s=sqlite3.connect('/data/waymark.sqlite3');d=sqlite3.connect('/data/backup.sqlite3');s.backup(d);d.close()"
docker compose cp api:/data/backup.sqlite3 "backups/waymark-$(date +%F).sqlite3"
find backups -name 'waymark-*.sqlite3' -mtime +14 -delete
