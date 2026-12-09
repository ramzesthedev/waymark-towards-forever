// Waymark towards Forever: phone web app, served by the Waymark online server at /app/.
// Works in the Waymark Android app (window.WaymarkApp) and in any phone browser (iPhone too).
// Free and open source (MIT). Unofficial, not affiliated with Blizzard Entertainment.
"use strict";
var DISCORD = "https://discord.gg/py6z6jarvB";
var NATIVE = window.WaymarkApp || null;
var IN_APP = !!(NATIVE && NATIVE.openSignIn);
var BNET = '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M18.94 8.296C15.9 6.892 11.534 6 7.426 6.332c.206-1.36.714-2.308 1.548-2.508 1.148-.275 2.4.48 3.594 1.854.782.102 1.71.28 2.355.429C12.747 2.013 9.828-.282 7.607.565c-1.688.644-2.553 2.97-2.448 6.094-2.2.468-3.915 1.3-5.013 2.495-.056.065-.181.227-.137.305.034.058.146-.008.194-.04 1.274-.89 2.904-1.373 5.027-1.676.303 3.333 1.713 7.56 4.055 10.952-1.28.502-2.356.536-2.946-.087-.812-.856-.784-2.318-.19-4.04a26.764 26.764 0 0 1-.807-2.254c-2.459 3.934-2.986 7.61-1.143 9.11 1.402 1.14 3.847.725 6.502-.926 1.505 1.672 3.083 2.74 4.667 3.094.084.015.287.043.332-.034.034-.06-.08-.124-.131-.149-1.408-.657-2.64-1.828-3.964-3.515 2.735-1.929 5.691-5.263 7.457-8.988 1.076.86 1.64 1.773 1.398 2.595-.336 1.131-1.615 1.84-3.403 2.185a27.697 27.697 0 0 1-1.548 1.826c4.634.16 8.08-1.22 8.458-3.565.286-1.786-1.295-3.696-4.053-5.17.696-2.139.832-4.04.346-5.588-.029-.08-.106-.27-.196-.27-.068 0-.067.13-.063.187.135 1.547-.263 3.2-1.062 5.19zm-8.533 9.869c-1.96-3.145-3.09-6.849-3.082-10.594 3.702-.124 7.474.748 10.714 2.627-1.743 3.269-4.385 6.1-7.633 7.966h.001z"/></svg>';
var QUALITY = {POOR: "#9D9D9D", COMMON: "#FFFFFF", UNCOMMON: "#1EFF00", RARE: "#3A9BFF", EPIC: "#B65CFF", LEGENDARY: "#FF8000"};
var ADDON_QUALITY = ["POOR", "COMMON", "UNCOMMON", "RARE", "EPIC", "LEGENDARY"];
var SLOTS = {head: "Head", neck: "Neck", shoulder: "Shoulders", back: "Back", chest: "Chest", shirt: "Shirt", tabard: "Tabard",
  wrist: "Wrists", hands: "Hands", waist: "Waist", legs: "Legs", feet: "Feet", finger1: "Ring", finger2: "Ring", finger_1: "Ring",
  finger_2: "Ring", trinket1: "Trinket", trinket2: "Trinket", trinket_1: "Trinket", trinket_2: "Trinket", mainhand: "Main hand",
  main_hand: "Main hand", offhand: "Off hand", off_hand: "Off hand", ranged: "Ranged"};

