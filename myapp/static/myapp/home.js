// The home page: a hub for the trip you're about to take.
//   * "Where to?": stations, addresses and landmarks; leaves from your location by default.
//   * The subway right now: how many lines are running well, which aren't (/api/status/).
//   * Your commute, stations near you and your saved stations, with live departures.
//   * Disruptions (/api/alerts/?active=1) and recent trips (kept on this device).
// Every card loads on its own and says so if its data can't be reached, so one slow feed
// never leaves the page stuck.

import { bullet, el, icon, routeText, statusWord } from "./components.js";
import { GOOD_SERVICE, nearest, severity, walkMinutes } from "./geo.js";
import { getLang, t, tStatus } from "./i18n.js";
import { getJSON, initShell, markReady, toast } from "./shell.js";
import { clearCommute, commuteDirection, departuresFor, firstRide, lineBadge, loadCommute, missingCommuteStations, optionCard, planTrip, rideArrivals } from "./trip.js";
import { loadFavorites, onFavoritesChange, savedStations } from "./favorites.js";
import { getPlaces, getPrefs, planUrl, recentTrips } from "./places.js";
import { navSettings } from "./nav-settings.js";
import { friendlyError } from "./errors.js";
import "./i18n-nav.js";
import { attachPlaceSearch } from "./place-search.js";
import { askUrl, parseRequest } from "./assistant.js";
import { nyParts } from "./ny-time.js";

const $ = (id) => document.getElementById(id);
const REFRESH_MS = 60 * 1000;
const DEPARTURES_MS = 30 * 1000;
const NEARBY_COUNT = 3;
const TRAINS_PER_STATION = 4;
const MAX_ALERTS = 4;
// Big interchanges, for a quick look at departures before the rider shares a location.
const BUSY_HUBS = ["317", "402", "406", "338", "172", "164"];
const LOCATION_KEY = "nyc-transit-located"; // the rider has shared their location here before
const MAJOR_LINES = ["1", "2", "3", "4", "5", "6", "7", "A", "C", "E", "B", "D", "F", "M", "G", "J", "Z", "L", "N", "Q", "R", "W", "GS", "FS", "H", "SI"];

let stations = [];
let statuses = {};
let alerts = [];
let here = null; // {lat, lon}
let from = null; // null = my location; else {id, name} | {lat, lon, name}
let to = null;
let user = null;
const pending = new Set(["status", "alerts"]); // what the page waits for before it calls itself ready

function settled(part) {
  pending.delete(part);
  if (!pending.size) markReady();
}

const timeOfDay = (hour = nyParts().hour) => (hour < 5 ? "night" : hour < 12 ? "morning" : hour < 18 ? "afternoon" : "evening");

// ---------- trip search ----------

async function submit(event) {
  event.preventDefault();
  // A request in words ("take me home without buses", "get me to JFK before 6 pm") goes to the planner,
  // which applies it with its own options; plain place names stay searches.
  const typed = $("hub-to").value.trim();
  if (!to && !$("hub-from").value.trim() && parseRequest(typed)) { window.location.href = askUrl(typed); return; }
  // Typed but didn't pick a suggestion: take the best match for the text (never a station guess).
  if ($("hub-from").value.trim() && !from && !(await search.from.pickTop())) { $("hub-from").focus(); return; }
  if (!to && !(await search.to.pickTop())) { $("hub-to").focus(); toast(t("home.pickDestination")); return; }
  go();
}

function go() {
  if (!to) return;
  window.location.href = planUrl(from, to, { step_free: $("hub-step-free").checked ? "1" : "", travel: $("hub-walk").checked ? "walk" : "" });
}

// ---------- shortcuts ----------

