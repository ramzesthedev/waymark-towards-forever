"""Pages that exist only with WAYMARK_FAKE_BLIZZARD=1: a fake Battle.net login and a
'pretend phone' page, so the whole flow can be tried on one PC without keys."""
import html
import urllib.parse

from fastapi.responses import HTMLResponse

STYLE = ("body{font-family:system-ui;background:#0B1120;color:#E9EDF7;max-width:480px;margin:0 auto;padding:16px}"
         "button,a.b{display:block;width:100%;min-height:44px;margin:8px 0;border:0;border-radius:12px;"
         "background:#F2A93B;color:#1A1205;font-weight:600;font-size:15px;text-align:center;text-decoration:none;line-height:44px}"
         ".card{background:#151D33;border:1px solid #24304F;border-radius:14px;padding:14px;margin:12px 0}"
         "input{box-sizing:border-box;width:100%;min-height:40px;border-radius:10px;border:1px solid #33406A;background:#0E1528;color:#E9EDF7;padding:0 10px}"
         "pre{white-space:pre-wrap;font-size:12px;color:#A3AECB}code{color:#F2A93B}"
         "button.bnet{display:flex;align-items:center;justify-content:center;gap:10px;background:#0074E0;color:#fff}"
         "button.bnet svg{width:22px;height:22px}")

# Official Battle.net logo glyph (Simple Icons "battledotnet"), shape unchanged.
BNET_LOGO = ('<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="'
             + "M18.94 8.296C15.9 6.892 11.534 6 7.426 6.332c.206-1.36.714-2.308 1.548-2.508 1.148-.275 2.4.48 3.594 1.854.782.102 1.71.28 2.355.429C12.747 2.013 9.828-.282 7.607.565c-1.688.644-2.553 2.97-2.448 6.094-2.2.468-3.915 1.3-5.013 2.495-.056.065-.181.227-.137.305.034.058.146-.008.194-.04 1.274-.89 2.904-1.373 5.027-1.676.303 3.333 1.713 7.56 4.055 10.952-1.28.502-2.356.536-2.946-.087-.812-.856-.784-2.318-.19-4.04a26.764 26.764 0 0 1-.807-2.254c-2.459 3.934-2.986 7.61-1.143 9.11 1.402 1.14 3.847.725 6.502-.926 1.505 1.672 3.083 2.74 4.667 3.094.084.015.287.043.332-.034.034-.06-.08-.124-.131-.149-1.408-.657-2.64-1.828-3.964-3.515 2.735-1.929 5.691-5.263 7.457-8.988 1.076.86 1.64 1.773 1.398 2.595-.336 1.131-1.615 1.84-3.403 2.185a27.697 27.697 0 0 1-1.548 1.826c4.634.16 8.08-1.22 8.458-3.565.286-1.786-1.295-3.696-4.053-5.17.696-2.139.832-4.04.346-5.588-.029-.08-.106-.27-.196-.27-.068 0-.067.13-.063.187.135 1.547-.263 3.2-1.062 5.19zm-8.533 9.869c-1.96-3.145-3.09-6.849-3.082-10.594 3.702-.124 7.474.748 10.714 2.627-1.743 3.269-4.385 6.1-7.633 7.966h.001z" + '"/></svg>')


def register_dev_pages(app, s):
    phone_url = s.public_url + "/dev/phone"
    if phone_url not in s.app_redirects:
        s.app_redirects.append(phone_url)

    @app.get("/dev/fake-battlenet", response_class=HTMLResponse)
    def fake_battlenet(redirect_uri: str, state: str):
        if not redirect_uri.startswith(s.public_url):
            return HTMLResponse("bad redirect", 400)
        ok = redirect_uri + "?" + urllib.parse.urlencode({"code": "fake-code", "state": state})
        no = redirect_uri + "?" + urllib.parse.urlencode({"error": "access_denied", "state": state})
        return (f"<style>{STYLE}</style><h2>Fake Battle.net (local test)</h2>"
                f"<p>On the real server this is Blizzard's own login page.</p>"
                f"<a class=b href='{html.escape(ok)}'>Log in as Andrei#2148</a>"
                f"<a class=b style='background:#33406A;color:#E9EDF7' href='{html.escape(no)}'>Cancel</a>")

    @app.get("/dev/phone", response_class=HTMLResponse)
    def phone():
        return PHONE.replace("__STYLE__", STYLE).replace("__REDIRECT__", phone_url).replace("__BNET__", BNET_LOGO)