// ------------------------------------------------------------------ small helpers
function $(id) { return document.getElementById(id); }
function esc(s) { return s == null ? "" : String(s).replace(/[&<>"']/g, function (c) { return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]; }); }
function nameOf(v) {
  if (v && typeof v === "object") { v = v.name || v.type; if (v && typeof v === "object") v = v.en_GB || v.en_US || Object.values(v)[0]; }
  return typeof v === "string" ? v : null;
}
function num(v) { if (v && typeof v === "object") v = v.value != null ? v.value : v.effective; return typeof v === "number" ? v : null; }
function ago(t) {
  if (!t) return "never";
  var s = Math.max(0, Date.now() / 1000 - t);
  if (s < 90) return "just now";
  if (s < 5400) return Math.round(s / 60) + " min ago";
  if (s < 129600) return Math.round(s / 3600) + " h ago";
  return Math.round(s / 86400) + " days ago";
}
function view(html) { $("view").innerHTML = html; window.scrollTo(0, 0); }
function loading() { view('<div class="loading">Loading&hellip;</div>'); }
var store = {
  get: function (k) { try { return localStorage.getItem("wm." + k); } catch (e) { return null; } },
  set: function (k, v) { try { v == null ? localStorage.removeItem("wm." + k) : localStorage.setItem("wm." + k, v); } catch (e) {} }
};
function signedIn() { return !!store.get("token"); }

function api(method, path, body) {
  var h = {"Accept": "application/json"};
  if (store.get("token")) h.Authorization = "Bearer " + store.get("token");
  if (body !== undefined) h["Content-Type"] = "application/json";
  return fetch(path, {method: method, headers: h, body: body === undefined ? undefined : JSON.stringify(body), cache: "no-store"})
    .catch(function () { var e = new Error("Can't reach Waymark online. Check your internet connection and try again."); e.status = 0; throw e; })
    .then(function (r) {
      return r.text().then(function (t) {
        var j = {}; try { j = t ? JSON.parse(t) : {}; } catch (e) {}
        if (r.ok) return j;
        var err = new Error(j.error || ("Waymark online answered " + r.status)); err.status = r.status;
        if (r.status === 401 && store.get("token")) { store.set("token", null); tellApp(false); }
        throw err;
      });
    });
}
function tellApp(on) { if (NATIVE && NATIVE.setSignedIn) try { NATIVE.setSignedIn(!!on); } catch (e) {} }
function failed(e, retry) {
  if (e.status === 401) { location.hash = "#/"; return route(); }
  view('<div class="card alert"><h2 class="bad">Something went wrong</h2><p class="small">' + esc(e.message) + '</p></div>' +
       '<button class="btn" id="retry">Try again</button>' + pcFallback());
  $("retry").onclick = retry || route;
}
function pcFallback() {
  return (NATIVE && NATIVE.hasPc && NATIVE.hasPc()) ?
    '<button class="ghost" data-go="home-pc">At home? Open my PC over Wi-Fi instead</button>' : "";
}

// ------------------------------------------------------------------ Battle.net sign-in (PKCE)
function b64url(bytes) {
  var s = ""; bytes = new Uint8Array(bytes);
  for (var i = 0; i < bytes.length; i++) s += String.fromCharCode(bytes[i]);
  return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}
function signIn(switchAccount) {
  var rnd = new Uint8Array(48); crypto.getRandomValues(rnd);
  var verifier = b64url(rnd);
  store.set("verifier", verifier);
  crypto.subtle.digest("SHA-256", new TextEncoder().encode(verifier)).then(function (d) {
    var q = new URLSearchParams({app_redirect: IN_APP ? "waymark://auth" : location.origin + "/app/",
      code_challenge: b64url(d), region: store.get("region") || "eu", "switch": switchAccount ? "1" : "0"});
    var url = location.origin + "/v1/auth/battlenet/start?" + q.toString();
    if (IN_APP) NATIVE.openSignIn(url); else location.href = url;
  });
}
function finishSignIn(ticket) {
  view('<div class="loading">Signing you in&hellip;</div>');
  api("POST", "/v1/auth/session", {ticket: ticket, codeVerifier: store.get("verifier") || ""}).then(function (j) {
    store.set("verifier", null);
    store.set("token", j.sessionToken);
    tellApp(true);
    renderConfirm(j);
  }).catch(function (e) { renderWelcome(e.message); });
}
function renderConfirm(j) {
  var chars = j.characters || [];
  var list = chars.map(function (c) {
    return '<div class="row small"><span>' + esc(c.name) + '</span><span class="muted">' +
      esc([c.level ? "Level " + c.level : null, c.className].filter(Boolean).join(" ")) + '</span></div>';
  }).join("");
  view('<h1>Is this the right Battle.net account?</h1><div class="card"><div class="small muted">Signed in as</div>' +
    '<div style="font-size:24px;font-weight:700;color:var(--amber)">' + esc(j.account && j.account.battletag || "your Battle.net account") + '</div>' +
    '<div class="small muted" style="margin-top:8px">' + (chars.length ? chars.length + " Forever character" + (chars.length === 1 ? "" : "s") + " found" :
      "No Forever characters found yet (Battle.net lists them from level 10, after you log out with them).") + '</div>' + list + '</div>' +
    '<button class="btn" id="yes">Yes, that\'s me</button><button class="ghost bnet" id="no">' + BNET + '<span>No, use a different account</span></button>');
  $("yes").onclick = function () { var p = store.get("pendingPair"); location.hash = p ? "#/pair/" + p : "#/"; route(); };
  $("no").onclick = function () {
    var del = j.newAccount ? api("DELETE", "/v1/me") : Promise.resolve();
    del.catch(function () {}).then(function () { return api("POST", "/v1/auth/signout").catch(function () {}); })
      .then(function () { store.set("token", null); tellApp(false); signIn(true); });
  };
}
function renderWelcome(error) {
  var region = store.get("region") || "eu";
  view('<div class="hero"><img src="icon.png" alt=""><h1>Your Forever characters, anywhere</h1>' +
    '<p class="muted small">Sign in on Blizzard\'s own page. Waymark never sees your password.</p></div>' +
    (error ? '<div class="card alert small bad">' + esc(error) + '</div>' : "") +
    (store.get("pendingPair") ? '<div class="card good small tip">Sign in first, then you can approve the PC that asked to link.</div>' : "") +
    '<div class="card"><label for="region">Region you play on</label><select id="region"><option value="eu">Europe (EU)</option>' +
    '<option value="us">Americas (US)</option></select>' +
    '<button class="btn bnet" id="signin">' + BNET + '<span>Sign in with Battle.net</span></button></div>' +
    '<div class="card small"><h2>What you get</h2><p>Level, gear, talents and professions from Battle.net. Link your PC once and you also see gold, bags, location and quests from the Waymark game add-on, on Wi-Fi or mobile data.</p></div>' + pcFallback());
  $("region").value = region;
  $("region").onchange = function () { store.set("region", this.value); };
  $("signin").onclick = function () { this.disabled = true; signIn(false); };
}

// ------------------------------------------------------------------ characters
function charCard(c) {
  var horde = (c.faction || "").toLowerCase().indexOf("horde") === 0;
  var initials = (c.name || "?").split(/\s+/).slice(0, 2).map(function (w) { return w[0]; }).join("").toUpperCase();
  var line2 = [c.level ? "Level " + c.level : null, c.raceName, c.className].filter(Boolean).join(" ");
  var line3 = [c.faction, c.ruleset ? c.ruleset + " ruleset" : null, c.region].filter(Boolean).join(" · ");
  var src = c.sources || [];
  var chips = src.indexOf("addon") >= 0 ? '<span class="chip">Live Sync · ' + esc(ago(c.addonUpdatedAt)) + '</span>' : '<span class="chip off">Battle.net only</span>';
  return '<a class="card char" href="#/c/' + encodeURIComponent(c.key) + '"><span class="av' + (horde ? " h" : "") + '">' + esc(initials) + '</span>' +
    '<span style="flex:1"><b style="font-size:17px">' + esc(c.name) + '</b><br><span class="small">' + esc(line2) + '</span><br>' +
    '<span class="small muted">' + esc(line3) + '</span><br>' + chips + '</span><span class="muted" style="font-size:22px">&#8250;</span></a>';
}
function renderChars(refresh) {
  if (!refresh) loading();
  Promise.all([api("GET", "/v1/characters" + (refresh ? "?refresh=1" : "")), api("GET", "/v1/me")]).then(function (r) {
    var j = r[0], me = r[1], out = ['<h1>Your characters</h1><p class="small muted" style="margin-top:0">Signed in as <b>' + esc(me.battletag) + '</b> · ' + esc(me.region) + '</p>'];
    if (j.battlenetSignInNeeded)
      out.push('<div class="card small"><span class="warn">Battle.net asks you to sign in again to refresh your character list</span> (Blizzard sign-ins last 24 hours). Gear and add-on data still update.' +
        '<button class="ghost bnet" id="again">' + BNET + '<span>Sign in again</span></button></div>');
    if (!me.linkedPCs)
      out.push('<a class="card good small" style="display:block;color:inherit;text-decoration:none" href="#/pcs"><b class="tip">Link your PC</b><br>' +
        'Add gold, bags, location and quests from the Waymark game add-on. Takes a minute. &#8250;</a>');
    (j.characters || []).slice().sort(function (a, b) { return (b.level || 0) - (a.level || 0); }).forEach(function (c) { out.push(charCard(c)); });
    if (!(j.characters || []).length)
      out.push('<div class="card small muted">No Forever characters yet. Battle.net lists characters from level 10, after you log out with them.</div>');
    out.push('<button class="ghost" id="refresh">Refresh now</button>');
    out.push('<p class="small muted" style="font-size:11px">' + esc(j.attribution) + '</p>');
    view(out.join(""));
    $("refresh").onclick = function () { this.textContent = "Refreshing…"; renderChars(true); };
    if ($("again")) $("again").onclick = function () { signIn(false); };
  }).catch(function (e) { failed(e); });
}
function renderCharacter(key, refresh) {
  if (!refresh) loading();
  api("GET", "/v1/characters/" + encodeURIComponent(key) + (refresh ? "?refresh=1" : "")).then(function (d) {
    var bn = d.battlenet || {}, p = bn.profile || {}, a = d.addon, s = d.summary || {}, out = [];
    var name = [nameOf(p.name), nameOf(p.surname)].filter(Boolean).join(" ") || s.name || (a && a.name);
    var level = p.level || (a && a.level) || s.level, cls = nameOf(p.character_class) || (a && a.className) || s.className;
    var race = nameOf(p.race) || (a && a.raceName) || s.raceName, faction = nameOf(p.faction) || (a && a.faction) || s.faction;
    var ruleset = nameOf(p.ruleset) || nameOf(p.realm) || s.ruleset, guild = nameOf(p.guild) || (a && a.guild);
    var initials = (name || "?").split(/\s+/).slice(0, 2).map(function (w) { return w[0]; }).join("").toUpperCase();
    var meta = [faction, ruleset ? ruleset + " ruleset" : null, s.region, guild ? "<" + guild + ">" : null].filter(Boolean).join(" · ");
    out.push('<div class="card"><div style="display:flex;gap:14px;align-items:center"><span class="av big' + ((faction || "").toLowerCase().indexOf("horde") === 0 ? " h" : "") + '">' + esc(initials) + '</span>' +
      '<div><h1 style="margin:0">' + esc(name) + '</h1><div>Level ' + esc(level) + ' ' + esc(race) + ' ' + esc(cls) + '</div><div class="small muted">' + esc(meta) + '</div></div></div>' +
      '<div class="small" style="border-top:1px solid var(--line);margin-top:12px;padding-top:10px">' +
      '<div><span class="dot" style="background:#8FB8F0"></span><b>Battle.net</b> · ' + (d.battlenet ? "checked " + esc(ago(bn.fetchedAt)) : "not used for this character") + '</div>' +
      '<div style="margin-top:6px"><span class="dot" style="background:' + (a ? "#5CC8B8" : "#45537A") + '"></span><b>Game add-on</b> · ' +
      (a ? "saved " + esc(ago(a.savedAt || a.receivedAt)) : 'not linked yet · <a href="#/pcs" style="color:var(--amber)">Link my PC</a>') + '</div>' +
      '<button class="ghost" id="refresh">Refresh now</button></div></div>');
    // level and XP
    var xpHtml = '<div class="small muted">XP and rested XP come from the game add-on.</div>';
    if (a && typeof a.xp === "number" && a.xpMax) {
      var pct = Math.round(a.xp / a.xpMax * 100);
      xpHtml = '<div class="bar"><i style="width:' + pct + '%"></i></div><div class="small">' + a.xp.toLocaleString() + ' / ' + a.xpMax.toLocaleString() +
        ' XP · ' + (a.xpMax - a.xp).toLocaleString() + ' to level ' + ((level || 0) + 1) + '</div>' +
        (a.rested ? '<div class="small tip">Rested bonus: ' + a.rested.toLocaleString() + ' XP. Kills give double XP until it runs out.</div>' : "");
    }
    out.push('<div class="card"><h2>Level and experience</h2><div style="font-size:20px;font-weight:700">Level ' + esc(level) + '</div>' + xpHtml + '</div>');
    // gold
    if (a && typeof a.moneyCopper === "number") {
      var m = a.moneyCopper;
      out.push('<div class="card"><h2>Gold <small>game add-on</small></h2><span class="gold">' + Math.floor(m / 10000) + 'g</span> <span class="silver">' +
        Math.floor(m / 100) % 100 + 's</span> <span class="copper">' + m % 100 + 'c</span><div class="small muted" style="margin-top:6px">Bags: ' +
        esc(a.freeBagSlots != null ? a.freeBagSlots : "?") + ' free slots</div></div>');
    } else {
      out.push('<div class="card dash"><h2>Gold and bags <small>needs the add-on</small></h2><div class="small">Battle.net doesn\'t share gold. ' +
        '<a href="#/pcs" style="color:var(--amber)">Link your PC</a> and the Waymark add-on sends it when you log out.</div></div>');
    }
    // gear
    var rows = [], ilvls = [], eq = (bn.equipment || {}).equipped_items || [];
    if (eq.length) {
      eq.forEach(function (it) {
        var slot = ((it.slot || {}).type || "").toLowerCase(), q = ((it.quality || {}).type || "COMMON").toUpperCase(), il = num(it.level);
        if (il) ilvls.push(il);
        rows.push([SLOTS[slot] || nameOf(it.slot) || slot, nameOf(it.name) || "Unknown item", QUALITY[q] || "#fff", il, (it.durability || {}).display_string || ""]);
      });
    } else if (a && a.gear && a.gear.length) {
      a.gear.forEach(function (g) {
        if (g.ilvl) ilvls.push(g.ilvl);
        rows.push([SLOTS[g.slot] || g.slot, g.name || "Item " + g.id, QUALITY[ADDON_QUALITY[g.quality] || "COMMON"], g.ilvl, g.durMax ? g.dur + " / " + g.durMax : ""]);
      });
    }
    if (rows.length) {
      var avg = num(p.equipped_item_level) || num(p.average_item_level) || (ilvls.length ? Math.round(ilvls.reduce(function (x, y) { return x + y; }, 0) / ilvls.length) : "?");
      var dura = "";
      if (a && a.durabilityPct != null) {
        var low = a.durabilityLowest != null ? a.durabilityLowest : a.durabilityPct;
        dura = '<div class="row"><span class="muted">Durability</span><span style="color:' + (low < 30 ? "var(--red)" : low < 65 ? "var(--warn)" : "var(--teal)") + '">' +
          a.durabilityPct + '% overall' + (a.durabilityLowest != null ? " · lowest item " + a.durabilityLowest + "%" : "") + '</span></div>';
      }
      out.push('<div class="card"><h2>Gear <small>' + (eq.length ? "Battle.net" : "game add-on") + '</small></h2><div class="row"><span class="muted">Average item level</span><b>' + esc(avg) + '</b></div>' + dura +
        rows.map(function (r) {
          return '<div class="row"><span class="muted" style="width:80px;flex:none">' + esc(r[0]) + '</span><span style="flex:1;color:' + r[2] + ';font-weight:600">' + esc(r[1]) +
            '</span><span class="muted small" style="text-align:right">' + (r[3] ? "ilvl " + esc(r[3]) : "") + (r[4] ? "<br>" + esc(r[4]) : "") + '</span></div>';
        }).join("") + '</div>');
    }
    // professions
    var profs = [], pr = bn.professions || {};
    ["primaries", "secondaries"].forEach(function (g) {
      (pr[g] || []).forEach(function (e) {
        var t = (e.tiers || [])[0] || e;
        profs.push([nameOf(e.profession), t.skill_points, t.max_skill_points, (t.known_recipes || []).length, "Battle.net"]);
      });
    });
    var have = profs.map(function (x) { return (x[0] || "").toLowerCase(); });
    ((a && a.professions) || []).forEach(function (e) {
      if (have.indexOf((e.name || "").toLowerCase()) < 0) profs.push([e.name, e.rank, e.max, 0, "game add-on"]);
    });
    if (profs.length) {
      out.push('<div class="card"><h2>Professions</h2>' + profs.map(function (x) {
        var pc = x[2] ? Math.round((x[1] || 0) / x[2] * 100) : 0;
        return '<div style="margin:8px 0"><div style="display:flex;justify-content:space-between"><b>' + esc(x[0]) + '</b><span class="muted small">' + esc(x[1]) + ' / ' + esc(x[2]) +
          '</span></div><div class="bar t"><i style="width:' + pc + '%"></i></div><div class="muted" style="font-size:11px">' + esc(x[4]) + (x[3] ? " · " + x[3] + " recipes known" : "") + '</div></div>';
      }).join("") + '</div>');
    }
    // talents
    var sp = bn.specializations || {}, groups = sp.specialization_groups || [];
    if (groups.length) {
      var g = groups.filter(function (x) { return x.is_active; })[0] || groups[0], body = "";
      (g.specializations || []).forEach(function (tree) {
        body += '<div class="row"><b>' + esc(nameOf(tree.specialization_name) || nameOf(tree.specialization)) + '</b><span class="muted">' + esc(tree.spent_points || 0) + ' points</span></div>';
        (tree.talents || []).forEach(function (t) {
          body += '<div class="row small"><span>' + esc(nameOf(t.talent) || nameOf((t.spell_tooltip || {}).spell)) + '</span><span class="muted">rank ' + esc(t.talent_rank || "?") + '</span></div>';
        });
      });
      out.push('<div class="card"><h2>Talents <small>Battle.net</small></h2>' + (body || '<span class="muted small">No talents spent yet.</span>') + '</div>');
    }
    // stats
    var st = bn.statistics || {};
    var stats = [["Health", num(st.health)], [nameOf(st.power_type) || "Power", num(st.power)], ["Strength", num(st.strength)], ["Agility", num(st.agility)],
      ["Stamina", num(st.stamina)], ["Intellect", num(st.intellect)], ["Spirit", num(st.spirit)], ["Armor", num(st.armor)]].filter(function (x) { return x[1] != null; });
    if (stats.length) out.push('<div class="card"><h2>Stats <small>Battle.net</small></h2>' + stats.map(function (x) {
      return '<div class="row small"><span class="muted">' + esc(x[0]) + '</span><span>' + Math.round(x[1]).toLocaleString() + '</span></div>'; }).join("") + '</div>');
    // where, pet, quests
    if (a) {
      var loc = a.location || {}, pet = a.pet || {};
      var w = [["Zone", [loc.zone, loc.subzone].filter(Boolean).join(", ")], ["Hearthstone", a.hearth], ["Free bag slots", a.freeBagSlots],
        ["Pet", [pet.name, pet.family, pet.level ? "level " + pet.level : null].filter(Boolean).join(", ")]].filter(function (x) { return x[1] !== "" && x[1] != null; });
      if (w.length) out.push('<div class="card"><h2>Where you are <small>game add-on</small></h2>' + w.map(function (x) {
        return '<div class="row small"><span class="muted">' + esc(x[0]) + '</span><span style="text-align:right">' + esc(x[1]) + '</span></div>'; }).join("") + '</div>');
      var qs = a.quests || [];
      if (qs.length) {
        var done = qs.filter(function (q) { return q.complete; }).length, stuck = qs.filter(function (q) { return (q.minutesWithoutProgress || 0) >= 30; }).length;
        var qb = '<div class="small">' + qs.length + ' in your log · ' + done + ' ready to turn in · ' + stuck + ' with no progress for 30+ min</div>';
        qs.slice().sort(function (x, y) { return (x.complete ? 0 : 1) - (y.complete ? 0 : 1) || (y.minutesWithoutProgress || 0) - (x.minutesWithoutProgress || 0); }).slice(0, 10).forEach(function (q) {
          var prog = (q.objectives || []).filter(function (o) { return !o.done; }).map(function (o) { return o.need ? o.have + "/" + o.need : (o.text || ""); }).join("; ");
          var line, col;
          if (q.complete) { line = "Ready to turn in"; col = "var(--teal)"; }
          else if ((q.minutesWithoutProgress || 0) >= 30) { line = (prog ? prog + " · " : "") + "no progress for " + q.minutesWithoutProgress + " min"; col = "var(--warn)"; }
          else { line = prog || "In progress"; col = "var(--muted)"; }
          qb += '<div class="row small" style="display:block"><b>' + esc(q.title) + '</b><br><span style="color:' + col + '">' + esc(line) + '</span></div>';
        });
        out.push('<div class="card"><h2>Quest log <small>game add-on</small></h2>' + qb + '</div>');
      }
    }
    out.push('<div class="card good small"><h2 class="tip">How live is this?</h2>The game add-on sends its data when you log out, reload or type <code>/waymark sync</code>, ' +
      'as long as Waymark runs on your PC. Battle.net updates a few minutes to about 40 minutes after you log out. WoW doesn\'t let add-ons send data while you play.</div>');
    out.push('<p class="small muted" style="font-size:11px">' + esc(d.attribution) + '</p>');
    view(out.join(""));
    $("refresh").onclick = function () { this.textContent = "Refreshing…"; renderCharacter(key, true); };
  }).catch(function (e) { failed(e); });
}

// ------------------------------------------------------------------ linked PCs
function renderPcs(code) {
  loading();
  api("GET", "/v1/devices").then(function (j) {
    var devs = j.devices || [], out = ['<h1>Link my PC</h1><p class="small muted" style="margin-top:0">Your PC sends the game add-on\'s data (gold, bags, location, quests) here, so you see it anywhere, on Wi-Fi or mobile data.</p>'];
    out.push('<div class="card"><h2>1. On your PC</h2><p class="small">Start <b>Waymark.exe</b> (0.5 or newer), right-click the Waymark pin next to the clock and choose <b>Link to Waymark online</b>.</p></div>');
    out.push('<div class="card"><h2>2. Scan the QR code it shows</h2><button class="btn" id="scanBtn">Scan the QR code</button>' +
      '<p class="small muted">Your phone shows a short code. Check it matches the one on your PC.</p></div>');
    out.push('<div class="card"><h2>Or type a code on the PC</h2>' + (code ?
      '<div class="code">' + esc(code.code) + '</div><p class="small">Type it in Waymark on your PC (Link to Waymark online &gt; Type a code), or in the game: <code>' + esc(code.inGameCommand) + '</code></p>' +
      '<p class="small muted">Works once, for 30 minutes.</p>' : '<button class="ghost" id="codeBtn">Show a link code</button>') + '</div>');
    out.push('<h2 style="margin-top:20px">Linked PCs</h2>');
    if (!devs.length) out.push('<div class="card small muted">No PC linked yet.</div>');
    devs.forEach(function (d) {
      out.push('<div class="card"><div class="row"><b>' + esc(d.name) + '</b><span class="small muted">' + (d.method === "qr" ? "QR code" : "link code") + '</span></div>' +
        '<div class="small muted">Linked ' + esc(ago(d.linkedAt)) + ' · last update ' + esc(ago(d.lastSyncAt)) + '</div>' +
        '<button class="ghost danger" data-unlink="' + esc(d.id) + '" data-name="' + esc(d.name) + '">Unlink this PC</button></div>');
    });
    view(out.join(""));
    $("scanBtn").onclick = startScan;
    if ($("codeBtn")) $("codeBtn").onclick = function () {
      this.disabled = true;
      api("POST", "/v1/link-codes").then(renderPcs).catch(function (e) { failed(e, function () { renderPcs(); }); });
    };
    document.querySelectorAll("[data-unlink]").forEach(function (b) {
      b.onclick = function () {
        if (!confirm("Unlink " + b.dataset.name + "? It stops sending updates. Keep its characters' add-on data?\n\nOK = unlink and delete its data, Cancel = keep the PC linked.")) return;
        api("DELETE", "/v1/devices/" + encodeURIComponent(b.dataset.unlink) + "?delete_data=1").then(function () { renderPcs(); }).catch(function (e) { failed(e); });
      };
    });
  }).catch(function (e) { failed(e); });
}
function renderPair(pid) {
  if (!signedIn()) { store.set("pendingPair", pid); return renderWelcome(); }
  store.set("pendingPair", null);
  loading();
  api("GET", "/v1/pair/" + encodeURIComponent(pid)).then(function (p) {
    if (p.status !== "pending") {
      return view('<h1>This QR code was already used</h1><div class="card small">It is ' + esc(p.status) + '. On your PC, start linking again for a new QR code.</div><a class="btn" href="#/pcs">Back to Link my PC</a>');
    }
    view('<h1>Link this PC?</h1><div class="card"><div class="small muted">PC name</div><div style="font-size:22px;font-weight:700">' + esc(p.deviceName) + '</div>' +
      '<div class="small muted" style="margin-top:10px">Code shown on the PC</div><div class="code">' + esc(p.confirmCode) + '</div>' +
      '<p class="small">Only approve if your PC shows the same code. The PC can then send your game add-on data to your account. It never gets your Battle.net sign-in.</p></div>' +
      '<button class="btn" id="ok">Yes, link this PC</button><button class="ghost" id="no">No, it isn\'t mine</button>');
    $("ok").onclick = function () {
      this.disabled = true;
      api("POST", "/v1/pair/" + encodeURIComponent(pid) + "/approve").then(function () {
        view('<h1>Approved</h1><div class="card good small"><p class="tip"><b>Now confirm on your PC.</b></p><p>Your PC asks "Link this PC to your BattleTag?". Click <b>Yes</b> there. After that it sends updates every time you log out of the game.</p></div><a class="btn" href="#/pcs">Done</a>');
      }).catch(function (e) { failed(e); });
    };
    $("no").onclick = function () { api("POST", "/v1/pair/" + encodeURIComponent(pid) + "/deny").catch(function () {}).then(function () { location.hash = "#/pcs"; }); };
  }).catch(function (e) { failed(e); });
}

// QR scanner (jsQR). The camera is only used while this screen is open.
var scanStream = null, scanTimer = null;
function startScan() {
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) return alert("This browser can't use the camera here. Use your phone's camera app to scan the QR code instead.");
  navigator.mediaDevices.getUserMedia({video: {facingMode: "environment"}}).then(function (s) {
    scanStream = s; $("scan").hidden = false; var v = $("video"); v.srcObject = s; v.play();
    var cv = $("cv"), ctx = cv.getContext("2d", {willReadFrequently: true});
    scanTimer = setInterval(function () {
      if (v.readyState < 2) return;
      cv.width = v.videoWidth; cv.height = v.videoHeight; ctx.drawImage(v, 0, 0);
      var img = ctx.getImageData(0, 0, cv.width, cv.height), hit = window.jsQR && jsQR(img.data, img.width, img.height, {inversionAttempts: "dontInvert"});
      if (hit && hit.data) {
        var m = /\/pair\/([A-Za-z0-9_-]+)/.exec(hit.data);
        stopScan();
        if (m) { location.hash = "#/pair/" + m[1]; }
        else alert("That QR code isn't a Waymark link code. In Waymark on your PC choose Link to Waymark online, then scan the code it shows.");
      }
    }, 250);
  }).catch(function () { alert("Waymark needs the camera to scan the QR code. Allow it in your phone settings, or type a link code instead."); });
}
function stopScan() {
  clearInterval(scanTimer); scanTimer = null;
  if (scanStream) scanStream.getTracks().forEach(function (t) { t.stop(); });
  scanStream = null; $("scan").hidden = true;
}

// ------------------------------------------------------------------ account
function renderAccount() {
  loading();
  api("GET", "/v1/me").then(function (me) {
    view('<h1>My account</h1><div class="card"><div class="row"><span class="muted">BattleTag</span><b>' + esc(me.battletag) + '</b></div>' +
      '<div class="row"><span class="muted">Region</span><span>' + esc(me.region) + '</span></div><div class="row"><span class="muted">Linked PCs</span><span>' + esc(me.linkedPCs) +
      '</span></div><div class="row"><span class="muted">With Waymark since</span><span>' + esc(new Date(me.createdAt * 1000).toLocaleDateString()) + '</span></div></div>' +
      '<div class="card small"><h2>Your data</h2><p>Waymark keeps your BattleTag, your characters from Battle.net (never longer than 30 days) and what your PC sends from the game add-on. ' +
      'Stored on one server in the European Union. <a href="/privacy" style="color:var(--amber)">Privacy notice</a></p>' +
      '<button class="ghost" id="export">See all my data</button><div id="exportOut"></div></div>' +
      '<button class="ghost bnet" id="switch">' + BNET + '<span>Use a different Battle.net account</span></button>' +
      '<button class="ghost" id="signout">Sign out on this phone</button>' +
      '<button class="ghost danger" id="delete">Delete my Waymark account and all data</button>');
    $("export").onclick = function () {
      api("GET", "/v1/me/export").then(function (j) {
        var txt = JSON.stringify(j, null, 2);
        $("exportOut").innerHTML = '<pre>' + esc(txt) + '</pre><button class="ghost" id="copy">Copy</button>';
        $("copy").onclick = function () { navigator.clipboard && navigator.clipboard.writeText(txt); this.textContent = "Copied"; };
      }).catch(function (e) { failed(e); });
    };
    $("signout").onclick = function () { api("POST", "/v1/auth/signout").catch(function () {}).then(function () { store.set("token", null); tellApp(false); location.hash = "#/"; route(); }); };
    $("switch").onclick = function () { api("POST", "/v1/auth/signout").catch(function () {}).then(function () { store.set("token", null); signIn(true); }); };
    $("delete").onclick = function () {
      if (!confirm("Delete your Waymark account? This removes everything Waymark stores about you, unlinks your PCs and signs you out. It can't be undone.")) return;
      api("DELETE", "/v1/me").then(function () { store.set("token", null); tellApp(false); view('<h1>Deleted</h1><div class="card small">Your Waymark account and all its data are gone.</div><a class="btn" href="#/">OK</a>'); })
        .catch(function (e) { failed(e); });
    };
  }).catch(function (e) { failed(e); });
}
function renderAbout() {
  var v = NATIVE && NATIVE.version ? " Android app " + esc(NATIVE.version()) + "." : "";
  view('<h1>About Waymark</h1><div class="card small"><p>Waymark towards Forever is a free, open-source companion for World of Warcraft: Forever, the MMORPG.' + v + '</p>' +
    '<p>Unofficial. Not affiliated with or endorsed by Blizzard Entertainment. World of Warcraft and Battle.net are trademarks of Blizzard Entertainment, Inc.</p>' +
    '<p>QR scanning uses jsQR (Apache 2.0 licence).</p></div><button class="btn" data-go="discord">Join our Discord</button>');
}

// ------------------------------------------------------------------ routing and menu
function route() {
  var h = location.hash || "#/", m;
  $("backBtn").classList.toggle("hide", h === "#/" || h === "#" || h === "");
  if ((m = /^#\/pair\/([A-Za-z0-9_-]+)/.exec(h))) return renderPair(m[1]);
  if (h === "#/about") return renderAbout();
  if (!signedIn()) return renderWelcome();
  if ((m = /^#\/c\/(.+)$/.exec(h))) return renderCharacter(decodeURIComponent(m[1]));
  if (h === "#/pcs") return renderPcs();
  if (h === "#/account") return renderAccount();
  return renderChars();
}
function menu(open) { $("menu").classList.toggle("open", open); $("scrim").classList.toggle("open", open); }
document.addEventListener("click", function (ev) {
  var t = ev.target.closest ? ev.target.closest("[data-go]") : null;
  if (!t) return;
  ev.preventDefault(); menu(false);
  var g = t.getAttribute("data-go");
  if (g === "discord") return NATIVE && NATIVE.openOutside ? NATIVE.openOutside(DISCORD) : window.open(DISCORD, "_blank", "noopener");
  if (g === "home-pc") return NATIVE && NATIVE.usePc && NATIVE.usePc();
  if (location.hash === g) route(); else location.hash = g;
});
$("menuBtn").onclick = function () { menu(true); };
$("scrim").onclick = function () { menu(false); };
$("backBtn").onclick = function () { history.length > 1 ? history.back() : (location.hash = "#/"); };
$("scanCancel").onclick = stopScan;
$("menuPc").hidden = !(NATIVE && NATIVE.usePc);
window.addEventListener("hashchange", function () { stopScan(); route(); });

(function boot() {
  var q = new URLSearchParams(location.search);
  if (q.get("ticket") || q.get("error")) history.replaceState(null, "", location.pathname + location.hash);
  if (q.get("ticket")) return finishSignIn(q.get("ticket"));
  if (q.get("error")) return renderWelcome(q.get("error") === "access_denied" ? "Sign-in was cancelled." : "Battle.net sign-in didn't work. Try again.");
  tellApp(signedIn());
  route();
})();