function renderShortcuts() {
  const box = $("hub-shortcuts");
  const places = getPlaces();
  const chip = (iconName, label, href, title) => {
    const a = el("a", "hub-shortcut");
    a.href = href;
    a.append(icon(iconName), el("span", null, label));
    if (title) a.title = title;
    return a;
  };
  const chips = [];
  chips.push(places.home ? chip("house", t("places.home"), planUrl(null, places.home), places.home.name)
    : chip("house", t("home.setHome"), "/profile/#places"));
  chips.push(places.work ? chip("briefcase", t("places.work"), planUrl(null, places.work), places.work.name)
    : chip("briefcase", t("home.setWork"), "/profile/#places"));
  chips.push(places.college ? chip("college", t("places.college"), planUrl(null, places.college), places.college.name)
    : chip("college", t("home.setCollege"), "/profile/#places"));
  places.other.slice(0, 2).forEach((p) => chips.push(chip("star", p.label || p.name, planUrl(null, p), p.name)));
  chips.push(chip("signal", t("home.liveTrains"), "/map/"));
  chips.push(chip("board", t("home.departures"), "/stations/"));
  box.replaceChildren(...chips);
}

// ---------- the subway right now ----------

function renderStatus(stale = false) {
  const body = $("hub-status-body");
  const routes = MAJOR_LINES.filter((r) => r in statuses || !Object.keys(statuses).length);
  const of = (route) => statuses[route]?.status || GOOD_SERVICE;
  const bad = routes.filter((r) => severity(of(r)) === "bad");
  const planned = routes.filter((r) => severity(of(r)) === "planned");
  const good = routes.length - bad.length - planned.length;
  const meter = el("div", "hub-meter");
  meter.setAttribute("role", "img");
  meter.setAttribute("aria-label", t("home.meter", { good, total: routes.length }));
  for (const [cls, n] of [["good", good], ["planned", planned.length], ["bad", bad.length]]) {
    if (!n) continue;
    const seg = el("span", `hub-meter-${cls}`);
    seg.style.flexGrow = String(n);
    meter.append(seg);
  }
  const headline = el("p", "hub-status-headline");
  if (!bad.length && !planned.length) headline.textContent = t("home.allGood");
  else headline.textContent = t("home.goodCount", { good, total: routes.length });
  const groups = el("div", "hub-status-groups");
  for (const [cls, list, key] of [["bad", bad, "home.troubled"], ["planned", planned, "home.planned"]]) {
    if (!list.length) continue;
    const group = el("a", `hub-status-group ${cls}`);
    group.href = `/lines/?route=${encodeURIComponent(list[0])}`;
    const lines = el("span", "hub-bullets");
    list.forEach((r) => lines.append(bullet(r)));
    const words = [...new Set(list.map((r) => statusWord(of(r))))].filter((w) => w !== t(key)).slice(0, 2).join(" · ");
    const text = el("span", "hub-status-text");
    text.append(el("strong", null, t(key)));
    if (words) text.append(el("span", "meta", words));
    group.append(lines, text);
    groups.append(group);
  }
  body.replaceChildren(headline, meter, groups);
  if (stale) body.append(el("p", "data-note", t("home.savedCopy")));
  $("hub-status").setAttribute("aria-busy", "false");
}

async function loadStatus() {
  const pill = $("hub-live-pill");
  try {
    const data = await getJSON("/api/status/");
    statuses = data.routes || {};
    if (pill) pill.hidden = Boolean(data.stale) || !Object.keys(statuses).length;
    renderStatus(Boolean(data.stale));
    if (data.warning) $("hub-status-body").append(el("p", "data-note", data.warning));
  } catch (err) {
    if (pill) pill.hidden = true;
    if (!Object.keys(statuses).length) cardError("hub-status-body", t("home.statusFailed", { error: friendlyError(err).message }), loadStatus);
    $("hub-status").setAttribute("aria-busy", "false");
  } finally {
    settled("status");
  }
}

async function loadAlerts() {
  try {
    const data = await getJSON("/api/alerts/?active=1");
    alerts = (data.alerts || []).filter((a) => a.active !== false);
    renderAlerts();
  } catch (err) {
    if (!alerts.length) cardError("hub-alerts-body", t("home.alertsFailed", { error: friendlyError(err).message }), loadAlerts);
  } finally {
    settled("alerts");
  }
}

