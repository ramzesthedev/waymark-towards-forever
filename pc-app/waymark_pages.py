"""
Waymark towards Forever 0.7: the pages for People Book, Chronicle, Crowd map, Market,
Leveling with friends (crew) and Ranked duels. Same look as the rest of the PC app;
they open on the phone too (phone mode / Waymark app for Android).

waymark_local calls setup(module) once so these pages can use its page(), esc(),
note_card() and in_game_line() helpers without importing it in a circle.
"""
import datetime
import os
import time
import urllib.parse

import waymark_social as wsoc

page = esc = note_card = in_game_line = None


def setup(ui):
    global page, esc, note_card, in_game_line
    page, esc, note_card, in_game_line = ui.page, ui.esc, ui.note_card, ui.in_game_line


CLASS_COLOR = {"WARRIOR": "#C69B6D", "PALADIN": "#F48CBA", "HUNTER": "#AAD372", "ROGUE": "#FFF468", "PRIEST": "#FFFFFF",
               "SHAMAN": "#0070DD", "MAGE": "#3FC7EB", "WARLOCK": "#8788EE", "DRUID": "#FF7C0A"}
TEXTAREA = "width:100%;min-height:150px;border-radius:12px;border:1px solid #33406A;background:#0E1528;color:#E9EDF7;padding:10px 12px;font:14px/1.5 inherit;margin:4px 0 12px"


def _online_tag(text="needs Waymark online"):
    return f'<span class="chip off">{esc(text)}</span>'


def _when(t, fmt="%a %d %b, %H:%M"):
    return time.strftime(fmt, time.localtime(t or 0))


def _cls(c):
    c = (c or "").upper()
    return f'<span style="color:{CLASS_COLOR.get(c, "#A3AECB")}">{esc(c.title() or "?")}</span>'


def _empty(text):
    return f'<p class="small muted" style="margin:0">{esc(text)}</p>'


def _btn_form(action, fields, label, cls="chip", style="border:0;cursor:pointer;padding:6px 10px"):
    hidden = "".join(f'<input type="hidden" name="{esc(k)}" value="{esc(v)}">' for k, v in fields.items())
    return (f'<form method="post" action="{esc(action)}" style="margin:0;display:inline">{hidden}'
            f'<button class="{cls}" type="submit" style="{style}">{esc(label)}</button></form>')


def _my_names(social):
    return sorted({c.get("name") for c in (social.get("characters") or {}).values() if c.get("name")})


# --------------------------------------------------------------------------
# People Book
# --------------------------------------------------------------------------
EXAMPLES = ["the priest from Deadmines last Tuesday", "healer yesterday", "warrior in Wailing Caverns",
            "endorsed leader", "mage last week"]


