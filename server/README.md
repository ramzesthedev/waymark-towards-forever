# Waymark towards Forever: online server 0.2.0

Version 0.2.0 (8 December 2026). Free and open source (MIT). Unofficial, not affiliated with Blizzard.

The server lets new players set up with no Python and no Blizzard keys of their own, and lets the
phone work anywhere, on Wi-Fi or mobile data:

- **Phone web app** at `/app/` (new in 0.2.0): sign in, characters (Battle.net + add-on), Link my PC
  (QR scanner, link codes, linked PCs), My account (see / delete data). The Android app 0.3 opens it;
  on iPhone it works in Safari (Add to Home Screen). Strict CSP, no outside scripts.

- **Battle.net sign-in for the phone app** through *our* Blizzard client (the secret stays on the server).
- **Link codes**: the app shows `WMF-7K3Q9P`, the player types `/waymark link WMF-7K3Q9P` once.
- **QR pairing** as the no-typing alternative: the PC app shows a QR code, the phone scans and approves.
- **Sync**: the PC uploader sends the add-on's data after every logout.
- **Privacy**: EU hosting, tokens stored hashed or encrypted, Battle.net data never older than 30 days,
  download-my-data and delete-my-data in one call.

The uploader protocol is unchanged: `pc-app/waymark_uploader.py` 0.2.x works as it is
(tested end to end in `tests/test_server.py`).

## Try it on your PC (no Blizzard keys needed)

Needs Python 3.10+. Double-click **`Start server (local test).bat`** (Mac/Linux: `./start_local.sh`).
It installs what it needs once, starts the server with a *fake* Battle.net, and opens
`http://127.0.0.1:8800/dev/phone`, a pretend phone where you can sign in, see the
"Is this the right account?" step, get a link code, approve a PC by QR and delete your data.

Then link a PC by QR in another window. It prints a pairing address: paste it in the pretend
phone's "Scan QR" box, approve, and answer `y` on the PC:

    python clients\pc_pairing.py --api http://127.0.0.1:8800 --name "My PC" --file ..\tests\WaymarkTowardsForever.lua

Now the unchanged uploader sends the sample save file, and the characters show "from battlenet + addon":

    python ..\pc-app\waymark_uploader.py --api http://127.0.0.1:8800 --file ..\tests\WaymarkTowardsForever.lua --once

## Tests

    pip install -r requirements-dev.txt
    python -m pytest tests

34 tests: phone web app and its headers, browser and app sign-in returns, pairing landing, sign-in with PKCE, wrong-account flow, link codes (single use, expiry, retry, rate limit),
sync with the real uploader over HTTP, QR pairing with the reference PC client, export, delete,
30-day purge, deleted characters, expired Battle.net tokens, hashed tokens.

## Put it online

1. Rent a small Linux VPS in the EU (OVHcloud VPS-1, Ubuntu 24.04), point `api.yourdomain` at its IPv4 (A record).
2. In develop.battle.net, create a client with the redirect URL `https://api.yourdomain/v1/auth/battlenet/callback`.
3. Copy this folder to the VPS (`scp Waymark-Server-0.2.0.zip ubuntu@IP:`), unzip, then
   `sudo bash waymark-server/deploy/setup-vps.sh`. It asks for the address, client ID and secret, and does
   the rest: updates, firewall (22/80/443), Docker, HTTPS (Caddy + Let's Encrypt), daily backup at 04:15.
4. Updates later: copy the new folder, `sudo bash waymark-server/deploy/update.sh`.

Manual way: `cd deploy && cp .env.example .env`, fill it in, `docker compose up -d --build`.

## API

| Who | Call | What |
| --- | --- | --- |
| Phone | `GET /v1/auth/battlenet/start?app_redirect&code_challenge&region=eu&switch=0` | Opens Battle.net login (`switch=1` forces the login form for "use a different account") |
| Battle.net | `GET /v1/auth/battlenet/callback` | Returns to the app with a one-time `ticket` |
| Phone | `POST /v1/auth/session {ticket, codeVerifier}` | Session token + BattleTag + characters for "Is this the right account?" (`newAccount` tells the app to `DELETE /v1/me` on "No") |
| Phone | `POST /v1/auth/signout` | Ends this session |
| Phone | `GET /v1/me`, `GET /v1/me/export`, `DELETE /v1/me` | Account, download my data, delete everything |
| Phone | `GET /v1/characters[?refresh=1]`, `GET /v1/characters/{key}` | Battle.net + add-on data merged, with source and time |
| Phone | `POST /v1/link-codes` | New code, valid 30 minutes, replaces any unused one |
| Uploader | `POST /v1/link {code, uploaderVersion}` | `{token}`; codes are single use (a lost answer can be retried for 10 minutes) |
| Uploader | `POST /v1/sync` (Bearer device token) | The add-on payload as in the main README |
| PC | `POST /v1/pair/start {deviceName}` | `pairId`, `pollSecret`, `confirmCode`, QR `url` and `qrSvg` |
| Phone | `GET /v1/pair/{id}`, `POST /v1/pair/{id}/approve` or `/deny` | Shows PC name and code, approves |
| PC | `POST /v1/pair/{id}/poll`, `POST /v1/pair/{id}/confirm` | Poll every 2 s; on `approved` ask "Link to BattleTag?", then confirm for `{token}` |
| Phone | `GET /v1/devices`, `DELETE /v1/devices/{id}[?delete_data=1]` | Linked PCs |
| Anyone | `GET /healthz`, `GET /v1/info`, `GET /privacy` | Health, versions, privacy notice (draft) |
| Phone | `GET /app/` | The phone web app (`/` redirects here). Sign-in returns to `/app/?ticket=` in a browser, or `waymark://auth?ticket=` in the Android app (a page with an "Open the Waymark app" button) |
| Phone camera | `GET /pair/{id}` | Landing page: "Open in the Waymark app" (`waymark://pair?id=`) or "Continue in this browser" |

Errors are `{"error": "text a player can read"}`.

## Rules this follows

Blizzard Developer API Terms: secret never leaves the server (2.12), Battle.net data refreshed or
deleted within 30 days and characters that answer 404 are deleted (2.18), attribution on every
character answer (2.13), no password ever (2.15), data deleted on request (11.3).
Blizzard's limit is 36,000 calls an hour (2.17): the server caches each player's data for 10 minutes.