function renderAlerts() {
  const problems = alerts.filter((a) => severity(a.type || "Service Change") !== "good")
    .sort((a, b) => (severity(a.type) === "bad" ? 0 : 1) - (severity(b.type) === "bad" ? 0 : 1));
  const body = $("hub-alerts-body");
  if (!problems.length) { body.replaceChildren(el("p", "hub-empty good", t("home.noDisruptions"))); return; }
  const list = el("ul", "hub-alert-list");
  const seen = new Set();
  for (const alert of problems) {
    const key = alert.header;
    if (seen.has(key)) continue;
    seen.add(key);
    const li = el("li", `hub-alert ${severity(alert.type || "Service Change")}`);
    const lines = el("span", "hub-bullets");
    (alert.routes || []).slice(0, 4).forEach((r) => lines.append(bullet(r)));
    const text = el("div");
    text.append(el("strong", null, tStatus(alert.type || "Service Change")));
    const p = el("p");
    p.append(routeText(alert.header || ""));
    text.append(p);
    li.append(lines, text);
    list.append(li);
    if (list.children.length >= MAX_ALERTS) break;
  }
  body.replaceChildren(list);
  if (problems.length > MAX_ALERTS) {
    const more = el("a", "text-btn", t("home.moreAlerts", { n: seen.size > MAX_ALERTS ? problems.length - MAX_ALERTS : problems.length - list.children.length }));
    more.href = "/lines/";
    body.append(more);
  }
  if (getLang() !== "en") body.append(el("p", "meta", t("mtaEnglishNote")));
}

function cardError(id, message, retry) {
  const box = el("div", "card-error");
  box.setAttribute("role", "status");
  box.append(icon("cloud-off"), el("p", null, message));
  if (retry) {
    const button = el("button", "btn small", t("home.retry"));
    button.type = "button";
    button.addEventListener("click", () => { $(id).replaceChildren(el("div", "skeleton skeleton-line")); retry(); });
    box.append(button);
  }
  $(id).replaceChildren(box);
}

// ---------- departures ----------

/** "(A) Inwood 3, 9 min": next trains each way at a station, live. */
function departureList(data, limit = TRAINS_PER_STATION) {
  const list = el("ul", "hub-departures");
  if (!data?.available) { list.append(el("li", "meta", t("arrivals.unavailable"))); return list; }
  const trains = [...(data.arrivals.N || []), ...(data.arrivals.S || [])].sort((a, b) => a.minutes - b.minutes);
  // One row per route + direction, with the next two times.
  const rows = new Map();
  for (const a of trains) {
    const key = `${a.route}|${a.toward}`;
    if (!rows.has(key)) rows.set(key, { route: a.route, toward: a.toward, times: [] });
    if (rows.get(key).times.length < 2) rows.get(key).times.push(a.minutes);
  }
  [...rows.values()].slice(0, limit).forEach((row) => {
    const li = el("li", "departure");
    const times = el("span", "departure-times");
    row.times.forEach((m, i) => times.append(el(i ? "span" : "strong", null, m === 0 ? t("arrivals.now") : t("trip.min", { min: m }))));
    li.append(lineBadge(row.route, statuses), el("span", "departure-to", row.toward), times);
    list.append(li);
  });
  if (!rows.size) list.append(el("li", "meta", t("arrivals.none")));
  return list;
}

function stationBlock(station, distance = null) {
  const block = el("article", "hub-station");
  block.dataset.station = station.id;
  const head = el("a", "hub-station-head");
  head.href = `/station/${encodeURIComponent(station.id)}/`;
  const name = el("strong", null, station.name);
  const lines = el("span", "hub-bullets small");
  station.lines.forEach((r) => lines.append(bullet(r)));
  head.append(name, lines);
  if (distance !== null) head.append(el("span", "meta", t("home.walk", { min: walkMinutes(distance) })));
  block.append(head, el("div", "skeleton skeleton-line"));
  return block;
}

