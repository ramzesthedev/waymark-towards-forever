# Testing add-on 0.6.0 and Waymark for PC 0.7.0 in the game

About 30 minutes alone, plus 15 minutes with a friend who also has Waymark (for Quest partners,
the crew and ranked duels). Tick each box; if something looks wrong, a screenshot of the chat is
enough.

## 0. Install

1. Quit Waymark.exe (tray icon > Quit), start the new **Waymark.exe 0.7.0**. It updates the add-on
   in the game folder by itself. If the MMORPG is open, type `/reload` (or log out and in).
2. - [ ] Chat says Waymark **0.6.0** at login, with no Lua error.
3. - [ ] `/wm` opens the options window. It now scrolls, with new sections **Friends and groups**,
   **Your journey** and **Gold**. Every new feature has its own box; **Quest partners: how to ask**
   and **Duel rules you offer** change when you click them.

## 1. People Book (alone or in any group)

- [ ] Join a dungeon group (Dungeon Finder or a friend). After the run (at least one boss, or 15
  minutes), leave the dungeon: an **endorse** window lists the group. Endorse one person, click Done.
- [ ] `/wm people` lists the people you met; `/wm people hunter` (any class) filters.
- [ ] `/wm note NAME great tank` saves a note; hover that player later: the tooltip says you met them.
- [ ] Next time you group with someone you met: one chat line "met before…".
- [ ] On the PC: **People Book** page. Search "the priest from Deadmines yesterday" (use a class,
  dungeon and day you really had). The line under "Found" says what Waymark understood.

## 2. Chronicle (alone)

- [ ] `/wm chronicle` shows the latest pages (zones, levels, deaths, runs).
- [ ] Level up once on a level that ends in 0 or 5 (or kill a dungeon boss for the first time): a
  screenshot is taken a second later (the usual "Screen captured" line).
- [ ] Log out (or `/wm sync`), open **Chronicle** on the PC: the page has the screenshot. **Share card**
  opens the picture card.
- [ ] Optional: paste your guild Discord's webhook (Server settings > Integrations > Webhooks), then
  **Post to Discord** on one page and **Post the saga to Discord**.

## 3. Crowd map (alone)

- [ ] Stay 10+ minutes in a busy zone outside dungeons. `/wm crowd` gives a word (quiet, lively, busy,
  packed) and a layer guess.
- [ ] After `/wm sync`, the PC **Crowd map** page shows that zone and hour.

## 4. Market (alone)

- [ ] Open your bags and bank once. At an auction house, search for two things you carry.
- [ ] `/wm sell` (and the line when you open the auction house or a vendor) lists what's worth
  selling. `/wm keep ITEM` removes an item from the list.
- [ ] On the PC: **Market** page > **Fetch prices now**. If Blizzard has no Forever auction data, the
  page shows Blizzard's answer: send me a screenshot of it. Add a price alert for an item you carry.

## 5. Leveling with friends (with a friend)

- [ ] `/wm crew add FRIENDNAME` (both of you add each other). `/wm crew` shows both levels.
- [ ] On the PC **Leveling with friends** page, propose a time; the friend sees it at the next
  `/reload` in the Login Brief and votes with `/wm crew vote 1 yes`. Your vote shows in game too.
- [ ] If one of you is 12+ levels ahead: a red warning. Near the limit: a warning before the level-up.
- [ ] `/wm crew tasks` gives ideas to whoever is ahead.

## 6. Quest partners (with a friend, not grouped, same zone)

- [ ] Both have **Quest partners** on and pick up the same quest. Within 2 minutes one of you gets
  a "team up?" card with the shared quest, the XP check and the crowd. **Ask** sends an invite request;
  the other side's **Invite** button invites (nothing happens without that click).
- [ ] **Mute** stops prompts from that player.

## 7. Ranked duels (with a friend)

- [ ] Both choose the same **Duel rules you offer** in `/wm` (for example "level").
- [ ] Duel each other. The result line says "Ranked duels: won against…" with a rating.
- [ ] `/wm duels` shows the record. On the PC **Ranked duels** page: ratings, and create a duel
  night; after `/reload` the Login Brief shows "Your next match".

## Needs Waymark online (not testable yet)

Checked endorsements, the ladder for each game ruleset, seasons, everyone's crowd counts and votes
from friends' phones away from home. They are built and pass the server tests; they start working
once the server is online.
