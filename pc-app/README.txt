Waymark towards Forever - app for your PC (0.5.0, 8 December 2026)
Unofficial. Not affiliated with Blizzard Entertainment. Free and open source (MIT).

What it does
  Signs in with your real Battle.net account and shows your World of Warcraft: Forever
  characters: level, gear, professions, talents and stats from Battle.net, plus gold,
  bags, location, pet and quests from the Waymark game addon (if installed).
  Everything runs on your PC. Your keys and sign-in are saved only in
  %USERPROFILE%\.waymark\battlenet.json  (kept when you update Waymark)

Start (Windows 10 / 11) - no Python needed
  1. Unzip, then double-click Waymark.exe. Your browser opens http://localhost:8765
     The first time, Windows may show "Windows protected your PC" (SmartScreen,
     "unknown publisher"). This happens because the app isn't code-signed yet.
     Click "More info", then "Run anyway". Only do this for a Waymark.exe you got
     from the Waymark project itself.
  2. Follow the setup page once:
       - Log in at https://develop.battle.net/access/clients and click "Create Client"
       - Redirect URL:  http://localhost:8765/callback
       - Copy the Client ID and Client Secret into the setup page, pick EU or US
  3. Click "Sign in with Battle.net". The app shows the BattleTag and characters it
     found and asks if this is the right account. Wrong one? Click "No, use a
     different account". Then tap your character.

  There is no black window any more. Waymark sits in the system tray (the icons
  next to the clock; click the ^ arrow if you don't see it). Right-click the
  Waymark pin icon for:
       Open Waymark          opens the app in your browser (or double-click the icon)
       Game add-on...        add-on status, install / update, choose the game folder
       Link to Waymark online...  use your phone anywhere (see "On your phone, anywhere")
       Phone mode            lets a phone on your Wi-Fi open the app
       Show phone address    the private address and a QR code for your phone
       Open settings folder  where your keys, sign-in and log are kept
       Quit Waymark          stops the app
  Double-clicking Waymark.exe again while it runs just opens the browser.

The game add-on is installed for you
  Each time Waymark starts, it finds your World of Warcraft: Forever folder (the
  one Battle.net uses) and installs the Waymark add-on into
      World of Warcraft\_forever_\Interface\AddOns\WaymarkTowardsForever
  If a newer Waymark comes with a newer add-on, it updates it. It writes only that
  one folder and never touches your other add-ons. If the game is open, type
  /reload. Then make sure "Waymark towards Forever" is ticked in the AddOns list
  on the character screen.
  If Waymark can't tell which folder is yours (for example two WoW installs), or
  the game is somewhere unusual: tray icon > "Game add-on..." (or "Fix it" on the
  main page) > Browse for the folder, and pick the World of Warcraft folder.

On your phone, anywhere (Wi-Fi or mobile data) - new in 0.5
  1. On the phone: open the Waymark app (Android) or the Waymark online address in
     the browser (iPhone), choose "Use Waymark online", sign in with Battle.net.
  2. On the PC: right-click the tray icon > "Link to Waymark online...". Click
     "Show a QR code to scan", scan it in the phone app (menu > Link my PC), check
     the 4-letter code matches, approve on the phone, then click "Yes" on the PC.
     Or type the link code the phone shows (WMF-XXXXXX) on the PC page.
  From then on, every time you log out of the game (or /reload, or /waymark sync)
  Waymark sends the add-on's save file to Waymark online within a few seconds, as
  long as Waymark is running. It reads only that one file. "Unlink this PC" stops it.
  The link is saved in %USERPROFILE%\.waymark\config.json

On your phone at home (same Wi-Fi, no account)
  Right-click the tray icon > Phone mode (or "Use on your phone" at the bottom of
  the app's main page). A page with a QR code and a private address opens. Scan
  it with a phone on the same Wi-Fi. If Windows asks about the firewall, allow
  Waymark on private networks only. Do the Battle.net sign-in on the PC.
  The private address stays the same each time you start Waymark, so a phone you
  set up once keeps working. If it ever gets out, use "Make a new private address"
  on the phone page; phones with the old address are then locked out.

  Android app: Waymark-Android-0.3.0.apk is in this zip, next to Waymark.exe.
  Keep it there: with phone mode on, an Android phone that opens the address gets
  "Get the Android app" (downloads it from your PC) and "Open in the Waymark app".
  Installing it: Android asks you to allow installs from your browser or file app
  ("Install unknown apps"), because the app isn't on Google Play yet. Open the app,
  scan the QR code on the PC's phone page, and it opens straight to your
  characters from then on. On iPhone, or without the app: open the address in the
  browser and use "Add to Home Screen" for a Waymark icon.

Options (advanced)
  Make a shortcut to Waymark.exe, open its Properties, and add options after the
  path in "Target", for example:
      "C:\Games\Waymark\Waymark.exe" --wow-path "D:\Games\World of Warcraft"
  --wow-path "<folder>"  your WoW folder, if it's not in the usual place (it's remembered)
  --phone                start with phone mode on
  --port 8766            another port (also change the Blizzard redirect URL to match)
  --no-browser           don't open the browser at start
  --no-addon-install     don't install or update the game add-on at start

Mac, Linux, or running from source
  python3 waymark_local.py           (add --phone for the phone address)
  python3 waymark_app.py             (tray version; needs: pip install pystray pillow segno)
  To build Waymark.exe yourself: run build_exe.ps1 in the source folder.

If something doesn't work
  - Nothing happens on double-click: look for the Waymark icon in the tray, or check
    the log at %USERPROFILE%\.waymark\waymark.log
  - Your antivirus quarantines Waymark.exe: some antivirus tools distrust unsigned
    apps made with Python. Restore it or add an exception, or run from source.
  - Character missing: Battle.net lists characters from level 10, after you log out
    with them. Also turn on "Community Sites and Apps" in your Battle.net account
    privacy settings.
  - "Use a different account" signs you straight back in to the same account: your
    browser is still logged in to Battle.net. Log out at https://account.battle.net/
    first, or open the app's address in a private browser window.
  - Blizzard refuses the http://localhost address: use "Add a character by name"
    on the main page. It works with just the keys.
  - Gold, bags and quests empty: check the add-on is ticked in the game's AddOns
    list, then type /waymark sync in game. If Waymark says the game folder
    wasn't found, choose it under "Game add-on..." in the tray menu.
  - "Windows didn't allow writing": close World of Warcraft and try again, or
    start Waymark once with right-click > Run as administrator.
