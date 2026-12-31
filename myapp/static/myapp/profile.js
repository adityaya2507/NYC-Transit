// The profile page: everything personal in one place.
//   Saved places, commute, recent trips, lines you use most and preferences live on this
//   device (places.js). Lines and stations you save, and push alerts, live in your account.

import { bullet, el, icon, longName, statusWord } from "./components.js";
import { severity } from "./geo.js";
import { getLang, t, tn } from "./i18n.js";
import { getJSON, initShell, markReady, toast } from "./shell.js";
import { searchStations } from "./stations.js";
import { clearCommute, commuteDirection, loadCommute, missingCommuteStations } from "./trip.js";
import { favoriteRoutes, isPending, loadFavorites, onFavoritesChange, savedStations, stationPending, toggleFavorite, toggleStation } from "./favorites.js";
import { currentUserId, deleteFirebaseUser, getIdToken, signIn, signOut } from "./auth.js";
import { disablePush, enablePush, pushSupport, unsubscribeLocalPush } from "./push.js";
import { clearLocalData, deleteConfirmedAccount } from "./account-delete.js";
import "./i18n-nav.js"; // College and other newer wording
import { nyDateTimeText } from "./ny-time.js";
import { openFeedback } from "./feedback.js";
import { resetSettings } from "./a11y.js";
import { navSettings, resetNavSettings, saveNavSettings } from "./nav-settings.js";
import {
  PLACE_KINDS, clearHistory, frequentLines, getPlaces, getPrefs, planUrl, recentTrips, removePlace, setPlace, setPrefs,
} from "./places.js";

const $ = (id) => document.getElementById(id);
const NOTIFY_KEY = "nyc-transit-notify";
const GEOCODE_DELAY_MS = 350;
const MAX_HISTORY = 8;

let user = null;
let authReady = false;
let stations = [];
let statuses = {};
let editing = null; // "home" | "work" | "other"
let geoTimer = null;
let commuteFlipped = false;

const notifyOn = () => { try { return localStorage.getItem(NOTIFY_KEY) === "1"; } catch (_) { return false; } };
const setNotify = (on) => { try { localStorage.setItem(NOTIFY_KEY, on ? "1" : "0"); } catch (_) {} };

function setSwitch(button, on) {
  button.setAttribute("aria-checked", String(on));
  button.classList.toggle("on", on);
}

// ---------- account ----------

function renderAccount() {
  $("profile-sign-in").hidden = !authReady || Boolean(user);
  $("profile-sign-out").hidden = !user;
  $("profile-title").textContent = user ? user.name : t("profile.title");
  $("profile-sub").textContent = user ? t("profile.signedIn") : t(authReady ? "profile.signedOut" : "profile.deviceOnly");
  const avatar = $("profile-avatar");
  if (user?.photo) { avatar.style.backgroundImage = `url("${encodeURI(user.photo)}")`; avatar.replaceChildren(); }
  else if (user) { avatar.style.backgroundImage = ""; avatar.replaceChildren(el("span", "profile-initial", user.name.charAt(0).toUpperCase())); }
}

// ---------- saved places ----------

function placeRow(kind, place, index = -1) {
  const row = el("div", "place-row");
  const iconName = { home: "house", work: "briefcase", college: "college" }[kind] || "star";
  const label = kind === "other" ? (place.label || place.name) : t(`places.${kind}`);
  const text = el("div", "place-text");
  text.append(el("strong", null, label), el("span", "meta", place ? place.name : t("profile.notSet")));
  const badge = el("span", "place-icon");
  badge.append(icon(iconName));
  row.append(badge, text);
  const actions = el("div", "place-actions");
  if (place) {
    const go = el("a", "btn small primary", t("profile.go"));
    go.href = planUrl(null, place);
    const remove = el("button", "text-btn", t("remove"));
    remove.type = "button";
    remove.setAttribute("aria-label", t("profile.removePlace", { name: label }));
    remove.addEventListener("click", () => { removePlace(kind, index); renderPlaces(); });
    actions.append(go);
    if (kind !== "other") {
      const change = el("button", "text-btn", t("profile.change"));
      change.type = "button";
      change.addEventListener("click", () => openPlaceForm(kind));
      actions.append(change);
    }
    actions.append(remove);
  } else {
    const set = el("button", "btn small", t("profile.set"));
    set.type = "button";
    set.addEventListener("click", () => openPlaceForm(kind));
    actions.append(set);
  }
  row.append(actions);
  return row;
}

