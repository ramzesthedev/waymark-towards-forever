# Waymark towards Forever

An unofficial, free and open source (MIT) companion for the MMORPG World of Warcraft: Forever:
a game add-on, a Windows app, an Android app and an online server.
Not affiliated with Blizzard Entertainment.

**Latest:** game add-on 0.7.0 (Quest chains and party quest sync), Waymark for PC 0.8.0, Android 0.4.0, server 0.3.0 (9 December 2026).

> **Honest status.** Everything below passes automated tests against a fake game API, but has
> **not yet been tested in the live game**. The phone works only on your **home Wi-Fi** (phone and
> PC on the same network) until the Waymark server is online. The server is written and tested
> but not deployed yet.

## Downloads

Ready-to-use builds are on the [Releases page](https://github.com/ramzesthedev/waymark-towards-forever/releases),
not in the code. `Waymark-PC-Windows.zip` (Waymark.exe, no Python needed) and `Waymark-Addon.zip`.

## What it does

Type `/waymark` (or `/wm`) in game to open the options window. Every feature has its own on/off box.

| Feature | In game | With the apps |
| --- | --- | --- |
| **Login Brief** | One card at login: Blizzard hotfixes for your class, professions and zone, letters that arrived, auctions about to run out, resets, and tonight's plan. `/wm brief` | Hotfixes are read by the PC app from Blizzard's hotfix article |
| **XP Guard** | Warns before a pull or an invite when the group's top level stops kill XP (13+ levels above the enemy gives nobody XP, hotfix 14 Nov 2026); shows how much of a dungeon still gives XP; `/wm xp` ranks dungeons for the group | |
| **Plan on your phone** | Quests (tracked), shopping list (counts from your bags), map pins with a time reminder, notes. `/wm plan`, `/wm done N`, `/wm pin LABEL` | Written on the PC or phone, loaded at the next login or `/reload` |
| **Away alerts** | Saves what the alerts need (rested XP, letters, auctions, lockouts) | The PC app predicts them; Windows and Android notifications, no server needed |
| **Mail Clock** | Countdown for each letter with gold or items to another player (60 min in Forever). Your own characters on the same account: instant (as players report). `/wm mail`, `/wm auctions` | Same countdowns on the PC and in phone alerts |
| **Trade Shield** | Warns about big gold from strangers, giving items for nothing, a trade changed after you accepted, and COD asking far more than vendor value. **Second click:** on a risky trade your first click on Trade only shows what you give and get. **Cool-down:** after a stranger changes the trade, the Trade button stays locked a few seconds. **Decline strangers** (off by default): trades opened by strangers are declined; trades you start are kept. Keeps a record of trades, letters and sales. `/wm ledger` | The PC app archives the record and exports CSV/JSON for a support ticket |
| **Safety Net** | | The PC app backs up your WTF folder after every session, with one-click restore and move to a new PC |
| **Verses of Azeroth** | Short verses on discovering a place or sitting at a campfire, and riddles in verse that lead to hidden spots. `/wm riddles`, `/wm book`. Sample verses until the author's own are added | Write verses on the PC; poetry book on the PC and phone |
| **People Book** | Remembers who you grouped with and every dungeon run; after a run, endorse people (Kind, Skilled, Teacher, Leader, Fair loot, Lifesaver: only good words). "Met before" in tooltips. `/wm people priest`, `/wm note NAME text` | Search in plain words on the PC and phone: "the priest from Deadmines last Tuesday". Waymark online counts an endorsement only when both players recorded the run |
| **Chronicle** | Milestones become pages of your story, with screenshots at the big moments. `/wm chronicle` | Photo book on the PC and phone, share cards, a monthly saga and a Discord button |
| **Quest partners** | Waymark players nearby with the same quests: one "team up?" prompt with the XP Guard check, crowding and layer. Invites only on your click. `/wm partners` | |
| **Leveling with friends** | A crew of up to 8: warning before anyone passes the 12-level limit, tasks for whoever is ahead, session reminders. `/wm crew` | Propose play times and vote from the PC or phone |
| **Crowd map** | Counts players nearby every 10 minutes (anonymous numbers) and guesses your layer. `/wm crowd` | Quiet and busy hours for each zone; Waymark online adds everyone's counts |
| **Market** | Records your own auction searches; sell list for bags and bank. `/wm sell`, `/wm keep ITEM` | Blizzard's official auction data (your keys), price alerts on the phone |
| **Ranked duels** | Waymark players agree on duel rules (open, same level, brackets); results and ratings. `/wm duels` | Guild duel nights followed on the phone; with Waymark online, a checked ladder for each game ruleset with seasons |
| **In-game options menu** | A window with every feature, a short line on what it does, and its settings (second click, cool-down seconds, decline strangers, big-gift amount). Open it with `/wm`, the minimap button (drag to move), or Options > AddOns | |

### Limits, by Blizzard's rules

- The add-on can't use the internet. Everything reaches the game only through files the PC app
  writes, loaded at login or `/reload`. The game saves the add-on's file only when you log out,
  reload, or type `/waymark sync`, so the phone updates at those moments, not live.
- Trade Shield never accepts a trade, clicks Trade for you or pays a COD; the game requires your
  own click. It warns, holds back the button for a moment, or declines a stranger's trade.
- It automates nothing: no clicks, movement, casting or buying.

## What is in this repository

| Folder | What it is |
| --- | --- |
| `addon/WaymarkTowardsForever/` | The game add-on (Lua). Copy this folder into `World of Warcraft\_forever_\Interface\AddOns\` |
| `pc-app/` | Waymark for PC (Python): `waymark_local.py` pages, `waymark_app.py` tray, `waymark_features.py` plan, verses, hotfixes, alerts and trade record, `waymark_safety.py` backups, `waymark_social.py` and `waymark_pages.py` People Book, Chronicle, Crowd map, Market, crew and duels. `build_exe.ps1` makes Waymark.exe; `Start Waymark.bat` runs it with Python 3 |
| `android/` | Android app (Android 7.0+): Waymark online, home Wi-Fi mode, away alerts, plan and poetry book offline. Build with `build_apk.sh`; see `android/README.md` |
| `server/` | Online server: Battle.net sign-in, link codes, QR pairing, sync, phone web app, checked endorsements, duel ladders, crowd forecast. See `server/README.md` |
| `tests/` | Automated tests for the add-on and the PC app |
| `build_downloads.py` | Rebuilds the add-on zip and the PC source zip into `../downloads` |
| `CHANGELOG.md` | What changed in each version |

The Android signing key, its password and the server's `.env` file are never stored here
(see `.gitignore`). Keep your own copies backed up privately.

## Install (players)

1. Download `Waymark-Addon.zip` from Releases and unzip it into
   `World of Warcraft\_forever_\Interface\AddOns\`, so that you get
   `AddOns\WaymarkTowardsForever\Core.lua` (not a folder inside a folder).
2. Start the game, enable the add-on on the character screen, log in, type `/wm`.
3. Download `Waymark-PC-Windows.zip`, unzip it and run Waymark.exe. It finds your game folder
   and can install or update the add-on for you. Turn on Phone mode in its tray menu and scan the
   QR code with your phone on the same Wi-Fi.

## What is collected

Only your own characters: name, level, XP and rested XP, class, race, faction, gold, guild name,
zone and map position, hearthstone location, quest log with objectives and timestamps,
professions, equipped gear with item level and durability, your pet, free bag slots, letters and
auctions you own, your own trades, and a list of the last 200 logins, level-ups, deaths, zone
changes and quest accepts or turn-ins.

Never: chat, other players' data beyond the name on your own trade or letter, the combat log,
your password or anything outside the add-on's own file. Values the game marks as hidden
("secret values") are skipped. `/waymark privacy` lists what is stored; `/waymark wipe` deletes it.

## Blizzard rules this follows

Blizzard's UI Add-On Development Policy: the add-on is free, its code is readable, it does not
harm realms or players, has no ads and asks for no donations in game. The PC app reads the
add-on's file and never touches the running game.

Open point: the policy also bars "paid addon-related services". Features built on add-on data stay
free until Blizzard confirms otherwise.

## Tests

Pass on add-on 0.6.0, PC 0.7.0 and server 0.3.0 (9 December 2026):

    python tests/run_addon_test.py                       # add-on in Lua 5.1 against a fake WoW API (pip install lupa): 19 feature groups
    python -m unittest discover -s tests -p "test_*.py"  # PC app pages, plan, verses, hotfixes, alerts, trade record, Safety Net, 0.7 social features
    python pc-app/tests/smoke_test.py                    # the PC app end to end
    python pc-app/tests/online_test.py                   # linking to Waymark online
    cd server && pytest                                  # the server (pip install -r requirements-dev.txt)

The Android app has not been tried on a real phone yet.

**Before calling it ready, check in the live game:**

- [ ] `/dump select(4, GetBuildInfo())` matches an Interface number in the `.toc` (16001 and 120105 are listed)
- [ ] The add-on loads without errors; `/wm` opens the options window; the minimap button works
- [ ] Login Brief shows at login; `/wm xp` and the target warning give sensible levels
- [ ] Mail Clock: send gold to another player and to your own alt, and check the times
- [ ] Trade Shield: a test trade with a friend (gift, change after accept, second click, cool-down)
- [ ] A plan written on the PC appears in game after `/reload`; a map pin shows on the world map
- [ ] A campfire and a first visit to a place open a verse
- [ ] The 0.6 social features: see [TESTING-0.6.md](TESTING-0.6.md)
- [ ] The SavedVariables file appears under `_forever_\WTF\Account\<ACCOUNT>\SavedVariables\` after logout

## Next steps

- Try everything in the live game
- Put the server (`server/`) online in the EU, so the phone works away from home
- Publish the add-on on CurseForge

## License

MIT, see [LICENSE](LICENSE).
