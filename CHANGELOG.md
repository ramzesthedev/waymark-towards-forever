# Changelog

Not yet tested in the live game. The phone works on home Wi-Fi only until the Waymark server is online.

## 9 December 2026: add-on 0.7.0, Waymark for PC 0.8.0

- **Party members without Waymark.** The game itself tells Waymark whether a party member has a
  quest that is in your log ("on it, progress unknown" or "not on it"). `/wm share` shares the quest
  with the game's own Share and reads the game's answers: done it, already on it, not eligible,
  accepted, declined, quest log full. What no add-on can know about them: objective counts, quests
  that aren't in your log, and the quests they finished (unless a share tells you).
- **Party on one quest.** Select a quest in your quest log (or `/wm quest NAME`): the panel's top
  shows you and every party member on that quest: on it with objective counts (3/8), ready to
  turn in, done, can take it, not yet (and why), or can't take it, plus where each member is
  (zone and coordinates). Members on the quest get a pin on your world map. Their Waymark sends
  objective counts for their quest log and answers questions about quests they don't have; all on
  the party add-on channel, never in chat. Option "Party on one quest" in `/wm`.
- **Quest chains panel and party sharing.**
  - A small panel that stays on screen (drag it, "-" folds it, `/wm panel` hides it; it hides in
    combat). Click a quest in your quest log and the panel shows its chain; click a line for the
    full card. No typing needed.
  - In a group, every Waymark player sees where each member is in each chain ("Ana: step 3/5
    Investigate Echo Ridge - can take it"), with hints: who can get a quest shared from your log,
    who is ahead. Sent over the party add-on channel only, never in chat. `/wm party` prints it.
  - More exact: the quest log's own names and levels win over the Classic data, the current
    step shows its live objectives, starts say "seen in Forever" or "seen by Ana", and quest
    givers new or changed in Forever are shared with the party.
  - The phone's plan page shows your party's place in each chain (from your last save).
- **Quest chains** (add-on, on/off in `/wm` under Every day, with sub-switches).
  - `/wm chain` (the quest selected in your log) or `/wm chain NAME or ID`: a card with the whole
    chain, a `>>` on your step, done / in log / ready / can take now / not yet / not for you for
    each step, and where the next step starts (NPC, zone, coordinates; or the item or object).
  - The facts of a quest: level and minimum level, Alliance/Horde/race/class only, profession
    needed, items to bring, the quest before it ("any one of"), quests that only send you there
    (breadcrumbs), what it opens next, quests you can only do one of, holiday quests.
  - `/wm prereq NAME`: only the "can I take it?" check. `/wm chains`: every chain you are on and
    its next step. `/wm chains here`: quests you can take in this zone that still give you XP.
  - Tooltips on quest givers: which quests they give you now or later, what you can turn in.
  - World map pins (same pins as the phone plan): your chains' next steps, turn-ins of finished
    chain quests, the quests on your phone plan (or the quest you need before them).
  - A chat line when you take or finish a chain step. A Login Brief section. XP Guard marks grey
    quests ("little XP") and `/wm xp` says how many quests in the zone still give you XP.
  - Phone plan: each planned quest says whether you can take it yet and where it (or the quest it
    needs first) starts. The PC plan page lists your chains with a "Plan it" button for the next step.
  - Data: the game's own record of finished quests (`C_QuestLog.IsQuestFlaggedCompleted`), what
    you saw yourself (who offered a quest and where, which quest an NPC offered right after a
    turn-in: this is how Forever's new and changed quests get in), and 4,311 Classic quests built
    by `tools/build_questdata.py` from pfQuest's MIT-licensed database (`LICENSE-QuestData.txt`).
    No Questie code or data.

## 9 December 2026: add-on 0.6.0, Waymark for PC 0.7.0, server 0.3.0

Seven features that other add-ons already have in some form, each taken further. Every one has an
on/off switch and its settings in `/wm` (new sections: Friends and groups, Your journey, Gold).

- **People Book.** Remembers everyone you group with and every dungeon run you share. After a run,
  one small window lets you endorse people (Kind, Skilled, Teacher, Leader, Fair loot, Lifesaver).
  Only good words: there is no way to rate anyone down. Tooltips say "met before". On the PC and
  phone you search in plain words: "the priest from Deadmines last Tuesday". With Waymark online,
  an endorsement counts only when both players' add-ons recorded the same run.
- **Chronicle.** Milestones (levels, first visits, first boss kills, runs, professions, gold,
  quests, verses, duel streaks) become a photo book: Waymark takes a screenshot at the big
  moments and the PC matches it to the page. Share cards (1200 x 630 PNG), a monthly saga for the
  guild, and a button that posts either to your guild's Discord webhook.
- **Quest partners.** A hidden channel tells Waymark players nearby which quests they have. One
  "team up?" prompt shows shared quests, the XP Guard check (grey mobs, the 13-level dungeon rule),
  how crowded the spot is and whether you are on the same layer. Invites only when you click.
- **Leveling with friends.** A crew of up to 8. Propose play times and vote from the PC or phone;
  a warning before anyone passes the 12-level limit (and at 85 % of the level that would pass
  it); tasks for whoever is ahead; reminders 15 minutes before a session.
- **Crowd map.** Counts players around you every 10 minutes (anonymous numbers only) and guesses
  your layer. The PC shows the next 24 hours and your week for each zone; Waymark online adds
  everyone's counts.
- **Market.** Records your own auction house searches, knows what is in your bags and bank, and
  builds a sell list (`/wm sell`, also at the auction house). The PC fetches Blizzard's own auction
  data with your Battle.net keys once an hour and sends price alerts to the phone. No data from
  other add-ons or sites is used.
- **Ranked duels.** Waymark players agree on duel rules (open, same level, brackets) before a
  duel; results are recorded with a shared code. Ratings per duel rules, guild duel nights with a
  round-robin table you can follow on the phone. With Waymark online: a ladder for each game
  ruleset, checked from both players' reports, with seasons and a cap of 3 rated duels a day for
  the same pair.

Server 0.3.0: `/v1/sync` accepts a `social` part (no People Book notes, no bags), checks
endorsements and duels, keeps anonymous crowd counts; `GET /v1/social` for the PC and phone.
Not deployed yet: everything marked "needs Waymark online" works locally and in tests only.

## 9 December 2026: add-on 0.5.0

- **In-game options menu.** `/wm` (with nothing after it), the minimap button or Options > AddOns
  opens one window with every feature, a short line on what it does, and its settings.
- Trade Shield settings in that window: second click, cool-down seconds, decline strangers,
  big-gift amount.

## 8 December 2026: add-on 0.4.0, Waymark for PC 0.6.0, Android 0.4.0

Add-on
- **Login Brief:** one card at login with hotfixes for your class, professions and zone, new
  letters, auctions about to run out, resets and your plan.
- **XP Guard:** warns when the group's top level stops kill XP; `/wm xp` ranks dungeons for the group.
- **Plan on your phone:** quests, shopping list, map pins with reminders and notes, written on the
  PC or phone and loaded at the next login or `/reload`.
- **Mail Clock:** a countdown for each letter with gold or items, and for auction gold.
- **Trade Shield:** warnings on risky trades and COD letters, plus a record of trades, letters and
  sales. New in 0.4.0: second click on risky trades, a cool-down after a stranger changes the
  trade, and an option to decline trades opened by strangers (off by default). It never accepts,
  clicks or pays for you.
- **Verses of Azeroth:** verses at new places and campfires, riddles in verse, a poetry book.

Waymark for PC 0.6.0
- Pages for the plan, verses, hotfixes, away alerts and the trade record (CSV/JSON export).
- **Away alerts** as Windows notifications: rested XP, letters, auctions, lockouts.
- **Safety Net:** backs up the WTF folder after every session, one-click restore, move to a new PC.

Android 0.4.0
- Away alerts as Android notifications, plan and poetry book offline, home Wi-Fi mode.
- Not yet tried on a real phone.

## 8 December 2026: server 0.2.0

- Battle.net sign-in, link codes, QR pairing, sync and the phone web app. Not deployed yet.

## Earlier

- Waymark for PC 0.5.0 and add-on 0.2.0: first GitHub release (v0.5.0).
