"""Builds addon/WaymarkTowardsForever/QuestData.lua (quest chains data) from pfQuest's database.

Source: pfQuest by Shagu, MIT licence (https://github.com/shagu/pfQuest), pinned to one commit
so the data never changes by accident. pfQuest's Vanilla data was made from the VMaNGOS
project's world database. See addon/WaymarkTowardsForever/LICENSE-QuestData.txt.

    python tools/build_questdata.py            # downloads into tools/.pfquest-cache
    python tools/build_questdata.py DIR        # uses pfQuest db files already in DIR

Needs: pip install lupa
"""
import pathlib
import sys
import urllib.request

from lupa.lua51 import LuaRuntime

PFQUEST_COMMIT = "104f35678ca39ab1fb78b655f815cc7016f5e0c8"
FILES = ["quests.lua", "units.lua", "objects.lua", "enUS/quests.lua", "enUS/units.lua",
         "enUS/objects.lua", "enUS/items.lua", "enUS/zones.lua", "enUS/professions.lua"]
root = pathlib.Path(__file__).resolve().parent.parent
out = root / "addon" / "WaymarkTowardsForever" / "QuestData.lua"

# Quests that were never in the game (test, unused, not yet implemented)
JUNK = ("UNUSED", "NYI", "<TXT>", "<TEST>", "[TEST", "TEST QUEST", "ZZOLD", "DEPRECATED", "<NYI>", "(123)")


def fetch(cache):
    cache.mkdir(parents=True, exist_ok=True)
    for f in FILES:
        p = cache / f
        if not p.exists():
            p.parent.mkdir(parents=True, exist_ok=True)
            url = f"https://raw.githubusercontent.com/shagu/pfQuest/{PFQUEST_COMMIT}/db/{f}"
            print("downloading", url)
            urllib.request.urlretrieve(url, p)
    return cache


def load(src):
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.execute('pfDB = setmetatable({}, { __index = function(t, k) local v = {}; rawset(t, k, v); return v end })')
    for f in FILES:
        lua.execute((src / f).read_text(encoding="utf-8"))
    return lua


def py(v):
    """Lua table -> dict/list (recursively)."""
    if hasattr(v, "items"):
        d = {k: py(x) for k, x in v.items()}
        if d and all(isinstance(k, int) for k in d) and sorted(d) == list(range(1, len(d) + 1)):
            return [d[i] for i in range(1, len(d) + 1)]
        return d
    return v


def ids(v):
    if v is None:
        return []
    if isinstance(v, dict):
        v = list(v.values())
    return [int(x) for x in v]


def lstr(s):
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ") + '"'


def lnum(n):
    if n is None:
        return "nil"
    n = float(n)
    return str(int(n)) if n == int(n) else f"{n:.1f}"


def ltab(lst):
    return "{" + ",".join(lnum(x) for x in lst) + "}" if lst else "nil"


def place(rec):
    """First spawn of an NPC or object: (areaID, x, y) or None."""
    coords = (rec or {}).get("coords") or {}
    if isinstance(coords, dict):
        coords = [coords[k] for k in sorted(coords)]
    for c in coords:
        c = c if isinstance(c, list) else [c[k] for k in sorted(c)]
        if len(c) >= 3 and c[2]:
            return int(c[2]), float(c[0]), float(c[1])
    return None