async function fillDepartures(block, stationId) {
  try {
    const data = await getJSON(`/api/arrivals/?station=${encodeURIComponent(stationId)}`, { timeout: 12000 });
    block.querySelector(".hub-departures, .skeleton, .card-error")?.replaceWith(departureList(data));
  } catch (err) {
    const note = el("p", "card-error inline", t("home.departuresFailed"));
    block.querySelector(".hub-departures, .skeleton, .card-error")?.replaceWith(note);
  }
}

// ---------- near you ----------

function renderNearbyPrompt() {
  const body = $("hub-nearby-body");
  const button = el("button", "btn", null);
  button.type = "button";
  button.append(icon("locate-fixed"), el("span", null, t("home.useLocation")));
  button.addEventListener("click", locate);
  const hubs = el("div", "hub-hubs");
  const byId = new Map(stations.map((s) => [s.id, s]));
  BUSY_HUBS.map((id) => byId.get(id)).filter(Boolean).forEach((s) => {
    const a = el("a", "hub-hub");
    a.href = `/station/${encodeURIComponent(s.id)}/`;
    const lines = el("span", "hub-bullets small");
    s.lines.forEach((r) => lines.append(bullet(r)));
    a.append(el("strong", null, s.name), lines);
    hubs.append(a);
  });
  body.replaceChildren(el("p", "meta", t("home.nearbyHint")), button);
  if (hubs.children.length) body.append(el("p", "sub-title", t("home.busyHubs")), hubs);
}

function locate() {
  if (!("geolocation" in navigator)) { cardError("hub-nearby-body", t("map.noLocation")); return; }
  $("hub-nearby-body").replaceChildren(el("p", "meta", t("home.locating")), el("div", "skeleton skeleton-line"));
  navigator.geolocation.getCurrentPosition((pos) => {
    try { localStorage.setItem(LOCATION_KEY, "1"); } catch (_) {}
    here = { lat: pos.coords.latitude, lon: pos.coords.longitude };
    renderNearby();
  }, () => {
    try { localStorage.removeItem(LOCATION_KEY); } catch (_) {}
    cardError("hub-nearby-body", t("home.locationDenied"), locate);
  }, { enableHighAccuracy: false, timeout: 10000, maximumAge: 120000 });
}

const NYC_MAX_KM = 60;

function renderNearby() {
  if (!here || !stations.length) return;
  const body = $("hub-nearby-body");
  const close = nearest(stations, here, NEARBY_COUNT);
  if (!close.length || close[0].km > NYC_MAX_KM) {
    body.replaceChildren(el("p", "meta", t("home.notInNyc")));
    return;
  }
  const blocks = close.map(({ station, km }) => stationBlock(station, km));
  body.replaceChildren(...blocks);
  close.forEach(({ station }, i) => fillDepartures(blocks[i], station.id));
}

// ---------- your commute ----------