def render_people(app, q="", note=None):
    social = app.social()
    players = social.get("players") or {}
    runs = social.get("runs") or []
    parts = ['<h1>People Book</h1><p class="muted" style="margin-top:0">Everyone you grouped with, the runs you shared and your '
             'notes. Ask in your own words: who, where and when.</p>', note_card(note)]
    examples = " · ".join(f'<a style="color:#F2A93B" href="/people?q={urllib.parse.quote(e)}">{esc(e)}</a>' for e in EXAMPLES)
    parts.append(f'''<div class="card"><form method="get" action="/people"><label>Find someone</label>
<input name="q" value="{esc(q)}" placeholder="e.g. the priest from Deadmines last Tuesday" autofocus>
<button class="btn" type="submit">Search</button></form><p class="small muted" style="margin-bottom:0">Try: {examples}</p></div>''')
    if q.strip():
        results, f = wsoc.search_people(social, q)
        got = ", ".join(f["understood"]) or "names, guilds and your notes"
        rows = []
        for r in results[:25]:
            lines = "".join(f'<br><span class="muted">{esc(w)}</span>' for w in r["why"][:3])
            lvl = f' {esc(r["level"])}' if r.get("level") else ""
            guild = f' &lt;{esc(r["guild"])}&gt;' if r.get("guild") else ""
            rows.append(f'<div class="row small"><span><b>{esc(r["name"])}</b>{guild} · {_cls(r["class"])}{lvl}{lines}</span>'
                        f'<span class="muted" style="white-space:nowrap;text-align:right">{r["count"]} run{"s" if r["count"] != 1 else ""}'
                        f'<br>{esc(_when(r["last"], "%d %b") if r.get("last") else "")}</span></div>')
        parts.append(f'<div class="card"><h2>Found <small>{len(results)} · I read: {esc(got)}</small></h2>'
                     f'{"".join(rows) or _empty("Nobody matches. Try fewer words, or a class, a dungeon or a day.")}</div>')
    # endorsements you got
    summ = wsoc.endorsement_summary(social, app.checked_endorsements())
    online = app.online.linked()
    if summ:
        chips = " ".join(f'<span class="chip">{esc(e["label"])} ×{e["n"]}</span>' for e in summ)
        checked = sum(e["checked"] for e in summ)
        state = (f'<span class="tip">{checked} checked by Waymark online</span>' if online
                 else _online_tag("checking needs Waymark online"))
        parts.append(f'<div class="card"><h2>Endorsements you got <small>{state}</small></h2><p style="margin:0">{chips}</p>'
                     '<p class="small muted" style="margin-bottom:0">Only good words: Waymark has no way to rate anyone down. '
                     'Waymark online counts an endorsement only when both of you recorded the same run.</p></div>')
    # recent runs
    rows = []
    for r in sorted(runs, key=lambda r: -(r.get("t") or 0))[:12]:
        names = ", ".join(m.get("name") for m in r.get("roster") or [])
        rows.append(f'<div class="row small"><span><b>{esc(r.get("instance"))}</b> · {esc(r.get("char"))}<br>'
                    f'<span class="muted">with {esc(names)}</span></span><span class="muted" style="white-space:nowrap;text-align:right">'
                    f'{esc(_when(r.get("t"), "%a %d %b"))}<br>{int(r.get("bosses") or 0)} boss{"es" if (r.get("bosses") or 0) != 1 else ""}</span></div>')
    parts.append(f'<div class="card"><h2>Latest runs <small>{len(runs)}</small></h2>'
                 f'{"".join(rows) or _empty("No dungeon runs yet. Group up in a dungeon with the add-on on; the run is saved when you leave.")}</div>')
    parts.append(f'''<div class="card small"><h2>Private by design</h2><p style="margin:0">Your notes stay on this PC (and your phone).
Waymark online gets only the runs and endorsements it needs to check, never your notes. {len(players)} people in your book.
In game: <code>/waymark people priest</code>, <code>/waymark note Name text</code>.</p></div>''')
    return page("People Book", "".join(parts), back="/")


# --------------------------------------------------------------------------
# Chronicle
# --------------------------------------------------------------------------
KIND_ICON = {"level": "⬆", "zone": "🗺", "boss": "⚔", "run": "🛡", "profession": "⚒", "gold": "💰", "quests": "📜",
             "death": "✝", "verse": "✒", "duel": "🤺"}


def _month_arg(m):
    try:
        y, mo = (int(x) for x in (m or "").split("-"))
        datetime.date(y, mo, 1)
        return y, mo
    except (ValueError, TypeError):
        lt = time.localtime()
        return lt.tm_year, lt.tm_mon


def chronicle_data(app, year, month):
    social = app.social()
    entries = social.get("chronicle") or []
    start, end = wsoc.month_bounds(year, month)
    idx = [i for i, e in enumerate(entries) if start <= (e.get("t") or 0) < end]
    folder = wsoc.screenshots_dir(app.wow_path)
    shots = wsoc.match_screenshots(entries, wsoc.list_screenshots(folder))
    return social, entries, idx, shots, folder