function renderPlaces() {
  const places = getPlaces();
  const rows = [placeRow("home", places.home), placeRow("work", places.work), placeRow("college", places.college), ...places.other.map((p, i) => placeRow("other", p, i))];
  const add = el("button", "text-btn add-place");
  add.type = "button";
  add.append(icon("plus"), el("span", null, t("profile.addPlace")));
  add.addEventListener("click", () => openPlaceForm("other"));
  $("places-list").replaceChildren(...rows, add);
}

function openPlaceForm(kind) {
  editing = kind;
  const form = $("place-form");
  form.hidden = false;
  $("place-label").hidden = kind !== "other";
  $("place-label").value = "";
  $("place-form-label").textContent = t(kind === "other" ? "profile.newPlace" : "profile.setPlace", { place: t(`places.${kind}`) });
  $("place-query").value = "";
  $("place-results").replaceChildren();
  $("place-query").focus({ preventScroll: true });
  const reduced = globalThis.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches;
  form.scrollIntoView?.({ block: "end", behavior: reduced ? "auto" : "smooth" });
}

function closePlaceForm() {
  editing = null;
  $("place-form").hidden = true;
}

function pick(place) {
  if (!editing) return;
  const label = $("place-label").value.trim();
  setPlace(PLACE_KINDS.includes(editing) ? editing : "other", place, label);
  toast(t("profile.placeSaved", { place: place.name }));
  closePlaceForm();
  renderPlaces();
}

function resultButton(label, sub, lines, onPick) {
  const button = el("button", "station-result");
  button.type = "button";
  const text = el("span");
  text.append(el("strong", null, label));
  if (sub) text.append(el("span", "meta", sub));
  button.append(text);
  if (lines) { const box = el("span", "station-lines"); lines.forEach((r) => box.append(bullet(r))); button.append(box); }
  button.addEventListener("click", onPick);
  return button;
}

function renderPlaceSearch() {
  const query = $("place-query").value.trim();
  const found = query ? searchStations(stations, query).slice(0, 6) : [];
  $("place-results").replaceChildren(...found.map((s) => resultButton(s.name, s.borough, s.lines, () => pick({ id: s.id, name: s.name }))));
  clearTimeout(geoTimer);
  if (query.length < 3) return;
  geoTimer = setTimeout(async () => {
    let places = [];
    try { places = (await getJSON(`/api/geocode/?q=${encodeURIComponent(query)}`, { timeout: 8000, retries: 0 })).results || []; } catch (_) { return; }
    if ($("place-query").value.trim() !== query) return;
    $("place-results").append(...places.slice(0, 4).map((p) => resultButton(p.name, p.label, null, () => pick({ lat: p.lat, lon: p.lon, name: p.name }))));
  }, GEOCODE_DELAY_MS);
}

// ---------- commute ----------