PHONE = """<!doctype html><meta name=viewport content='width=device-width'><title>Waymark pretend phone</title>
<style>__STYLE__</style>
<h2>Waymark pretend phone (local test)</h2>
<div id=out></div>
<script>
const R = "__REDIRECT__";
const $ = (h) => document.getElementById('out').innerHTML = h;
const b64 = (buf) => btoa(String.fromCharCode(...new Uint8Array(buf))).replace(/\\+/g,'-').replace(/\\//g,'_').replace(/=+$/,'');
async function api(path, opts={}) {
  opts.headers = Object.assign({'Content-Type':'application/json'}, opts.headers||{});
  const t = localStorage.wmSession; if (t) opts.headers.Authorization = 'Bearer ' + t;
  const r = await fetch(path, opts); const j = await r.json().catch(()=>({}));
  if (!r.ok) throw new Error(j.error || r.status); return j;
}
async function signIn(sw) {
  const v = b64(crypto.getRandomValues(new Uint8Array(32)));
  sessionStorage.wmVerifier = v;
  const c = b64(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(v)));
  location = '/v1/auth/battlenet/start?' + new URLSearchParams({app_redirect: R, code_challenge: c, region: 'eu', switch: sw?1:0});
}
function charList(list) {
  return list.map(c => `<div class=card><b>${c.name}</b> level ${c.level ?? '?'} ${c.className ?? ''}<br><small>from ${c.sources.join(' + ')}</small></div>`).join('');
}
async function confirmScreen(j) {
  $(`<div class=card><h3>Is this the right account?</h3><p><b>${j.account.battletag}</b> (${j.account.region})</p>${charList(j.characters)}
     <button onclick="home()">Yes, that's me</button>
     <button style="background:#33406A;color:#E9EDF7" onclick="wrong(${j.newAccount})">No, use a different account</button></div>`);
}
async function wrong(isNew) {
  if (isNew) await api('/v1/me', {method:'DELETE'}); else await api('/v1/auth/signout', {method:'POST'});
  localStorage.removeItem('wmSession'); signIn(true);
}
async function home() {
  try {
    const me = await api('/v1/me'); const ch = await api('/v1/characters'); const dv = await api('/v1/devices');
    $(`<div class=card>Signed in as <b>${me.battletag}</b> · ${me.region}</div>${charList(ch.characters)}
      <div class=card><b>Link my PC</b><button onclick="code()">Get a link code</button><div id=code></div>
      <p>Or paste the pairing address from the PC (what the QR code holds):</p><input id=pair placeholder="http://.../pair/...">
      <button onclick="pair()">Scan QR (pretend)</button><div id=pairout></div></div>
      <div class=card><b>Linked PCs:</b> ${dv.devices.map(d=>d.name+' ('+d.method+')').join(', ') || 'none'}</div>
      <button onclick="exp()">Download my data</button><button style="background:#F08C72" onclick="del()">Delete my data</button>
      <button style="background:#33406A;color:#E9EDF7" onclick="out()">Sign out</button><pre id=pre></pre>
      <p><small>${ch.attribution}</small></p>`);
  } catch (e) { localStorage.removeItem('wmSession'); start(); }
}
async function code() { const j = await api('/v1/link-codes', {method:'POST'});
  document.getElementById('code').innerHTML = `<p>In game type: <code>${j.inGameCommand}</code><br>Valid 30 minutes.</p>`; }
async function pair() {
  const id = document.getElementById('pair').value.trim().split('/pair/')[1];
  const p = await api('/v1/pair/' + id);
  document.getElementById('pairout').innerHTML = `<p>Link <b>${p.deviceName}</b>? Your PC shows code <b>${p.confirmCode}</b>.</p>
     <button onclick="approve('${id}')">Yes, link this PC</button>`;
}
async function approve(id) { await api('/v1/pair/'+id+'/approve', {method:'POST'}); document.getElementById('pairout').innerHTML = '<p>Approved. Confirm on the PC.</p>'; }
async function exp() { document.getElementById('pre').textContent = JSON.stringify(await api('/v1/me/export'), null, 2); }
async function del() { await api('/v1/me', {method:'DELETE'}); localStorage.removeItem('wmSession'); start(); }
async function out() { await api('/v1/auth/signout', {method:'POST'}); localStorage.removeItem('wmSession'); start(); }
function start() { $(`<button class="bnet" onclick="signIn(false)">__BNET__Sign in with Battle.net</button>`); }
(async () => {
  const q = new URLSearchParams(location.search);
  if (q.get('ticket')) {
    history.replaceState(null, '', R);
    try {
      const j = await api('/v1/auth/session', {method:'POST', body: JSON.stringify({ticket: q.get('ticket'), codeVerifier: sessionStorage.wmVerifier})});
      localStorage.wmSession = j.sessionToken; return confirmScreen(j);
    } catch (e) { return $('<p>Sign-in failed: ' + e.message + '</p>'); }
  }
  if (q.get('error')) { $('<p>Sign-in cancelled.</p>'); return; }
  localStorage.wmSession ? home() : start();
})();
</script>"""