def render_chronicle(app, month=None, note=None, error=None, local=True):
    y, m = _month_arg(month)
    social, entries, idx, shots, folder = chronicle_data(app, y, m)
    prev = f"{y - (m == 1)}-{(m - 2) % 12 + 1:02d}"
    nxt = f"{y + (m == 12)}-{m % 12 + 1:02d}"
    title = time.strftime("%B %Y", time.localtime(wsoc.month_bounds(y, m)[0] + 86400))
    store = app.social_store.load()
    hook = store["discord"].get("webhook")
    parts = ['<h1>Chronicle</h1><p class="muted" style="margin-top:0">Your journey as a photo book: Waymark takes a screenshot at '
             'the big moments (every few levels, first boss kills, high professions) and keeps the story of every day.</p>',
             note_card(note), note_card(error, False),
             f'<div class="card" style="display:flex;justify-content:space-between;align-items:center;padding:10px 16px">'
             f'<a style="color:#F2A93B;text-decoration:none" href="/chronicle?m={prev}">&#8249; Earlier</a><b>{esc(title)}</b>'
             f'<a style="color:#F2A93B;text-decoration:none" href="/chronicle?m={nxt}">Later &#8250;</a></div>']
    pages = []
    for i in reversed(idx):
        e = entries[i]
        img = ""
        if i in shots:
            img = (f'<a href="/chronicle/shot/{urllib.parse.quote(shots[i])}"><img loading="lazy" alt="" src="/chronicle/shot/{urllib.parse.quote(shots[i])}" '
                   'style="width:100%;border-radius:12px;display:block;margin-bottom:8px"></a>')
        share = (f'<a class="chip" style="text-decoration:none" href="/chronicle/card/{i}.png">Share card</a> '
                 + (_btn_form("/chronicle/discord", {"i": i, "m": f"{y}-{m:02d}"}, "Post to Discord") if hook else ""))
        pages.append(f'<div class="card" style="padding:12px">{img}<div class="small muted">{esc(_when(e.get("t")))} · {esc(e.get("char"))}'
                     f'{(" · " + esc(e.get("zone"))) if e.get("zone") else ""}</div>'
                     f'<div><b>{KIND_ICON.get(e.get("kind"), "•")} {esc(e.get("title"))}</b></div>'
                     f'{("<div class=small>" + esc(e.get("text")) + "</div>") if e.get("text") else ""}'
                     f'<div style="margin-top:8px">{share}</div></div>')
    parts.append("".join(pages) or f'<div class="card">{_empty("No pages this month yet. Play with the add-on on: levels, first visits, bosses and runs are written here.")}</div>')
    # saga
    guilds = sorted({c.get("guild") for c in (social.get("characters") or {}).values() if c.get("guild")})
    saga = wsoc.month_saga(social, y, m, guild=guilds[0] if guilds else None)
    post = (f'<form method="post" action="/chronicle/saga"><input type="hidden" name="m" value="{y}-{m:02d}">'
            '<button class="btn" type="submit">Post the saga to Discord</button></form>' if hook else "")
    parts.append(f'''<div class="card"><h2>Monthly saga <small>{saga["stats"]["pages"]} pages · {saga["stats"]["runs"]} runs</small></h2>
<p class="small muted" style="margin-top:0">The month in a few lines for your guild. Copy it, or post it to your guild's Discord.</p>
<textarea readonly style="{TEXTAREA}" onclick="this.select()">{esc(saga["text"])}</textarea>{post}</div>''')
    # settings
    shot_line = (f'Screenshots from <code>{esc(folder)}</code>.' if folder else
                 'Waymark looks for screenshots in the game\'s <code>_forever_\\Screenshots</code> folder once the game folder is chosen.')
    if local:
        parts.append(f'''<div class="card small"><h2>Discord</h2>
<p style="margin-top:0">Paste a webhook of your guild's Discord channel (Server settings › Integrations › Webhooks › New › Copy URL).
Waymark posts only when you press a button, and only there.</p>
<form method="post" action="/chronicle/webhook"><input name="url" value="{esc(hook or "")}" placeholder="https://discord.com/api/webhooks/…">
<button class="ghost" type="submit" style="margin-top:0">{"Save" if not hook else "Change or clear"}</button></form>
<p class="muted" style="margin-bottom:0">{shot_line} In game: <code>/waymark chronicle</code>.</p></div>''')
    return page("Chronicle", "".join(parts), back="/")


# --------------------------------------------------------------------------
# Crowd map
# --------------------------------------------------------------------------
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
WORD_COLOR = {"quiet": "#5CC8B8", "lively": "#8FB8F0", "busy": "#FFC56B", "packed": "#F08C72", "no data": "#33406A"}


