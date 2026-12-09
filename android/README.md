# Waymark towards Forever for Android (0.4.0, 8 December 2026)

Unofficial companion for World of Warcraft: Forever, the MMORPG. Not affiliated with Blizzard Entertainment. MIT licence.

The app is a small full-screen shell (no browser bar) with two ways in:

- **Waymark online (anywhere, Wi-Fi or mobile data).** Opens the Waymark online server's phone app
  (`<server>/app/`). Sign in with Battle.net (Blizzard's page opens in a browser tab, then returns
  through `waymark://auth`), then link your PC once (QR code or link code). Waymark.exe 0.5 on the PC
  sends the game add-on's data every time you log out.
- **My PC at home (Wi-Fi).** As before: opens Waymark.exe (phone mode) over your home Wi-Fi, no account.
  Stays as the fallback; each mode's "can't reach" screen offers the other one.

The server address is built in with `WAYMARK_SERVER=https://api.<domain> ./build_apk.sh`. A build
without it (like 0.3.0) asks for the address on the start screen.

Download: `downloads/Waymark-Android-0.4.0.apk` (Android 7.0 or newer).

New in 0.4.0 (needs Waymark.exe 0.6 and the game add-on 0.3.0):
- **Away alerts.** Each time the phone opens Waymark on your PC, the PC hands it the alerts it predicts
  from the last save of the game (an alt's rested XP is full, letters or auction gold arrived, an auction
  ends soon, a raid resets tomorrow, a map pin's time is close). The phone shows each one as a notification
  at its time, even with the app closed, away from home, with no internet and no Waymark server. They are
  put back after a phone restart. Android 13+ asks once to allow notifications.
- **Plan and alerts (offline).** Menu > Plan and alerts: the plan from your PC, plus adding notes, quests,
  shopping and map pins while away. Changes wait on the phone ("waiting to send") and go to the PC the
  next time the phone reaches it over home Wi-Fi; the game loads them at the next login.
- **Poetry book (offline).** Menu > Poetry book: the Verses of Azeroth your characters have found.
- New permissions: notifications, and "run at start-up" (only to put the alerts back after a restart).

New in 0.3.0: Waymark online (works on mobile data), deep links `waymark://auth` and `waymark://pair?id=`,
camera allowed for the server's QR scanner, Battle.net sign-in in a Custom Tab. Same signing key, installs over 0.2.x.

New in 0.2.x: a loading screen on start-up (two Skyborne, the new Forever race, one Alliance and one Horde, lending their power to the app name), about 3 seconds, while the app checks your PC. Same signing key, so it installs over 0.1.0.

## Install on a phone (sideload)

1. Get the APK onto the phone, any of these ways:
   - **From your PC over Wi-Fi (easiest):** put `Waymark-Android-0.4.0.apk` next to `Waymark.exe`
     (needs Waymark 0.3.2). Turn on Phone mode, scan the QR code with the phone camera and tap
     **Get the Android app**.
   - USB cable: copy the APK to the phone's Download folder.
   - Google Drive, or send it to yourself on Discord, then open it on the phone.
2. Tap the downloaded file. Android asks to allow installs from that app (Chrome, Files, Drive):
   tap **Settings**, turn on **Allow from this source**, go back, tap **Install**.
3. Google Play Protect may say the app is unknown, because it isn't on Google Play yet.
   Tap **More details > Install anyway** (or "Scan app" first; it passes).
4. Open **Waymark**, tap **Scan the QR code** and point it at the QR code that Waymark on your PC shows.

Permissions: internet (Waymark online, or your PC on your Wi-Fi), the camera (only while scanning a
QR code), notifications (away alerts) and start-up (puts the alerts back after a phone restart).

## Updating

Install a newer APK over the old one. It must be signed with the same key (see below), or
Android refuses the update and the player has to uninstall first.

## What is where

| Path | What |
| --- | --- |
| `AndroidManifest.xml` | Package `com.waymarkforever.app`, version, permissions, the `waymark://connect?u=` link |
| `src/.../MainActivity.java` | The shell: WebView, saved PC address, reachability check, camera permission, back button, the `WaymarkApp` bridge (answers only the app's own screens, your PC and the Waymark server) |
| `src/.../Alerts.java`, `AlertReceiver.java`, `BootReceiver.java` | Away alerts: AlarmManager, notification channel, rescheduling after a restart |
| `assets/` | The app's own screens (connect + QR scanner, can't reach your PC, how it works, about), served at `https://appassets.androidplatform.net/` |
| `assets/jsQR.min.js` | QR decoder, jsQR 1.4.0 (Apache 2.0, licence in `assets/jsQR-LICENSE.txt`) |
| `res/` | Launcher icons (same gold pin as Waymark.exe; redraw with `tools/make_icons.py`) |
| `build_apk.sh` | Builds and signs the APK with no Android Studio (Ubuntu packages, see the script) |
| `signing/` | **The release signing key and its password. Keep a private backup. Never publish it.** |

Layout rules kept from the prototype: back arrow top left, menu top right on every screen,
dark night + amber look. The menu has: Open my PC's Waymark, Connect to a PC, How it works,
Join our Discord, About Waymark. Inside the PC pages the footer adds **Change PC**.

## Google Play later (checked 6 December 2026)

- Play Console account: one-time US$25 fee, identity verification.
- New **personal** accounts must run a closed test with **at least 12 testers opted in for 14 days in a row**
  before they can publish. Organisation accounts (needs a D-U-N-S number) skip this.
- New apps must target **Android 16 (API 36)** and ship as an **AAB** (App Bundle). This quick build
  targets API 34 for sideloading; for Play it needs a Gradle/Android Studio build (same code), on a PC
  that can download the Android SDK.
- Play needs a privacy policy URL, the Data safety form and an icon (`store/icon-512.png`).
  Name and listing must not suggest Blizzard made the app.
- Android developer verification: from 30 September 2026 in Brazil, Indonesia, Singapore and Thailand,
  apps installed from outside Play must come from a verified developer; the rest of the world follows from 2027.
  Romania is not affected yet. Before then, register the package name and signing key in the
  Android Developer Console, or use "limited distribution" (up to 50 devices, no ID check) for testers.
