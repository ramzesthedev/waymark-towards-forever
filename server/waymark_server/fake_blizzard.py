"""A fake Battle.net for local testing (WAYMARK_FAKE_BLIZZARD=1) and the automated tests.
Answers like the real OAuth and Forever profile API, with two sample characters."""
import json
import urllib.parse

import httpx

ACCOUNT = {
    "id": 123456789,
    "battletag": "Andrei#2148",
}

CHARACTERS = {
    "andrei-lightfoot": {"name": "Andrei", "surname": "Lightfoot", "level": 15, "class": "Hunter",
                         "race": "Human", "faction": "Alliance", "ruleset": "Normal"},
    "mira-ashvale": {"name": "Mira", "surname": "Ashvale", "level": 11, "class": "Priest",
                     "race": "Dwarf", "faction": "Alliance", "ruleset": "Normal"},
}


class FakeBattleNet:
    def __init__(self):
        self.valid_codes = {"fake-code": ACCOUNT}
        self.deleted = set()           # slugs that now answer 404
        self.requests = []

    def handler(self, request: httpx.Request):
        self.requests.append(request)
        url = request.url
        if url.host == "oauth.battle.net" and url.path == "/token":
            form = dict(urllib.parse.parse_qsl(request.content.decode()))
            if form.get("grant_type") == "client_credentials":
                return _ok({"access_token": "app-token", "expires_in": 86399, "token_type": "bearer"})
            if form.get("grant_type") == "authorization_code" and form.get("code") in self.valid_codes:
                return _ok({"access_token": "user-token-" + form["code"], "expires_in": 86399,
                            "scope": "openid wow.profile", "token_type": "bearer"})
            return httpx.Response(400, json={"error": "invalid_grant"})
        if url.host == "oauth.battle.net" and url.path.endswith("/userinfo"):
            if not request.headers.get("authorization", "").startswith("Bearer user-token-"):
                return httpx.Response(401, json={"error": "invalid_token"})
            return _ok({"sub": str(ACCOUNT["id"]), "id": ACCOUNT["id"], "battletag": ACCOUNT["battletag"]})
        if url.host.endswith(".api.blizzard.com"):
            region = url.host.split(".")[0]
            if url.path == "/profile/user/wow":
                if not request.headers.get("authorization", "").startswith("Bearer user-token-"):
                    return httpx.Response(401, json={"detail": "Unauthorized"})
                return _ok(_account(region, self.deleted))
            if url.path.startswith("/profile/wow/character/"):
                parts = url.path.split("/")[4:]
                slug, part = parts[0], (parts[1] if len(parts) > 1 else None)
                c = CHARACTERS.get(slug)
                if not c or slug in self.deleted:
                    return httpx.Response(404, json={"detail": "Not Found"})
                return _ok(_character(region, slug, c, part))
        return httpx.Response(404, json={"detail": "Not Found"})

    def transport(self):
        return httpx.MockTransport(self.handler)


def _ok(body):
    return httpx.Response(200, content=json.dumps(body).encode(), headers={"content-type": "application/json"})


def _account(region, deleted):
    chars = []
    for slug, c in CHARACTERS.items():
        if slug in deleted:
            continue
        chars.append({
            "character": {"href": f"https://{region}.api.blizzard.com/profile/wow/character/{slug}?namespace=profile-forever-{region}"},
            "protected_character": {"href": "https://example.invalid/protected"},
            "name": c["name"], "surname": c["surname"], "level": c["level"],
            "playable_class": {"name": c["class"]}, "playable_race": {"name": c["race"]},
            "faction": {"type": c["faction"].upper(), "name": c["faction"]}, "ruleset": {"name": c["ruleset"]},
        })
    return {"id": ACCOUNT["id"], "wow_accounts": [{"id": 1, "characters": chars}]}


def _character(region, slug, c, part):
    if part == "equipment":
        return {"equipped_items": [{"slot": {"type": "CHEST"}, "name": "Rugged Leather Vest", "level": {"value": 14},
                                    "quality": {"type": "UNCOMMON"}}]}
    if part == "professions":
        return {"primaries": [{"profession": {"name": "Skinning"}, "skill_points": 72, "max_skill_points": 150}]}
    if part == "specializations":
        return {"specializations": []}
    return {"name": c["name"], "surname": c["surname"], "level": c["level"],
            "character_class": {"name": c["class"]}, "race": {"name": c["race"]},
            "faction": {"name": c["faction"]}, "ruleset": {"name": c["ruleset"]}}