function renderCommute() {
  const saved = loadCommute();
  const way = saved ? commuteDirection(saved, new Date(), commuteFlipped) : null;
  const body = $("commute-card-body");
  if (!way) {
    commuteFlipped = false;
    const link = el("a", "btn small", t("home.setCommute"));
    link.href = "/plan/";
    body.replaceChildren(el("p", "meta", t("home.commuteHint")), link);
    return;
  }
  const route = el("p", "commute-line");
  route.append(
    el("span", "meta", `${t(way.back ? "commute.back" : "commute.out")}: `),
    el("strong", null, way.from.name), icon("arrow-right"), el("strong", null, way.to.name),
  );
  const remove = el("button", "text-btn", t("remove"));
  remove.type = "button";
  remove.addEventListener("click", () => { clearCommute(); commuteFlipped = false; renderCommute(); });
  const missing = missingCommuteStations(saved, stations);
  const actions = el("div", "place-actions");
  if (missing.length) {
    const setLink = el("a", "btn small", t("home.setCommute"));
    setLink.href = "/plan/";
    actions.append(setLink, remove);
    body.replaceChildren(
      route,
      el("p", "meta", t("commute.missingStation", { stations: missing.map((m) => m.name).join(", ") })),
      actions,
    );
    return;
  }
  const open = el("a", "btn small primary", t("profile.go"));
  open.href = planUrl(way.from, way.to);
  const flip = el("button", "btn small", t("commute.otherWay"));
  flip.type = "button";
  flip.addEventListener("click", () => { commuteFlipped = !commuteFlipped; renderCommute(); });
  actions.append(open, flip, remove);
  body.replaceChildren(route, el("p", "meta", t("profile.commuteHint")), actions);
}

// ---------- lines ----------

function lineChip(route, note) {
  const status = statuses[route]?.status;
  const a = el("a", `line-row ${severity(status)}`);
  a.href = `/lines/${encodeURIComponent(route)}/`;
  const text = el("span", "line-row-text");
  text.append(el("span", "line-row-status", statusWord(status)));
  if (note) text.append(el("span", "line-row-note", note));
  a.append(bullet(route), text);
  a.setAttribute("aria-label", `${longName(route)}: ${statusWord(status)}${note ? `, ${note}` : ""}`);
  return a;
}

function renderLines() {
  const body = $("lines-card-body");
  const saved = user ? favoriteRoutes() : [];
  const used = frequentLines(6).filter((l) => !saved.includes(l.route));
  const parts = [];
  if (saved.length) {
    parts.push(el("h3", "sub-title", t("profile.savedLines")));
    const box = el("div", "mine-list");
    saved.forEach((r) => {
      const wrap = el("div", "line-saved");
      const remove = el("button", "icon-btn small");
      remove.type = "button";
      remove.disabled = isPending(r);
      remove.setAttribute("aria-label", t("profile.unsaveLine", { name: longName(r) }));
      remove.append(icon("x"));
      remove.addEventListener("click", () => toggleFavorite(r).catch((err) => toast(err.message)));
      wrap.append(lineChip(r), remove);
      box.append(wrap);
    });
    parts.push(box);
  }
  if (used.length) {
    parts.push(el("h3", "sub-title", t("profile.usedLines")));
    const box = el("div", "mine-list");
    used.forEach((l) => box.append(lineChip(l.route, tn("profile.rides", l.uses))));
    parts.push(box);
  }
  if (!parts.length) parts.push(el("p", "meta", t(user ? "profile.noLines" : "profile.linesSignedOut")));
  body.replaceChildren(...parts);
}

function renderStations() {
  const body = $("stations-card-body");
  if (!user) { body.replaceChildren(el("p", "meta", t("profile.stationsSignedOut"))); return; }
  const list = savedStations();
  if (!list.length) {
    const link = el("a", "btn small", t("profile.findStation"));
    link.href = "/stations/";
    body.replaceChildren(el("p", "meta", t("stationsEmpty")), link);
    return;
  }
  const byId = new Map(stations.map((s) => [s.id, s]));
  body.replaceChildren(...list.map((f) => {
    const s = byId.get(f.station_id);
    const row = el("div", "place-row");
    const text = el("a", "place-text");
    text.href = `/station/${encodeURIComponent(f.station_id || "")}/`;
    text.append(el("strong", null, s?.name || f.name));
    if (s) { const lines = el("span", "station-lines"); s.lines.forEach((r) => lines.append(bullet(r))); text.append(lines); }
    const remove = el("button", "text-btn", t("remove"));
    remove.type = "button";
    remove.disabled = stationPending(f.station_id || f.id);
    remove.setAttribute("aria-label", t("removeStation", { name: f.name }));
    remove.addEventListener("click", () => toggleStation(f.station_id, f.id).catch((err) => toast(err.message)));
    const actions = el("div", "place-actions");
    actions.append(remove);
    row.append(text, actions);
    return row;
  }));
}