def render_crowd(app, zone=None):
    social = app.social()
    samples = social.get("crowd") or []
    zones = wsoc.crowd_zones(samples)
    everyone, err = (None, None)
    online = app.online.linked()
    if online:
        ans, err = app.online.social()
        zones = list(dict.fromkeys(zones + list(((ans or {}).get("crowd") or {}).get("zones") or [])))
    zone = zone if zone in zones else (zones[0] if zones else None)
    if online and zone:
        ans, err = app.online.social(params={"crowdZone": zone})
        crowd = (ans or {}).get("crowd") or {}
        everyone = wsoc.utc_grid_to_local(crowd.get("grid")) if crowd.get("zone") == zone else None
    parts = ['<h1>Crowd map</h1><p class="muted" style="margin-top:0">How busy a zone is hour by hour, so you can pick a quiet '
             'time before you log in. Counted from players your add-on saw nearby (anonymous: only numbers are kept).</p>']
    if not zone:
        parts.append(f'<div class="card">{_empty("No counts yet. Play a while outside dungeons with Crowd map on; Waymark counts every 10 minutes.")}</div>')
        return page("Crowd map", "".join(parts), back="/")
    chips = " ".join(f'<a class="chip{"" if z == zone else " off"}" style="text-decoration:none;margin:2px 0" href="/crowd?zone={urllib.parse.quote(z)}">{esc(z)}</a>'
                     for z in zones[:16])
    grid = wsoc.merge_grids(wsoc.crowd_grid(samples, zone), everyone)
    fc = wsoc.crowd_forecast(grid)
    bars = []
    known = [h["n"] for h in fc["hours"] if h["n"] is not None] or [1]
    top = max(max(known), 1)
    for h in fc["hours"]:
        hgt = 6 if h["n"] is None else max(6, int(70 * h["n"] / top))
        bars.append(f'<div title="{esc(_when(h["at"], "%a %H:00"))}: {esc(h["word"])}" style="flex:1;display:flex;flex-direction:column;justify-content:flex-end;align-items:center">'
                    f'<i style="display:block;width:100%;height:{hgt}px;border-radius:3px;background:{WORD_COLOR[h["word"]]}"></i>'
                    f'<span style="font-size:9px;color:#6E7998">{esc(_when(h["at"], "%H")) if i_even(h["at"]) else ""}</span></div>')
    advice = []
    if fc["quiet"]:
        advice.append(f'Quietest: <b>{esc(_when(fc["quiet"]["at"], "%a %H:00"))}</b> ({esc(fc["quiet"]["word"])})')
    if fc["busy"]:
        advice.append(f'busiest: <b>{esc(_when(fc["busy"]["at"], "%a %H:00"))}</b> ({esc(fc["busy"]["word"])})')
    parts.append(f'<div class="card small"><p style="margin-top:0">{chips}</p></div>')
    parts.append(f'''<div class="card"><h2>Next 24 hours in {esc(zone)}</h2>
<div style="display:flex;gap:2px;height:90px;align-items:flex-end">{"".join(bars)}</div>
<p class="small" style="margin-bottom:0">{"; ".join(advice) or "Not enough counts for this zone yet."}</p>
<p class="small muted" style="margin-bottom:0"><span class="dot" style="background:#5CC8B8"></span>quiet <span class="dot" style="background:#8FB8F0"></span>lively
<span class="dot" style="background:#FFC56B"></span>busy <span class="dot" style="background:#F08C72"></span>packed <span class="dot" style="background:#33406A"></span>no data</p></div>''')
    # week grid
    head = "".join(f'<th style="font-weight:400;color:#6E7998;font-size:9px">{h if h % 3 == 0 else ""}</th>' for h in range(24))
    rows = []
    for d in range(7):
        cells = "".join(f'<td title="{DAYS[d]} {h:02d}:00 {esc(wsoc.crowd_word(grid[d][h]))}" style="height:14px;background:{WORD_COLOR[wsoc.crowd_word(grid[d][h])]};border-radius:2px"></td>'
                        for h in range(24))
        rows.append(f'<tr><th style="font-weight:400;color:#A3AECB;font-size:11px;text-align:left;padding-right:4px">{DAYS[d]}</th>{cells}</tr>')
    parts.append(f'<div class="card"><h2>Your week</h2><table style="width:100%;border-spacing:1px;table-layout:fixed">'
                 f'<tr><th style="width:30px"></th>{head}</tr>{"".join(rows)}</table></div>')
    src = ("Includes everyone's counts from Waymark online." if everyone else
           f"From your own counts only. Everyone's counts make it sharper {_online_tag()}" + (f' <span class="bad">{esc(err)}</span>' if err and online else ""))
    parts.append(f'<div class="card small"><p style="margin:0">{src} The layer you are on shows in game with <code>/waymark crowd</code>.</p></div>')
    return page("Crowd map", "".join(parts), back="/")


