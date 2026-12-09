"""Waymark online, 0.3: the parts that need everyone's data.

  - Checked endorsements: an endorsement counts only when BOTH players' add-ons
    recorded the same run (same dungeon, overlapping time, each in the other's group).
    Positive kinds only; nothing to rate anyone down.
  - Ranked duels: a duel counts only when both players reported the same duel
    (same nonce) with opposite results. Ladders per game ruleset (realm name such as
    Normal or Hardcore) x duel rules (open, level, bracket), per season (calendar
    quarter). The same pair moves ratings at most 3 times a day.
  - Crowd forecast: anonymous player counts per zone, weekday and hour (UTC).

The PC sends this with /v1/sync (key "social", see waymark_uploader.online_social);
notes from the People Book and bag contents are never sent.
"""
import json
import time

KINDS = {"kind", "skilled", "teacher", "leader", "fair", "lifesaver"}
RULES = {"open", "level", "bracket"}
START, K = 1500, 24
PAIR_PER_DAY = 3
RUN_SLACK = 1800          # runs of the two players may start up to 30 minutes apart
MAX_ITEMS = 500

SCHEMA = """
CREATE TABLE IF NOT EXISTS social_runs (
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    run_id TEXT NOT NULL,
    char TEXT NOT NULL,
    instance TEXT,
    t INTEGER NOT NULL,
    ended INTEGER,
    roster TEXT NOT NULL,
    PRIMARY KEY (user_id, run_id)
);
CREATE INDEX IF NOT EXISTS social_runs_find ON social_runs(instance, char, t);
CREATE TABLE IF NOT EXISTS social_endorsements (
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    run_id TEXT NOT NULL,
    from_char TEXT NOT NULL,
    to_name TEXT NOT NULL,
    kind TEXT NOT NULL,
    instance TEXT,
    t INTEGER NOT NULL,
    to_user TEXT,
    checked_at INTEGER,
    PRIMARY KEY (user_id, run_id, to_name)
);
CREATE INDEX IF NOT EXISTS social_endorsements_to ON social_endorsements(to_user);
CREATE TABLE IF NOT EXISTS social_duels (
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    nonce TEXT NOT NULL,
    char TEXT NOT NULL,
    opp TEXT NOT NULL,
    won INTEGER NOT NULL,
    rules TEXT NOT NULL,
    realm TEXT NOT NULL,
    t INTEGER NOT NULL,
    PRIMARY KEY (user_id, nonce)
);
CREATE TABLE IF NOT EXISTS duel_results (
    nonce TEXT PRIMARY KEY,
    season TEXT NOT NULL,
    realm TEXT NOT NULL,
    rules TEXT NOT NULL,
    winner TEXT NOT NULL,
    loser TEXT NOT NULL,
    t INTEGER NOT NULL,
    rated INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS duel_ratings (
    season TEXT NOT NULL,
    realm TEXT NOT NULL,
    rules TEXT NOT NULL,
    name TEXT NOT NULL,
    rating REAL NOT NULL,
    w INTEGER NOT NULL DEFAULT 0,
    l INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (season, realm, rules, name)
);
CREATE TABLE IF NOT EXISTS crowd_hours (
    zone TEXT NOT NULL,
    wday INTEGER NOT NULL,
    hour INTEGER NOT NULL,
    total REAL NOT NULL,
    samples INTEGER NOT NULL,
    PRIMARY KEY (zone, wday, hour)
);
CREATE TABLE IF NOT EXISTS crowd_seen (
    user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    last_t INTEGER NOT NULL
);
"""


def season_of(t):
    lt = time.gmtime(t)
    q = (lt.tm_mon - 1) // 3
    names = ["Frost", "Bloom", "Sun", "Harvest"]
    return f"{lt.tm_year}-q{q + 1}", f"Season of {names[q]} {lt.tm_year}"


def _s(v, n=60):
    return str(v)[:n] if v is not None else None