let commuteOption = null;
let commuteFlipped = false; // "Other way" for this visit
async function renderCommute() {
  const stored = loadCommute();
  const way = stored ? commuteDirection(stored, new Date(), commuteFlipped) : null;
  const saved = way ? { from: way.from, to: way.to } : null;
  const body = $("hub-commute-body");
  if (!saved) {
    $("hub-commute-route").replaceChildren();
    const link = el("a", "btn small", t("home.setCommute"));
    link.href = "/plan/";
    body.replaceChildren(el("p", "meta", t("home.commuteHint")), link);
    return;
  }
  const flip = el("button", "text-btn commute-flip", t("commute.otherWay"));
  flip.type = "button";
  flip.addEventListener("click", () => { commuteFlipped = !commuteFlipped; commuteOption = null; renderCommute(); });
  $("hub-commute-route").replaceChildren(
    document.createTextNode(`${t(way.back ? "commute.back" : "commute.out")}: ${saved.from.name} → ${saved.to.name} `), flip);
  const removeBtn = () => {
    const btn = el("button", "text-btn", t("remove"));
    btn.type = "button";
    btn.addEventListener("click", () => { clearCommute(); commuteOption = null; commuteFlipped = false; renderCommute(); });
    return btn;
  };
  const missing = missingCommuteStations(stored, stations);
  if (missing.length) {
    commuteOption = null;
    const setLink = el("a", "btn small", t("home.setCommute"));
    setLink.href = "/plan/";
    const actions = el("div", "place-actions");
    actions.append(setLink, removeBtn());
    body.replaceChildren(
      el("p", "meta", t("commute.missingStation", { stations: missing.map((m) => m.name).join(", ") })),
      actions,
    );
    return;
  }
  const key = `${saved.from.id}>${saved.to.id}`;
  if (commuteOption && commuteOption.key !== key) commuteOption = null;
  if (!commuteOption) body.replaceChildren(el("div", "skeleton skeleton-card"));
  try {
    const plan = await planTrip({ from: saved.from.id, to: saved.to.id });
    const option = plan.options?.[0];
    if (!option) {
      const actions = el("div", "place-actions");
      const open = el("a", "btn small", t("profile.go"));
      open.href = planUrl(saved.from, saved.to);
      actions.append(open, removeBtn());
      body.replaceChildren(el("p", "meta", t(plan.no_service ? "trip.noService" : "trip.none")), actions);
      return;
    }
    let departures = [];
    const leg = firstRide(option);
    if (!plan.timed && leg) { try { departures = departuresFor(leg, await rideArrivals(leg)); } catch (_) {} }
    commuteOption = { plan, option, departures, key };
  } catch (err) {
    if (!commuteOption) {
      cardError("hub-commute-body", t("trip.failed", { error: friendlyError(err).message }), renderCommute);
      body.append(removeBtn());
      return;
    }
  }
  const { plan, option, departures } = commuteOption;
  body.replaceChildren(optionCard(option, {
    statuses, alerts, departures, fare: plan.fare,
    onOpen: () => { window.location.href = planUrl(saved.from, saved.to); },
  }));
}

// ---------- your stations ----------

function renderSaved() {
  const list = user ? savedStations() : [];
  $("hub-saved").hidden = !list.length;
  if (!list.length) return;
  const byId = new Map(stations.map((s) => [s.id, s]));
  const blocks = list.slice(0, 3).map((f) => byId.get(f.station_id)).filter(Boolean).map((s) => [s, stationBlock(s)]);
  $("hub-saved-body").replaceChildren(...blocks.map(([, b]) => b));
  blocks.forEach(([s, b]) => fillDepartures(b, s.id));
}

// ---------- recent trips ----------

function renderRecent() {
  const trips = recentTrips().slice(0, 4);
  $("hub-recent").hidden = !trips.length;
  if (!trips.length) return;
  const list = el("div", "hub-recent-list");
  trips.forEach((trip) => {
    const a = el("a", "hub-recent-trip");
    a.href = planUrl(trip.from, trip.to);
    const text = el("span");
    text.append(el("strong", null, trip.to.name), el("span", "meta", t("places.fromPlace", { place: trip.from ? trip.from.name : t("trip.myLocation") })));
    a.append(icon("history"), text, icon("chevron-right"));
    list.append(a);
  });
  $("hub-recent-body").replaceChildren(list);
}

// ---------- visiting ----------

// Sights and the subway station that serves each (ids from the bundled MTA station list).
const SIGHTS = [
  ["Statue of Liberty ferry", "330", "South Ferry", ["1"]],
  ["9/11 Memorial", "328", "WTC Cortlandt", ["1"]],
  ["Brooklyn Bridge", "411", "Brooklyn Bridge-City Hall", ["4", "5", "6"]],
  ["Times Square", "317", "Times Sq-42 St", ["1", "2", "3"]],
  ["Central Park", "161", "59 St-Columbus Circle", ["A", "C", "B", "D"]],
  ["The Met", "397", "86 St", ["4", "5", "6"]],
  ["Rockefeller Center", "225", "47-50 Sts-Rockefeller Ctr", ["B", "D", "F", "M"]],
  ["Hudson Yards", "471", "34 St-Hudson Yards", ["7"]],
  ["Coney Island", "58", "Coney Island-Stillwell Av", ["D", "F", "N", "Q"]],
  ["Yankee Stadium", "389", "161 St-Yankee Stadium", ["4"]],
];