def i_even(t):
    return time.localtime(t).tm_hour % 3 == 0


# --------------------------------------------------------------------------
# Market
# --------------------------------------------------------------------------
def render_market(app, note=None, error=None, local=True):
    social = app.social()
    store = app.social_store.load()
    prices = app.prices.load()
    sell = wsoc.sell_list(social, prices, store)
    hits = wsoc.check_watches(store, prices, social)
    parts = ['<h1>Market</h1><p class="muted" style="margin-top:0">What your bags and bank are worth at the auction house, a sell '
             'list ready when you log in, and alerts on your phone when a price crosses your line.</p>',
             note_card(note), note_card(error, False)]
    if hits:
        parts.append('<div class="card" style="border-color:#2C5A55;background:#10201F"><h2>Price alerts now</h2>' +
                     "".join(f'<div class="row small"><span class="tip">{esc(h["text"])}</span></div>' for h in hits) + "</div>")
    rows, total = [], 0
    for s in sell[:30]:
        total += s["total"]
        rows.append(f'<div class="row small"><span><b>{esc(s["name"])}</b> ×{s["count"]}<br><span class="muted">{esc(s["char"])} · {esc(s["where"])} · '
                    f'{esc(wsoc.money_text(s["each"]))} each after the cut</span></span><span style="white-space:nowrap">{esc(wsoc.money_text(s["total"]))}</span></div>')
    parts.append(f'<div class="card"><h2>Sell list <small>{esc(wsoc.money_text(total)) if total else ""}</small></h2>'
                 f'{"".join(rows) or _empty("Nothing worth listing yet, or no prices. Open the auction house and search, or let Waymark fetch Blizzard prices below.")}'
                 '<p class="small muted" style="margin-bottom:0">Items worth at least 30% more at the auction house than at a vendor, after the 5% cut. '
                 'In game: <code>/waymark sell</code>; <code>/waymark keep item</code> takes one off the list.</p></div>')
    # watches
    wrows = "".join(f'<div class="row small"><span>{esc(w["name"])} {"≥" if w["op"] == ">=" else "≤"} {esc(wsoc.money_text(w["price"]))}</span>'
                    f'{_btn_form("/market/unwatch", {"id": w["id"]}, "Remove")}</div>' for w in store["market"]["watches"])
    names = sorted(set((social.get("market") or {}).get("names", {}).values()))[:300]
    dl = "".join(f'<option value="{esc(n)}">' for n in names)
    parts.append(f'''<div class="card"><h2>Price alerts <small>{len(store["market"]["watches"])}</small></h2>{wrows or _empty("No alerts yet.")}
<form method="post" action="/market/watch"><label>Item</label><input name="name" list="wmItems" placeholder="e.g. Copper Bar" maxlength="60" required>
<datalist id="wmItems">{dl}</datalist><label>Tell me when it</label><select name="op"><option value=">=">sells for at least</option><option value="<=">drops to</option></select>
<label>Price</label><input name="price" placeholder="e.g. 1g 50s" required><button class="ghost" type="submit" style="margin-top:0">Add alert</button></form></div>''')
    # data source
    when = prices.get("fetchedAt")
    status = (f'Blizzard auction data from {esc(_when(when))} ({prices.get("listed", 0)} items listed, {len(prices.get("prices") or {})} of yours priced).'
              if when else "Not fetched yet.")
    err = f'<p class="bad small">{esc(app.prices.error)}</p>' if app.prices.error else ""
    custom = ""
    if local:
        custom = (f'<form method="post" action="/market/path"><label>Auction data path (only if Blizzard documents another one for Forever)</label>'
                  f'<input name="path" value="{esc(app.store.get("auction_path") or "")}" placeholder="/data/wow/connected-realm/…/auctions?namespace=dynamic-forever-eu">'
                  '<button class="ghost" type="submit" style="margin-top:0">Save path</button></form>')
    parts.append(f'''<div class="card small"><h2>Where prices come from</h2><p style="margin-top:0">{status} Fetched once an hour from Blizzard's
official Game Data API with your own Battle.net keys, plus every auction house search you do in game. Waymark never copies other add-ons' or sites' data.</p>{err}
<form method="post" action="/market/refresh"><button class="ghost" type="submit" style="margin-top:0">Fetch prices now</button></form>{custom}</div>''')
    return page("Market", "".join(parts), back="/")