def _i(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _list(v):
    return v[-MAX_ITEMS:] if isinstance(v, list) else []


# --------------------------------------------------------------------------
def ingest(db, user_id, social, now):
    """Stores what one PC sent and checks what can be checked. Returns counts."""
    if not isinstance(social, dict):
        return {}
    out = {"runs": 0, "endorsements": 0, "duels": 0, "crowd": 0}
    my_chars = set()
    with db.tx():
        for r in _list(social.get("runs")):
            if not isinstance(r, dict) or not r.get("id") or not r.get("char") or not _i(r.get("t")):
                continue
            roster = [_s(n, 40) for n in (r.get("roster") or []) if isinstance(n, str)][:39]
            my_chars.add(_s(r["char"], 40))
            out["runs"] += db.run("INSERT OR IGNORE INTO social_runs(user_id, run_id, char, instance, t, ended, roster) "
                                  "VALUES (?,?,?,?,?,?,?)", (user_id, _s(r["id"], 40), _s(r["char"], 40), _s(r.get("instance")),
                                                             _i(r["t"]), _i(r.get("ended")), json.dumps(roster)))
        for g in _list(social.get("given")):
            if not isinstance(g, dict) or g.get("kind") not in KINDS or not g.get("to") or not g.get("run") or not g.get("char"):
                continue
            out["endorsements"] += db.run(
                "INSERT OR IGNORE INTO social_endorsements(user_id, run_id, from_char, to_name, kind, instance, t) VALUES (?,?,?,?,?,?,?)",
                (user_id, _s(g["run"], 40), _s(g["char"], 40), _s(g["to"], 40), g["kind"], _s(g.get("instance")), _i(g.get("t")) or now))
        for d in _list(social.get("duels")):
            if not isinstance(d, dict) or not d.get("ranked") or not d.get("nonce") or d.get("ruleset") not in RULES:
                continue
            if not d.get("char") or not d.get("opp") or not _i(d.get("t")):
                continue
            out["duels"] += db.run("INSERT OR IGNORE INTO social_duels(user_id, nonce, char, opp, won, rules, realm, t) VALUES (?,?,?,?,?,?,?,?)",
                                   (user_id, _s(d["nonce"], 40), _s(d["char"], 40), _s(d["opp"], 40), 1 if d.get("won") else 0,
                                    d["ruleset"], _s(d.get("realm") or "Forever", 30), _i(d["t"])))
        # crowd: only samples newer than the last ones this account sent, never in the future
        row = db.one("SELECT last_t FROM crowd_seen WHERE user_id=?", (user_id,))
        last = row["last_t"] if row else 0
        newest = last
        for c in _list(social.get("crowd")):
            t, n = _i((c or {}).get("t")), (c or {}).get("n")
            if not t or t <= last or t > now + 300 or not isinstance(n, (int, float)) or not 0 <= n <= 500 or not c.get("zone"):
                continue
            lt = time.gmtime(t)
            db.run("INSERT INTO crowd_hours(zone, wday, hour, total, samples) VALUES (?,?,?,?,1) ON CONFLICT(zone, wday, hour) "
                   "DO UPDATE SET total = total + excluded.total, samples = samples + 1",
                   (_s(c["zone"], 60), lt.tm_wday, lt.tm_hour, float(n)))
            newest = max(newest, t)
            out["crowd"] += 1
        if newest > last:
            db.run("INSERT INTO crowd_seen(user_id, last_t) VALUES (?,?) ON CONFLICT(user_id) DO UPDATE SET last_t=excluded.last_t",
                   (user_id, newest))
    out["checked"] = check_endorsements(db, now)
    out["rated"] = check_duels(db, now)
    return out


def _runs_match(a, b):
    """a and b are rows of social_runs from two different accounts: same dungeon, close start, each in the other's group."""
    if a["user_id"] == b["user_id"] or (a["instance"] or "") != (b["instance"] or ""):
        return False
    if abs(a["t"] - b["t"]) > RUN_SLACK:
        return False
    return a["char"] in json.loads(b["roster"]) and b["char"] in json.loads(a["roster"])


def check_endorsements(db, now):
    """Marks endorsements checked when the receiver's own add-on recorded the same run."""
    n = 0
    for e in db.q("SELECT * FROM social_endorsements WHERE checked_at IS NULL"):
        giver = db.one("SELECT * FROM social_runs WHERE user_id=? AND run_id=?", (e["user_id"], e["run_id"]))
        if not giver:
            continue
        for other in db.q("SELECT * FROM social_runs WHERE char=? AND instance IS ? AND t BETWEEN ? AND ?",
                          (e["to_name"], giver["instance"], giver["t"] - RUN_SLACK, giver["t"] + RUN_SLACK)):
            if _runs_match(giver, other):
                n += db.run("UPDATE social_endorsements SET checked_at=?, to_user=? WHERE user_id=? AND run_id=? AND to_name=?",
                            (now, other["user_id"], e["user_id"], e["run_id"], e["to_name"]))
                break
    return n


def _elo(ra, rb, score_a):
    exp = 1 / (1 + 10 ** ((rb - ra) / 400))
    return K * (score_a - exp)


def check_duels(db, now):
    """Pairs the two reports of each duel; a confirmed result moves both ratings (with a daily cap per pair)."""
    n = 0
    for d in db.q("SELECT * FROM social_duels WHERE won=1 AND nonce NOT IN (SELECT nonce FROM duel_results)"):
        other = db.one("SELECT * FROM social_duels WHERE nonce=? AND user_id<>? AND won=0 AND char=? AND opp=? AND rules=? AND realm=?",
                       (d["nonce"], d["user_id"], d["opp"], d["char"], d["rules"], d["realm"]))
        if not other or abs(other["t"] - d["t"]) > 600:
            continue
        season, _ = season_of(d["t"])
        day = d["t"] - d["t"] % 86400
        same = db.one("SELECT COUNT(*) n FROM duel_results WHERE rated=1 AND realm=? AND rules=? AND t BETWEEN ? AND ? AND "
                      "((winner=? AND loser=?) OR (winner=? AND loser=?))",
                      (d["realm"], d["rules"], day, day + 86399, d["char"], d["opp"], d["opp"], d["char"]))["n"]
        rated = same < PAIR_PER_DAY
        with db.tx():
            db.run("INSERT INTO duel_results(nonce, season, realm, rules, winner, loser, t, rated) VALUES (?,?,?,?,?,?,?,?)",
                   (d["nonce"], season, d["realm"], d["rules"], d["char"], d["opp"], d["t"], 1 if rated else 0))
            if rated:
                key = (season, d["realm"], d["rules"])

                def get(name):
                    r = db.one("SELECT rating FROM duel_ratings WHERE season=? AND realm=? AND rules=? AND name=?", key + (name,))
                    return r["rating"] if r else START
                rw, rl = get(d["char"]), get(d["opp"])
                delta = _elo(rw, rl, 1)
                for name, r, w, l in ((d["char"], rw + delta, 1, 0), (d["opp"], rl - delta, 0, 1)):
                    db.run("INSERT INTO duel_ratings(season, realm, rules, name, rating, w, l) VALUES (?,?,?,?,?,?,?) "
                           "ON CONFLICT(season, realm, rules, name) DO UPDATE SET rating=excluded.rating, w=w+excluded.w, l=l+excluded.l",
                           key + (name, r, w, l))
        n += 1
    return n


# --------------------------------------------------------------------------
def summary(db, user_id, now, crowd_zone=None):
    """GET /v1/social: what this account's PC and phone show."""
    mine = {r["char"] for r in db.q("SELECT DISTINCT char FROM social_runs WHERE user_id=?", (user_id,))}
    mine |= {r["char"] for r in db.q("SELECT DISTINCT char FROM social_duels WHERE user_id=?", (user_id,))}
    checked = [{"run": r["run_id"], "from": r["from_char"], "to": r["to_name"], "kind": r["kind"], "instance": r["instance"],
                "t": r["t"]} for r in db.q("SELECT * FROM social_endorsements WHERE to_user=? ORDER BY t DESC LIMIT 300", (user_id,))]
    given = db.one("SELECT COUNT(*) n, SUM(checked_at IS NOT NULL) c FROM social_endorsements WHERE user_id=?", (user_id,))
    season, season_name = season_of(now)
    ladders = []
    keys = db.q("SELECT DISTINCT realm, rules FROM duel_ratings WHERE season=?", (season,))
    for k in keys:
        top = [{"name": r["name"], "rating": round(r["rating"]), "w": r["w"], "l": r["l"]}
               for r in db.q("SELECT * FROM duel_ratings WHERE season=? AND realm=? AND rules=? ORDER BY rating DESC LIMIT 10",
                             (season, k["realm"], k["rules"]))]
        me = [{"name": r["name"], "rating": round(r["rating"]), "w": r["w"], "l": r["l"],
               "rank": db.one("SELECT COUNT(*) n FROM duel_ratings WHERE season=? AND realm=? AND rules=? AND rating>?",
                              (season, k["realm"], k["rules"], r["rating"]))["n"] + 1}
              for r in db.q("SELECT * FROM duel_ratings WHERE season=? AND realm=? AND rules=?", (season, k["realm"], k["rules"]))
              if r["name"] in mine]
        if me or top:
            ladders.append({"realm": k["realm"], "rules": k["rules"], "top": top, "me": me})
    ladders.sort(key=lambda l: (not l["me"], l["realm"], l["rules"]))
    zones = [r["zone"] for r in db.q("SELECT zone, SUM(samples) n FROM crowd_hours GROUP BY zone ORDER BY n DESC LIMIT 40")]
    crowd = {"zones": zones, "tz": "UTC"}
    if crowd_zone:
        grid = [[None] * 24 for _ in range(7)]
        contributors = 0
        for r in db.q("SELECT * FROM crowd_hours WHERE zone=?", (crowd_zone,)):
            grid[r["wday"]][r["hour"]] = round(r["total"] / r["samples"], 1)
            contributors += r["samples"]
        crowd.update(zone=crowd_zone, grid=grid, samples=contributors)
    return {"season": {"id": season, "name": season_name}, "endorsements": {"checked": checked, "given": given["n"],
            "givenChecked": given["c"] or 0}, "ladders": ladders, "crowd": crowd}


def forget_user_chars(db, user_id):
    """Account deletion cascades through user_id; ladders keep only names (no account), removed here too."""
    names = {r["char"] for r in db.q("SELECT DISTINCT char FROM social_duels WHERE user_id=?", (user_id,))}
    for n in names:
        db.run("DELETE FROM duel_ratings WHERE name=?", (n,))
