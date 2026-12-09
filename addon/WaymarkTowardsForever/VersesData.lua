--[[
  Verses of Azeroth: SAMPLE verses.

  These are placeholders so the system can be tried. Your own poems replace them:
  write them in the Waymark PC app (Verses page) or on your phone, and Waymark
  puts them in Inbox.lua. When your set says "replace the samples", these are
  not shown any more.

  Each verse:
    id        unique text, never reused (the poetry book remembers it)
    kind      "place" (first visit to a zone or subzone), "campfire", or "riddle"
    zone      zone name as the game shows it (English client), for "place" and "riddle"
    subzone   optional, for "place"
    title, text  the poem ("\n" = new line)
    riddle:   mapID, x, y (0..1 map position), radius (0..1), reveal (text shown when found)
]]
local _, ns = ...

ns.SAMPLE_VERSES = {
  { id = "s-goldshire", kind = "place", zone = "Elwynn Forest", subzone = "Goldshire", title = "Goldshire, first evening",
    text = "A lantern sways above the inn,\nthe smith still hums his iron hymn;\nyou came here with an empty purse,\nyou leave it with a single verse." },
  { id = "s-sentinel-hill", kind = "place", zone = "Westfall", subzone = "Sentinel Hill", title = "Sentinel Hill",
    text = "The fields forgot who sowed them last,\nthe scarecrows keep a quiet past;\nup on the hill a torch is lit\nfor those who will not quit." },
  { id = "s-kharanos", kind = "place", zone = "Dun Morogh", subzone = "Kharanos", title = "Kharanos",
    text = "Snow on the roofs and ale in the hall,\nthe mountain listens to it all;\nwarm your hands, the road is long,\nbut every road begins with song." },
  { id = "s-dolanaar", kind = "place", zone = "Teldrassil", subzone = "Dolanaar", title = "Dolanaar",
    text = "Beneath a tree that holds the sky\nthe owls ask nothing, only why;\nwalk softly, for the leaves recall\nthe names of travellers, one and all." },
  { id = "s-razor-hill", kind = "place", zone = "Durotar", subzone = "Razor Hill", title = "Razor Hill",
    text = "Red dust, red sun, a wooden wall,\nthe wind here never sleeps at all;\nyou earn your name with every scar,\nand learn at last how strong you are." },
  { id = "s-bloodhoof", kind = "place", zone = "Mulgore", subzone = "Bloodhoof Village", title = "Bloodhoof Village",
    text = "The grass bends low, the drums are slow,\nthe plains remember long ago;\nsit with the elders, hear them say:\nthe Earth Mother walks your way." },
  { id = "s-brill", kind = "place", zone = "Tirisfal Glades", subzone = "Brill", title = "Brill",
    text = "The lamps are green, the bells are still,\nthe crows keep counsel on the hill;\nyou woke again where hope was thin,\nand chose, this time, to walk back in." },
  { id = "s-crossroads", kind = "place", zone = "The Barrens", subzone = "The Crossroads", title = "The Crossroads",
    text = "Four roads meet where the tall grass ends,\nstrangers become uneasy friends;\nwhichever way your boots will go,\nthe Crossroads always says hello." },

  { id = "s-camp-1", kind = "campfire", title = "By the fire",
    text = "Sit down. The fire asks no name,\nit warms the weary all the same;\nthe stars come out to count the day,\nand rest will find you on your way." },
  { id = "s-camp-2", kind = "campfire", title = "Embers",
    text = "A spark goes up and does not fall,\nit joins the dark above us all;\nso too the hours you leave behind\nbecome the light you'll later find." },
  { id = "s-camp-3", kind = "campfire", title = "Company",
    text = "Two strangers by a single flame\nwill rarely leave it just the same;\nshare bread, share road, share what you know,\nand let the quiet embers glow." },

  { id = "s-riddle-lighthouse", kind = "riddle", zone = "Westfall", mapID = 1436, x = 0.306, y = 0.860, radius = 0.03,
    title = "Riddle of the coast",
    text = "Where fields run out and waves begin,\na tower keeps one eye within;\nit never sleeps, it never blinks:\nstand at its foot and hear it think.",
    reveal = "You found the lighthouse. The sea keeps every secret\nbut this one: someone always leaves a light on." },
  { id = "s-riddle-skull", kind = "riddle", zone = "Durotar", mapID = 1411, x = 0.545, y = 0.095, radius = 0.03,
    title = "Riddle of the red rock",
    text = "North of the gates where warriors train,\na stone head grins through wind and rain;\nits eyes are caves, its teeth are hills:\nwalk to its mouth, if you have the will.",
    reveal = "Skull Rock. Brave, or curious: either way, you came." },
}
