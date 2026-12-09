#!/usr/bin/env bash
# Waymark online: one-time setup on a fresh Ubuntu 24.04 VPS (OVHcloud VPS-1 or similar).
#
#   sudo bash setup-vps.sh
#
# Asks for: the server's address (api.<your domain>), the Blizzard client ID and secret.
# Does: system updates + automatic security updates, firewall (SSH, HTTP, HTTPS only),
# Docker, the Waymark server with free HTTPS (Caddy + Let's Encrypt), daily database backup.
# Safe to run again: it keeps an existing .env and secret key.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Run it with sudo:  sudo bash $0"; exit 1; }
HERE="$(cd "$(dirname "$0")" && pwd)"          # .../waymark-server/deploy
SRC="$(dirname "$HERE")"
DEST=/opt/waymark
say() { printf '\n\033[1;33m== %s\033[0m\n' "$*"; }

say "1/6 System updates"
export DEBIAN_FRONTEND=noninteractive
apt-get update -q
apt-get -y -q upgrade
apt-get install -y -q ca-certificates curl ufw unattended-upgrades openssl dnsutils
dpkg-reconfigure -f noninteractive unattended-upgrades || true

say "2/6 Firewall: only SSH (22), HTTP (80) and HTTPS (443)"
ufw allow OpenSSH >/dev/null
ufw allow 80/tcp >/dev/null
ufw allow 443/tcp >/dev/null
ufw --force enable

say "3/6 Docker"
if ! command -v docker >/dev/null || ! docker compose version >/dev/null 2>&1; then
  apt-get install -y -q docker.io docker-compose-v2
fi
systemctl enable --now docker

say "4/6 Waymark server files in $DEST"
mkdir -p "$DEST"
if [ "$SRC" != "$DEST" ]; then
  cp -r "$SRC"/. "$DEST"/
fi
cd "$DEST/deploy"
if [ ! -f .env ]; then
  read -rp "Server address without https:// (for example api.mydomain.com): " DOMAIN
  DOMAIN="${DOMAIN#https://}"; DOMAIN="${DOMAIN%%/*}"
  read -rp "Blizzard Client ID: " BNET_ID
  read -rsp "Blizzard Client Secret (hidden while you type): " BNET_SECRET; echo
  read -rp "Region most players use, eu or us [eu]: " REGION; REGION="${REGION:-eu}"
  KEY="$(openssl rand -base64 32 | tr '+/' '-_')"
  umask 077
  cat > .env <<ENV
WAYMARK_DOMAIN=$DOMAIN
WAYMARK_PUBLIC_URL=https://$DOMAIN
BNET_CLIENT_ID=$BNET_ID
BNET_CLIENT_SECRET=$BNET_SECRET
WAYMARK_DEFAULT_REGION=$REGION
WAYMARK_SECRET_KEY=$KEY
WAYMARK_APP_REDIRECTS=waymark://auth
WAYMARK_INACTIVE_DAYS=365
ENV
  chmod 600 .env
  echo "Saved $DEST/deploy/.env (readable by root only). Keep a private copy of WAYMARK_SECRET_KEY."
else
  echo "Keeping the existing $DEST/deploy/.env"
fi
DOMAIN="$(sed -n 's/^WAYMARK_DOMAIN=//p' .env)"

say "5/6 Checking that $DOMAIN points to this server"
MYIP="$(curl -4 -s https://api.ipify.org || true)"
DNSIP="$(dig +short A "$DOMAIN" | tail -1)"
echo "This server: ${MYIP:-unknown}   $DOMAIN: ${DNSIP:-not found yet}"
if [ -n "$MYIP" ] && [ "$MYIP" != "$DNSIP" ]; then
  echo "The domain doesn't point here yet. Add an A record '$DOMAIN -> $MYIP' at your domain registrar,"
  echo "wait 5-30 minutes, then run this script again. (The HTTPS certificate needs it.)"
  exit 2
fi

say "6/6 Starting Waymark (first build takes 1-3 minutes)"
docker compose up -d --build
chmod +x backup.sh update.sh 2>/dev/null || true
( crontab -l 2>/dev/null | grep -v waymark/deploy/backup.sh; echo "15 4 * * * $DEST/deploy/backup.sh >/dev/null 2>&1" ) | crontab -
for i in $(seq 1 40); do
  if curl -fs "https://$DOMAIN/healthz" >/dev/null 2>&1; then
    echo; curl -s "https://$DOMAIN/healthz"; echo
    say "Waymark online is live: https://$DOMAIN/app/"
    exit 0
  fi
  sleep 5
done
echo "Started, but https://$DOMAIN/healthz didn't answer yet. See: cd $DEST/deploy && docker compose logs --tail=50"
exit 1
