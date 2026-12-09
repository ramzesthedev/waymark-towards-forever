"""0.3: checked endorsements, duel ladders and the crowd forecast, with two Waymark accounts."""
import time

from waymark_server.security import sha256

from conftest import sign_in

T = 1_765_000_000   # a fixed moment (December 2025)


def account(client, uid, char):
    """A second (or third) Waymark account with one linked PC; returns its device headers."""
    db = client.app.state.db
    db.run("INSERT INTO users(id, bnet_id, battletag, region, created_at, last_seen_at) VALUES (?,?,?,?,?,?)",
           (uid, "bnet-" + uid, char + "#1", "eu", T, int(time.time())))
    tok = "wmd_" + uid
    db.run("INSERT INTO devices(id, user_id, token_hash, name, method, created_at) VALUES (?,?,?,?,?,?)",
           ("dev-" + uid, uid, sha256(tok), "PC", "code", T))
    return {"Authorization": "Bearer " + tok}


def run(rid, char, roster, t=T, instance="The Deadmines"):
    return {"id": rid, "t": t, "ended": t + 1500, "instance": instance, "char": char, "level": 18, "bosses": 3, "roster": roster}


def sync(client, h, social):
    r = client.post("/v1/sync", json={"characters": [], "social": social}, headers=h)
    assert r.status_code == 200, r.text
    return r.json()["social"]


def test_endorsement_counts_only_when_both_recorded_the_run(client):
    ana, bela, mallory = account(client, "u-ana", "Ana"), account(client, "u-bela", "Bela"), account(client, "u-mal", "Mallory")
    # Ana endorses Bela for a run both recorded
    sync(client, ana, {"runs": [run("ra", "Ana", ["Bela", "Cid"])],
                       "given": [{"t": T + 1600, "to": "Bela", "kind": "lifesaver", "run": "ra", "instance": "The Deadmines", "char": "Ana"},
                                 {"t": T + 1600, "to": "Cid", "kind": "rude", "run": "ra", "char": "Ana"}]})   # not a kind Waymark has
    s = client.get("/v1/social", headers=bela).json()
    assert s["endorsements"]["checked"] == []           # Bela's add-on hasn't said anything yet
    out = sync(client, bela, {"runs": [run("rb", "Bela", ["Ana", "Cid"], T + 120)]})
    assert out["checked"] == 1
    s = client.get("/v1/social", headers=bela).json()
    assert [(e["from"], e["kind"], e["run"]) for e in s["endorsements"]["checked"]] == [("Ana", "lifesaver", "ra")]
    # Mallory claims to have endorsed Bela in a run Bela never had: never counts
    sync(client, mallory, {"runs": [run("rm", "Mallory", ["Bela"], T + 60)],
                           "given": [{"t": T, "to": "Bela", "kind": "leader", "run": "rm", "char": "Mallory"}]})
    s = client.get("/v1/social", headers=bela).json()
    assert len(s["endorsements"]["checked"]) == 1
    # a run hours later doesn't match either
    sync(client, mallory, {"runs": [run("rm2", "Mallory", ["Bela"], T + 9000)],
                           "given": [{"t": T, "to": "Bela", "kind": "kind", "run": "rm2", "char": "Mallory"}]})
    sync(client, bela, {"runs": [run("rb2", "Bela", ["Mallory"], T + 20000)]})
    assert len(client.get("/v1/social", headers=bela).json()["endorsements"]["checked"]) == 1
    db = client.app.state.db
    assert db.one("SELECT COUNT(*) n FROM social_endorsements WHERE kind='rude'")["n"] == 0


def duel(nonce, char, opp, won, t=T, rules="level", realm="Normal", ranked=True):
    return {"t": t, "opp": opp, "won": won, "nonce": nonce, "ruleset": rules, "ranked": ranked, "realm": realm, "char": char}