# --------------------------------------------------------------------------
# Leveling with friends (crew)
# --------------------------------------------------------------------------
def render_crew(app, me=None, note=None, error=None):
    social = app.social()
    store = app.social_store.load()
    mine = _my_names(social)
    me = me if me in mine else (app.store.get("crew_me") if app.store.get("crew_me") in mine else (mine[0] if mine else None))
    view = wsoc.crew_view(social, store, me)
    limit = int((social.get("settings") or {}).get("crewLimit") or 12)
    gap, top, low = wsoc.gap_warning(view["levels"], limit)
    parts = ['<h1>Leveling with friends</h1><p class="muted" style="margin-top:0">Your crew levels together: vote on when to '
             'play, see who is ahead, and get warned before anyone goes past the 12-level limit (in a dungeon, a kill gives no XP '
             'to anyone when the top member is 13 or more levels above the enemy).</p>', note_card(note), note_card(error, False)]
    if mine and len(mine) > 1:
        parts.append('<div class="card small">You are: ' + " ".join(
            f'<a class="chip{"" if n == me else " off"}" style="text-decoration:none" href="/crew?me={urllib.parse.quote(n)}">{esc(n)}</a>' for n in mine) + "</div>")
    # levels
    rows = []
    for lv in sorted(view["levels"], key=lambda l: -(l.get("level") or 0)):
        tag = ' <span class="chip">you</span>' if lv.get("me") else ""
        seen = f'<br><span class="muted">seen {esc(_when(lv["t"], "%a %H:%M"))}</span>' if lv.get("t") else ""
        pct = lv.get("pct")
        bar = f'<div class="bar" style="width:90px"><i style="width:{int(pct or 0)}%"></i></div>' if pct is not None else ""
        rows.append(f'<div class="row small"><span><b>{esc(lv["name"])}</b>{tag}{seen}</span><span style="text-align:right">'
                    f'level {esc(lv.get("level") or "?")}{bar}</span></div>')
    warn = ""
    if top and gap > limit:
        warn = f'<p class="bad small">{esc(top["name"])} is {gap} levels above {esc(low["name"])}: past the limit. Dungeon kills give {esc(low["name"])} no XP while you group.</p>'
    elif top and gap >= limit - 2:
        warn = f'<p class="warn small">{esc(top["name"])} is {gap} levels above {esc(low["name"])}. {limit - gap + 1} more and dungeon kills stop giving XP.</p>'
    elif top and gap >= 3:
        warn = f'<p class="small">{esc(top["name"])} is {gap} levels ahead. Tasks for whoever is ahead are in game with <code>/waymark crew tasks</code>.</p>'
    parts.append(f'<div class="card"><h2>The crew <small>gap {gap} of {limit}</small></h2>{"".join(rows) or _empty("Add your friends below.")}{warn}</div>')
    # sessions
    srows = []
    for s in view["sessions"]:
        if (s.get("at") or 0) < time.time() - 3 * 3600:
            continue
        votes = s.get("votes") or {}
        tally = {a: [k for k, v in votes.items() if v == a] for a in ("yes", "maybe", "no")}
        vt = " · ".join(f'{a} {len(v)}' + (f' ({esc(", ".join(v))})' if v else "") for a, v in tally.items())
        btns = "".join(_btn_form("/crew/vote", {"id": s["id"], "who": me or "", "a": a}, a.title(),
                                 "chip" if votes.get(me) == a else "chip off") + " " for a in ("yes", "maybe", "no")) if me else ""
        rm = _btn_form("/crew/unpropose", {"id": s["id"]}, "Remove", "chip off") if s.get("id", "").startswith("p") else ""
        srows.append(f'<div class="row small"><span><b>{esc(s.get("title"))}</b> · {esc(_when(s.get("at")))}<br>'
                     f'<span class="muted">{vt}</span><br>{btns}</span><span>{rm}</span></div>')
    parts.append(f'''<div class="card"><h2>When do we play?</h2>{"".join(srows) or _empty("No session proposed yet.")}
<form method="post" action="/crew/propose"><input type="hidden" name="who" value="{esc(me or "")}"><label>Propose a time</label>
<div style="display:flex;gap:8px"><input name="date" type="date" style="flex:1" required><input name="time" type="time" style="flex:1" required></div>
<input name="title" placeholder="e.g. Deadmines night" maxlength="60"><button class="ghost" type="submit" style="margin-top:0">Propose</button></form>
<p class="small muted" style="margin-bottom:0">Friends in the game see it in their Login Brief and vote with <code>/waymark crew vote</code>;
their votes reach you when you play together. Votes from friends' phones need Waymark online {_online_tag()}.
Everyone gets a reminder 15 minutes before.</p></div>''')
    # members
    mrows = "".join(f'<div class="row small"><span>{esc(n)}</span>' +
                    (_btn_form("/crew/remove", {"name": n}, "Remove", "chip off") if n in store["crew"]["members"] else '<span class="muted">added in game</span>') +
                    "</div>" for n in view["members"])
    parts.append(f'''<div class="card"><h2>Friends <small>{len(view["members"])}</small></h2>{mrows or _empty("Nobody yet.")}
<form method="post" action="/crew/add"><input name="name" placeholder="Character name, e.g. Ana" maxlength="24" required>
<button class="ghost" type="submit" style="margin-top:0">Add to the crew</button></form></div>''')
    return page("Leveling with friends", "".join(parts), back="/")


