// Shared bits for the app's own screens: header menu (top right), back arrow (top left).
var DISCORD = "https://discord.gg/py6z6jarvB";
var App = window.WaymarkApp || {   // lets the pages open in a desktop browser for testing
  connect: function (u) { localStorage.pc = u; return ""; }, saved: function () { return localStorage.pc || ""; },
  forget: function () { delete localStorage.pc; }, retry: function () { location.reload(); },
  openOutside: function (u) { window.open(u); }, version: function () { return "dev"; },
  server: function () { return localStorage.server || ""; },
  useOnline: function (u) { if (u) localStorage.server = u; return localStorage.server ? "" : "Type the Waymark server address first."; },
  usePc: function () { location.href = "start.html#connect"; },
  offline: function () { return localStorage.offline || ""; }, alerts: function () { return localStorage.alerts || "[]"; },
  pendingPlan: function () { return localStorage.planOps || "[]"; },
  addPlanOp: function (j) { var o = JSON.parse(localStorage.planOps || "[]"); o.push(JSON.parse(j)); localStorage.planOps = JSON.stringify(o); return true; },
  notificationsAllowed: function () { return true; }, askNotifications: function () {}
};
function $(id) { return document.getElementById(id); }
function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]; }); }
function hostOf(u) { try { return new URL(u).host; } catch (e) { return u; } }
function menu(open) { $("menu").classList.toggle("open", open); $("scrim").classList.toggle("open", open); }
function go(where) {
  menu(false);
  if (where === "discord") return App.openOutside(DISCORD);
  if (where === "pc") return App.usePc();
  if (where === "online" && App.server()) return App.useOnline("");
  if (where === "plan" || where === "book") { location.href = where + ".html"; return; }
  location.href = "start.html#" + where;
}
document.addEventListener("DOMContentLoaded", function () {
  $("menuBtn").onclick = function () { menu(true); };
  $("scrim").onclick = function () { menu(false); };
  var back = $("backBtn");
  back.onclick = function () { history.length > 1 ? history.back() : App.retry(); };
  document.querySelectorAll("[data-version]").forEach(function (e) { e.textContent = App.version(); });
});

// The PC's last bundle (plan, poetry book, alerts), kept on the phone for when it's away from home.
function offlineBundle() { try { return JSON.parse((App.offline && App.offline()) || "null"); } catch (e) { return null; } }
function ago(t) {
  var m = Math.round((Date.now() / 1000 - t) / 60);
  if (m < 2) return "just now"; if (m < 60) return m + " min ago";
  var h = Math.round(m / 60); if (h < 36) return h + " h ago"; return Math.round(h / 24) + " days ago";
}
function when(t) {
  var d = new Date(t * 1000), now = new Date(), tm = d.toLocaleTimeString([], {hour: "2-digit", minute: "2-digit"});
  var days = Math.round((new Date(d.toDateString()) - new Date(now.toDateString())) / 86400000);
  if (days === 0) return "today " + tm; if (days === 1) return "tomorrow " + tm;
  return d.toLocaleDateString([], {weekday: "short", day: "numeric", month: "short"}) + " " + tm;
}