def test_duel_ladder_needs_both_reports_and_caps_a_pair(client):
    ana, bela = account(client, "u-ana", "Ana"), account(client, "u-bela", "Bela")
    sync(client, ana, {"duels": [duel("n1", "Ana", "Bela", True)]})
    assert client.get("/v1/social", headers=ana).json()["ladders"] == []     # one side only: nothing yet
    out = sync(client, bela, {"duels": [duel("n1", "Bela", "Ana", False, T + 2)]})
    assert out["rated"] == 1
    # a liar: both claim to have won n2 -> never rated
    sync(client, ana, {"duels": [duel("n2", "Ana", "Bela", True, T + 100)]})
    sync(client, bela, {"duels": [duel("n2", "Bela", "Ana", True, T + 100)]})
    # four more honest wins the same day: only 2 more move ratings (3 a day per pair)
    for i in range(3, 7):
        sync(client, ana, {"duels": [duel(f"n{i}", "Ana", "Bela", True, T + 200 * i)]})
        sync(client, bela, {"duels": [duel(f"n{i}", "Bela", "Ana", False, T + 200 * i)]})
    db = client.app.state.db
    assert db.one("SELECT COUNT(*) n FROM duel_results")["n"] == 5
    assert db.one("SELECT COUNT(*) n FROM duel_results WHERE rated=1")["n"] == 3
    r = db.one("SELECT * FROM duel_ratings WHERE name='Ana'")
    assert (r["w"], r["l"]) == (3, 0) and r["rating"] > 1530
    # the ladder is per game ruleset and duel rules; the season is the quarter of the duel
    sync(client, ana, {"duels": [duel("h1", "Ana", "Bela", True, T, realm="Hardcore", rules="open")]})
    sync(client, bela, {"duels": [duel("h1", "Bela", "Ana", False, T, realm="Hardcore", rules="open")]})
    seasons = {r["season"] for r in db.q("SELECT season FROM duel_results")}
    assert seasons == {"2025-q4"}
    # summary shows the current season only: move the results into it to look at the ladder
    import waymark_server.social as soc
    cur, _ = soc.season_of(int(time.time()))
    db.run("UPDATE duel_ratings SET season=?", (cur,))
    lad = client.get("/v1/social", headers=bela).json()["ladders"]
    assert {(l["realm"], l["rules"]) for l in lad} == {("Normal", "level"), ("Hardcore", "open")}
    normal = next(l for l in lad if l["realm"] == "Normal")
    assert normal["top"][0]["name"] == "Ana" and normal["me"][0]["name"] == "Bela" and normal["me"][0]["rank"] == 2
    unranked = sync(client, ana, {"duels": [duel("u1", "Ana", "Bela", True, ranked=False)]})
    assert unranked["duels"] == 0


def test_crowd_forecast_is_anonymous_and_not_double_counted(client):
    ana, bela = account(client, "u-ana", "Ana"), account(client, "u-bela", "Bela")
    monday_18 = 1_764_871_200   # Thu 4 Dec 2025 18:00 UTC
    samples = [{"t": monday_18 + i * 600, "zone": "Westfall", "n": 10} for i in range(3)]
    assert sync(client, ana, {"crowd": samples})["crowd"] == 3
    assert sync(client, ana, {"crowd": samples})["crowd"] == 0          # the same save again
    sync(client, bela, {"crowd": [{"t": monday_18 + 60, "zone": "Westfall", "n": 30},
                                  {"t": monday_18, "zone": "Elwynn Forest", "n": 999},       # nonsense count dropped
                                  {"t": int(time.time()) + 86400, "zone": "Westfall", "n": 5}]})  # in the future: dropped
    s = client.get("/v1/social?crowdZone=Westfall", headers=ana).json()["crowd"]
    g = time.gmtime(monday_18)
    assert s["zone"] == "Westfall" and s["tz"] == "UTC"
    assert s["grid"][g.tm_wday][g.tm_hour] == 15.0          # (10+10+10+30)/4
    assert "Elwynn Forest" not in s["zones"]
    assert "Ana" not in str(s)


def test_phone_session_reads_social_and_delete_removes_it(client):
    j, h = sign_in(client)
    tok = client.post("/v1/link", json={"code": client.post("/v1/link-codes", headers=h).json()["code"]}).json()["token"]
    pc = {"Authorization": "Bearer " + tok}
    other = account(client, "u-ana", "Ana")
    sync(client, pc, {"runs": [run("r1", "Andrei", ["Ana"])], "duels": [duel("d1", "Andrei", "Ana", True)]})
    sync(client, other, {"runs": [run("r2", "Ana", ["Andrei"])], "duels": [duel("d1", "Ana", "Andrei", False)],
                         "given": [{"t": T, "to": "Andrei", "kind": "teacher", "run": "r2", "char": "Ana"}]})
    s = client.get("/v1/social", headers=h).json()
    assert s["endorsements"]["checked"][0]["kind"] == "teacher"
    assert s["season"]["name"].startswith("Season of")
    assert client.get("/v1/social").status_code == 401
    ex = client.get("/v1/me/export", headers=h).json()
    assert ex["social"]["social_runs"][0]["char"] == "Andrei"
    client.delete("/v1/me", headers=h)
    db = client.app.state.db
    assert db.one("SELECT COUNT(*) n FROM social_runs WHERE char='Andrei'")["n"] == 0
    assert db.one("SELECT COUNT(*) n FROM duel_ratings WHERE name='Andrei'")["n"] == 0


def test_sample_save_file_goes_through(client):
    """The real uploader payload (from the add-on test's save file) is accepted with its social part."""
    import waymark_uploader as wu
    from conftest import SAMPLE_SV
    with open(SAMPLE_SV, encoding="utf-8") as f:
        payload = wu.build_payload(wu.parse_saved_variables(f.read()), 1)
    assert "note" not in str(payload["social"]["runs"])          # People Book notes never leave the PC
    assert "patient" not in str(payload["social"])
    h = account(client, "u-x", "Andrei")
    r = client.post("/v1/sync", json=payload, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["social"]["runs"] == 1