# --------------------------------------------------------------------------
# Ranked duels
# --------------------------------------------------------------------------
RULES = {"open": "Open (any level)", "level": "Same level (±2)", "bracket": "Brackets (10-19, 20-29 …)"}


def render_duels(app, note=None, error=None):
    social = app.social()
    store = app.social_store.load()
    duels = (social.get("duels") or {}).get("list") or []
    rating, rec = wsoc.ratings(duels)
    season = wsoc.current_season()
    parts = ['<h1>Ranked duels</h1><p class="muted" style="margin-top:0">Duels count when both players have Waymark and agree on the '
             'same duel rules. Ladders are kept for each game ruleset, with seasons and guild tournament nights.</p>',
             note_card(note), note_card(error, False)]
    rows = []
    for rs, r in rec.items():
        rt = f'<b class="gold" style="font-size:18px">{rating[rs]}</b>' if rs in rating else '<span class="muted">not rated</span>'
        rows.append(f'<div class="row small"><span>{esc(RULES.get(rs, rs.title()))}<br><span class="muted">{r["w"]} won · {r["l"]} lost</span></span>{rt}</div>')
    parts.append(f'<div class="card"><h2>Your ratings <small>{esc(season["name"])}, ends {esc(_when(season["to"], "%d %b"))}</small></h2>'
                 f'{"".join(rows) or _empty("No duels yet. Challenge someone with Waymark; your duel rules are in /waymark options.")}'
                 '<p class="small muted" style="margin-bottom:0">Ratings start at 1500. On this PC they are counted from your own duels; '
                 'the checked ladder (both players reported the same result) needs Waymark online.</p></div>')
    # online ladder
    if app.online.linked():
        ans, err = app.online.social()
        lad = (ans or {}).get("ladders") or []
        lrows = []
        for l in lad[:6]:
            top = "".join(f'<div class="row small"><span>{i + 1}. {esc(p.get("name"))}</span><span>{esc(p.get("rating"))}</span></div>'
                          for i, p in enumerate((l.get("top") or [])[:10]))
            lrows.append(f'<h2 style="margin-top:12px">{esc(l.get("realm"))} · {esc(RULES.get(l.get("rules"), l.get("rules")))}</h2>{top}')
        parts.append(f'<div class="card"><h2>Ladders</h2>{"".join(lrows) or _empty(err or "No checked duels yet this season.")}</div>')
    else:
        parts.append(f'<div class="card small"><h2>Ladders {_online_tag()}</h2><p style="margin:0">The ladder for each game ruleset '
                     '(Normal, Hardcore …) is checked by Waymark online: a duel counts only when both players reported the same winner, '
                     'and the same pair can only move ratings a few times a day.</p></div>')
    # tournaments
    hdr = (social.get("duels") or {}).get("heard") or []
    trows = []
    for t in sorted(store["tournaments"], key=lambda t: -(t.get("at") or 0))[:5]:
        matches, standings = wsoc.tournament_progress(t, duels, hdr)
        done = sum(1 for x in matches if x.get("winner"))
        ms = "".join(f'<div class="row small"><span>{esc(x["a"])} vs {esc(x["b"])}</span><span class="{"tip" if x.get("winner") else "muted"}">'
                     f'{esc(x.get("winner") + " won") if x.get("winner") else "to play"}</span></div>' for x in matches[:28])
        st = " · ".join(f'{esc(n)} {p}' for n, p in standings[:8])
        trows.append(f'<div class="card"><h2>{esc(t["name"])} <small>{esc(_when(t["at"]))} · {esc(t["ruleset"])} · {done}/{len(matches)}</small></h2>'
                     f'<p class="small" style="margin-top:0"><b>Standings:</b> {st}</p>{ms}</div>')
    parts.append("".join(trows))
    opts = "".join(f'<option value="{k}"{" selected" if k == "level" else ""}>{esc(v)}</option>' for k, v in RULES.items())
    parts.append(f'''<div class="card"><h2>Plan a guild duel night</h2>
<form method="post" action="/duels/tournament"><label>Name</label><input name="name" placeholder="e.g. Friday duel night" maxlength="60">
<label>When</label><div style="display:flex;gap:8px"><input name="date" type="date" style="flex:1" required><input name="time" type="time" style="flex:1" required></div>
<label>Duel rules</label><select name="ruleset">{opts}</select>
<label>Players (one per line or comma separated)</label><textarea name="players" style="{TEXTAREA};min-height:90px" required></textarea>
<button class="ghost" type="submit" style="margin-top:0">Create the night</button></form>
<p class="small muted" style="margin-bottom:0">Everyone meets everyone once. Results fill in by themselves from your duels and from
guild members with Waymark during the night; follow it here on the phone. Players see their next match in the Login Brief.</p></div>''')
    recent = "".join(f'<div class="row small"><span>{"Won vs" if d.get("won") else "Lost to"} {esc(d.get("opp"))}<br>'
                     f'<span class="muted">{esc(d.get("char"))} · {esc(d.get("ruleset"))}{"" if d.get("ranked") else ", unranked"}</span></span>'
                     f'<span class="muted">{esc(_when(d.get("t"), "%d %b %H:%M"))}</span></div>' for d in list(reversed(duels))[:10])
    if recent:
        parts.append(f'<div class="card"><h2>Latest duels</h2>{recent}</div>')
    return page("Ranked duels", "".join(parts), back="/")