def main():
    src = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else fetch(root / "tools" / ".pfquest-cache")
    lua = load(src)
    db = lua.globals().pfDB
    quests, qloc = py(db["quests"]["data"]), py(db["quests"]["enUS"])
    units, uloc = db["units"]["data"], py(db["units"]["enUS"])
    objs, oloc = db["objects"]["data"], py(db["objects"]["enUS"])
    iloc, zloc, ploc = py(db["items"]["enUS"]), py(db["zones"]["enUS"]), py(db["professions"]["enUS"])

    need_npc, need_obj, need_item, zones_used = set(), set(), set(), set()
    rows = []
    for qid in sorted(quests):
        q = quests[qid]
        title = ((qloc.get(qid) or {}).get("T") or "").strip()
        if not title or any(j in title.upper() for j in JUNK):
            continue
        start, end = q.get("start") or {}, q.get("end") or {}
        s_npc, s_obj, s_item = ids(start.get("U")), ids(start.get("O")), ids(start.get("I"))
        e_npc, e_obj = ids(end.get("U")), ids(end.get("O"))
        items = sorted(set(ids((q.get("obj") or {}).get("I"))))
        need_npc.update(s_npc[:1] + e_npc[:1])
        need_obj.update(s_obj[:1] + e_obj[:1])
        need_item.update(s_item[:1] + items)
        rows.append((qid, [lstr(title), lnum(q.get("lvl")), lnum(q.get("min")), ltab(ids(q.get("pre"))),
                           lnum(q.get("race")), lnum(q.get("class")), lnum(q.get("skill")),
                           lnum(s_npc[0] if s_npc else None), lnum(s_obj[0] if s_obj else None),
                           lnum(s_item[0] if s_item else None), lnum(e_npc[0] if e_npc else None),
                           lnum(e_obj[0] if e_obj else None), ltab(items), ltab(ids(q.get("close"))),
                           "1" if q.get("event") else "nil", "1" if not q.get("obj") else "nil"]))

    def places(table, loc, wanted, kind):
        lines = []
        for i in sorted(wanted):
            rec = py(table[i]) if table[i] is not None else None
            name = loc.get(i)
            if not name:
                continue
            p = place(rec)
            fac = (rec or {}).get("fac") if kind == "npc" else None
            if p:
                zones_used.add(p[0])
                lines.append(f"[{i}]={{{lstr(name)},{p[0]},{lnum(p[1])},{lnum(p[2])}{(',' + lstr(fac)) if fac else ''}}}")
            else:
                lines.append(f"[{i}]={{{lstr(name)}}}")
        return lines

    npc_lines = places(units, uloc, need_npc, "npc")
    obj_lines = places(objs, oloc, need_obj, "obj")
    item_lines = [f"[{i}]={lstr(iloc[i])}" for i in sorted(need_item) if iloc.get(i)]
    zone_lines = [f"[{z}]={lstr(zloc[z])}" for z in sorted(zones_used) if zloc.get(z)]
    skills = {}
    for _, r in rows:
        if r[6] != "nil" and ploc.get(int(r[6])):
            skills[int(r[6])] = ploc[int(r[6])]
    skill_lines = [f"[{k}]={lstr(v)}" for k, v in sorted(skills.items())]

    body = [
        "--[[",
        "  Waymark towards Forever: quest data for Quest chains. MADE BY tools/build_questdata.py, do not edit.",
        "",
        f"  Built from pfQuest (https://github.com/shagu/pfQuest), commit {PFQUEST_COMMIT[:10]},",
        "  Copyright (c) 2017-2021 Eric Mauser (Shagu), MIT licence: see LICENSE-QuestData.txt.",
        "  pfQuest's Vanilla data comes from the VMaNGOS project's world database.",
        "  This is World of Warcraft Classic (1.12) data. World of Warcraft: Forever changes some",
        "  quests; what the game itself says always wins over this file.",
        "",
        "  q[id] = { title, level, minLevel, preQuests (any one of), raceMask, classMask, skillID,",
        "            startNPC, startObject, startItem, endNPC, endObject, itemsNeeded, exclusiveWith, holiday,",
        "            talkOnly (no objectives: a letter or 'report to' quest) }",
        "  npc[id] / obj[id] = { name, areaID, x, y, faction }",
        "]]",
        "local _, ns = ...",
        f'ns.QD = {{ source = "pfQuest {PFQUEST_COMMIT[:10]}", count = {len(rows)} }}',
        "local QD = ns.QD",
        "QD.zones = {" + ",".join(zone_lines) + "}",
        "QD.skills = {" + ",".join(skill_lines) + "}",
        "QD.items = {\n" + ",\n".join(item_lines) + "\n}",
        "QD.npc = {\n" + ",\n".join(npc_lines) + "\n}",
        "QD.obj = {\n" + ",\n".join(obj_lines) + "\n}",
        "QD.q = {\n" + ",\n".join(f"[{qid}]={{{','.join(r)}}}" for qid, r in rows) + "\n}",
        "",
    ]
    out.write_text("\n".join(body), encoding="utf-8", newline="\n")
    print(f"wrote {out} ({out.stat().st_size // 1024} KB): {len(rows)} quests, {len(npc_lines)} NPCs, "
          f"{len(obj_lines)} objects, {len(item_lines)} items, {len(zone_lines)} zones")


if __name__ == "__main__":
    main()