// ---------- history ----------

function renderHistory() {
  const trips = recentTrips().slice(0, MAX_HISTORY);
  $("history-clear").hidden = !trips.length;
  const body = $("history-card-body");
  if (!trips.length) { body.replaceChildren(el("p", "meta", t("profile.noHistory"))); return; }
  const lang = document.documentElement.lang || "en";
  const fmtOpts = { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" };
  body.replaceChildren(...trips.map((trip) => {
    const a = el("a", "hub-recent-trip");
    a.href = planUrl(trip.from, trip.to);
    const text = el("span");
    const when = nyDateTimeText(trip.at, lang, fmtOpts);
    text.append(el("strong", null, trip.to.name),
      el("span", "meta", `${t("places.fromPlace", { place: trip.from ? trip.from.name : t("trip.myLocation") })} · ${when}${trip.count > 1 ? ` · ${tn("profile.times", trip.count)}` : ""}`));
    a.append(icon("history"), text, icon("chevron-right"));
    return a;
  }));
}

// ---------- alerts and preferences ----------

async function renderPush() {
  const button = $("push-toggle");
  setSwitch(button, notifyOn());
  const support = await pushSupport().catch(() => "unsupported");
  const state = !user ? "profile.pushSignIn" : support === "ok" ? (notifyOn() ? "profile.pushOn" : "profile.pushOff")
    : support === "ios-install" ? "toast.iosInstall" : support === "off" ? "profile.pushServerOff" : "profile.pushUnsupported";
  $("push-state").textContent = t(state);
  button.disabled = !user || support !== "ok";
}

async function togglePush() {
  const button = $("push-toggle");
  button.disabled = true;
  try {
    if (notifyOn()) {
      await disablePush().catch(() => {});
      setNotify(false);
      toast(t("toast.notifyOff"));
    } else {
      try {
        await enablePush(getLang());
        setNotify(true);
        toast(t("toast.pushOn"));
      } catch (err) {
        toast(err.name === "NotAllowedError" ? t("toast.notifyBlocked") : t("toast.pushFailed", { error: err.message }));
      }
    }
  } finally {
    renderPush();
  }
}

function renderPrefs() {
  setSwitch($("pref-step-free"), Boolean(getPrefs().stepFree || navSettings().stepFree));
}

// ---------- start ----------

function renderAll() {
  renderAccount();
  renderPlaces();
  renderCommute();
  renderLines();
  renderStations();
  renderHistory();
  renderPrefs();
  renderPush();
}

$("place-query").addEventListener("input", renderPlaceSearch);
$("place-cancel").addEventListener("click", closePlaceForm);
$("place-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const first = $("place-results").querySelector("button");
  if (first) first.click();
});
$("history-clear").addEventListener("click", () => { clearHistory(); renderHistory(); renderLines(); toast(t("profile.historyCleared")); });
$("pref-step-free").addEventListener("click", () => {
  const next = !(getPrefs().stepFree || navSettings().stepFree);
  setPrefs({ stepFree: next });
  saveNavSettings({ stepFree: next });
  renderPrefs();
});
$("push-toggle").addEventListener("click", togglePush);
$("profile-sign-in").addEventListener("click", () => signIn().catch((err) => toast(err.message)));
$("profile-sign-out").addEventListener("click", async () => { if (notifyOn()) { await disablePush().catch(() => {}); setNotify(false); } signOut(); });
$("profile-report").addEventListener("click", () => openFeedback());
$("data-clear").addEventListener("click", () => {
  if (!window.confirm(t("profile.clearConfirm"))) return;
  clearHistory();
  for (const kind of PLACE_KINDS) removePlace(kind);
  getPlaces().other.forEach(() => removePlace("other", 0));
  clearCommute();
  setPrefs({ stepFree: false });
  resetNavSettings();
  resetSettings();
  renderAll();
  toast(t("profile.cleared"));
});
// What our server keeps about a signed-in user: download it, or delete it (GET / DELETE /api/me/).
async function accountRequest(method) {
  const token = await getIdToken();
  if (!token) throw new Error(t("signIn"));
  const res = await fetch("/api/me/", { method, headers: { Authorization: `Bearer ${token}` } });
  if (!res.ok && res.status !== 204) {
    const err = new Error((await res.json().catch(() => ({}))).error || `HTTP ${res.status}`);
    err.status = res.status;
    throw err;
  }
  return res;
}
$("data-download").addEventListener("click", async () => {
  try {
    const blob = await (await accountRequest("GET")).blob();
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "nyc-transit-hub-my-data.json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 10000);
  } catch (err) { toast(t("profile.dataFailed", { error: err.message })); }
});
$("data-delete").addEventListener("click", async () => {
  if (!window.confirm(t("profile.deleteConfirm"))) return;
  // Server first, device second (account-delete.js): a rejected deletion --
  // e.g. the sign-in is too old -- leaves the account, the alert subscription
  // and the toggle untouched, and cleanup makes no authenticated call that
  // could recreate the deleted record.
  const confirmedIdentity = currentUserId();
  // The whole flow (cleanup stages, identity binding, final sign-out)
  // lives in account-delete.js so it is tested at this boundary.
  const result = await deleteConfirmedAccount({
    confirmedIdentity,
    currentIdentity: currentUserId,
    deleteServerAccount: () => accountRequest("DELETE"),
    deleteFirebaseUser,
    unsubscribeLocalPush,
    clearLocalData,
    signOut,
  });
  if (result.outcome === "deleted") {
    toast(t(result.messageKey));
    renderAll();
  } else if (result.outcome === "needs-sign-in") {
    renderPush();
    if (window.confirm(t("profile.deleteNeedsSignIn"))) {
      try {
        await signIn();
        toast(t("profile.deleteSignInAgain")); // no auto-retry: deleting needs a fresh confirmation
      } catch (err) { toast(t("profile.dataFailed", { error: err.message })); }
    }
  } else if (result.outcome === "identity-changed") {
    renderPush();
    toast(t("profile.deleteSignInAgain")); // nothing was deleted; confirm again as this account
  } else {
    renderPush();
    toast(t("profile.dataFailed", { error: result.error.message }));
  }
});
window.addEventListener("places-change", () => { renderPlaces(); renderHistory(); });
onFavoritesChange(() => { renderLines(); renderStations(); });

initShell({
  onLanguage: renderAll,
  onUser: async (u) => {
    authReady = true;
    user = u;
    renderAccount();
    $("account-data").hidden = !u;
    try { await loadFavorites(Boolean(u)); } catch (err) { toast(t("toast.loadSavedFailed", { error: err.message })); }
    renderLines();
    renderStations();
    renderPush();
  },
});
renderAll();
if (window.location.hash === "#places") setTimeout(() => $("places").scrollIntoView({ block: "start" }), 50);

Promise.allSettled([
  getJSON("/api/stations/", { timeout: 20000 }).then((d) => { stations = d.stations || []; }),
  getJSON("/api/status/").then((d) => { statuses = d.routes || {}; }),
]).then(() => { renderCommute(); renderLines(); renderStations(); markReady(); });
setTimeout(markReady, 15000);