function renderVisit() {
  const box = $("hub-visit-places");
  if (!box || box.childElementCount) return; // static content: drawn once
  box.replaceChildren(...SIGHTS.map(([name, id, station, lines]) => {
    const a = el("a", "hub-sight");
    a.href = planUrl(null, { id, name: station });
    const text = el("span");
    text.append(el("strong", null, name), el("span", "meta", station));
    const bullets = el("span", "hub-bullets small");
    lines.forEach((r) => bullets.append(bullet(r)));
    a.append(text, bullets);
    return a;
  }));
}

// ---------- language and start ----------

function renderGreeting() {
  $("hub-greeting").textContent = t(`home.greeting.${timeOfDay()}`);
}

function renderAll() {
  renderGreeting();
  renderShortcuts();
  if (Object.keys(statuses).length) renderStatus();
  if (alerts.length) renderAlerts();
  renderRecent();
  if (here) renderNearby(); else renderNearbyPrompt();
  renderCommute();
  renderSaved();
}

async function loadStations() {
  try {
    const data = await getJSON("/api/stations/", { timeout: 20000 });
    stations = data.stations || [];
  } catch (_) {
    stations = [];
  }
  if (here) renderNearby(); else renderNearbyPrompt();
  renderCommute();
  renderSaved();
  renderVisit();
}

async function maybeLocate() {
  // Only locate without asking if the rider already said yes (here, or in the browser).
  let granted = false;
  try { granted = localStorage.getItem(LOCATION_KEY) === "1"; } catch (_) {}
  try {
    const perm = await navigator.permissions?.query({ name: "geolocation" });
    if (perm?.state === "granted") granted = true;
    if (perm?.state === "denied") granted = false;
  } catch (_) {}
  if (granted) locate(); else renderNearbyPrompt();
}

const search = {
  from: attachPlaceSearch({
    input: $("hub-from"), results: $("hub-from-results"), stations: () => stations, allowHere: true, near: () => here,
    onPick: (place) => { from = place; $("hub-to").focus(); },
    onHere: () => { from = null; $("hub-from").value = ""; $("hub-to").focus(); }, // empty From means "here"
    onClear: () => { from = null; },
  }),
  to: attachPlaceSearch({
    input: $("hub-to"), results: $("hub-to-results"), stations: () => stations,
    near: () => (from && Number.isFinite(from.lat) ? from : here), // a chain's branch closest to where you start
    onPick: (place) => { to = place; go(); }, onClear: () => { to = null; },
    onEnter: (text) => {
      if ($("hub-from").value.trim() || !parseRequest(text)) return false;
      window.location.href = askUrl(text);
      return true;
    },
  }),
};
document.addEventListener("click", (event) => {
  if (!event.target.closest(".hub-field")) { search.from.close(); search.to.close(); }
});
$("hub-swap").addEventListener("click", () => {
  const [a, b] = [from, to];
  from = b; to = a;
  $("hub-from").value = from ? from.name : "";
  $("hub-to").value = to ? to.name : "";
});
$("hub-form").addEventListener("submit", submit);
$("hub-step-free").checked = Boolean(getPrefs().stepFree || navSettings().stepFree);
window.addEventListener("places-change", () => { renderShortcuts(); renderRecent(); });
onFavoritesChange(renderSaved);

initShell({
  onLanguage: renderAll,
  onUser: async (u) => {
    user = u;
    try { await loadFavorites(Boolean(u)); } catch (_) {}
    renderSaved();
  },
});
renderGreeting();
renderShortcuts();
renderRecent();
renderVisit();
renderCommute();
loadStatus();
loadAlerts();
loadStations().then(maybeLocate);
setInterval(() => { loadStatus(); loadAlerts(); }, REFRESH_MS);
setInterval(() => {
  document.querySelectorAll(".hub-station").forEach((b) => { if (!document.hidden) fillDepartures(b, b.dataset.station); });
}, DEPARTURES_MS);
// If something is really slow, stop calling the page "loading" after a while anyway.
setTimeout(markReady, 20000);