def parse_local_datetime(d, t):
    """'2026-12-11', '21:00' -> epoch (local time)"""
    try:
        y, mo, da = (int(x) for x in (d or "").split("-"))
        hh, mm = (int(x) for x in (t or "").split(":")[:2])
        return int(time.mktime((y, mo, da, hh, mm, 0, 0, 0, -1)))
    except (ValueError, TypeError, OverflowError):
        raise wsoc.SocialError("Pick a day and a time.")


def tools_links():
    return [("/people", "People Book", "Find anyone you played with: \"the priest from Deadmines last Tuesday\"."),
            ("/chronicle", "Chronicle", "Your journey as a photo book, share cards and a monthly saga."),
            ("/crew", "Leveling with friends", "Vote on play times, watch the 12-level gap."),
            ("/crowd", "Crowd map", "Quiet and busy hours for each zone."),
            ("/market", "Market", "Sell list and price alerts for your bags and bank."),
            ("/duels", "Ranked duels", "Ratings, ladders, seasons and guild duel nights.")]


def safe_shot_path(app, name):
    """The screenshot file, only if it's a game screenshot in the game's Screenshots folder."""
    folder = wsoc.screenshots_dir(app.wow_path)
    if not folder or not wsoc.SHOT_RE.match(name or "") or os.path.basename(name) != name:
        return None
    p = os.path.join(folder, name)
    return p if os.path.isfile(p) else None
