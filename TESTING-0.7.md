# Testing Quest chains (add-on 0.7.0) in the game

Install only when the game is closed: copy `addon/WaymarkTowardsForever` over the add-on folder
(new files, so `/reload` is not enough: restart the game). Tick each box.

1. - [ ] Chat says Waymark at login with no Lua error. `/wm` shows **Quest chains** under Every day
       with three sub-switches.
2. - [ ] Select a quest in your quest log, type `/wm chain`. A card shows the chain with `>>` on
       your step and where the next step starts.
3. - [ ] `/wm chain The Defias Brotherhood` (or a chain in your zone): levels, start NPC and
       coordinates look right compared with the map. Write down any that differ in Forever.
4. - [ ] `/wm prereq` with a quest of the other faction or another class: "not for you".
5. - [ ] Hover a quest giver: a "Waymark: Quest: ..." line. Hover the NPC where you turn in a
       quest in your log: "Turn in: ...".
6. - [ ] Finish a chain step: chat says "step N of M done. Next: ..." and, after opening the world
       map on that zone, a yellow "!" pin shows the next step.
7. - [ ] Take a quest from a new Forever NPC (a Skyborne zone, a new dungeon quest). `/wm chain` on
       it says "Not in the Classic data" and shows where you saw the giver.
8. - [ ] `/wm chains` and `/wm chains here` list sensible quests. `/wm xp` ends with the quest XP line.
9. - [ ] On the PC plan page, add a quest you can't take yet: after `/wm sync` it says "not yet:
       first finish ..." and where that quest starts. "Plan it" on a chain adds the next step.
10. - [ ] Turn Quest chains off in `/wm`: no tooltip lines, no pins, no chat lines.
11. - [ ] The Quest chains panel appears on the right. Click a quest in your quest log: its chain
        shows at the top marked "(selected)". Click a line: the full card opens. "-" folds it.
12. - [ ] With a friend who also runs Waymark 0.7.0, group up: within a few seconds each panel shows
        the other's step in every chain ("Ana: step 3/5 ... - can take it"). Nothing appears in chat.
13. - [ ] One of you takes a quest from an NPC new in Forever: the other's `/wm chain` on that quest
        says "seen by" the first player.
14. - [ ] Enter combat: the panel hides, and comes back after. Leave the group: the friend's lines go.
15. - [ ] In a group with Waymark friends, select a quest in your log: the panel's top shows each
        friend on it (3/8, ready, done, can take it, not yet and why) and where they are. Open the
        world map: friends on that quest have a group icon pin. `/wm quest NAME` does the same.
16. - [ ] With a friend WITHOUT Waymark: select a quest you both have. The panel says "on it (no
        Waymark: progress unknown)". `/wm share` on a quest they did: "done (the game says)".
17. - [ ] Memory: `/run UpdateAddOnMemoryUsage() print(GetAddOnMemoryUsage("WaymarkTowardsForever"))`
        stays under about 6000 (KB).
