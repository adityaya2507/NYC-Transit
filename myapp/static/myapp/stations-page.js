// The Stations page: find a station and see what matters at stations right now.
//   * Search by name, filter by line, borough and step-free access.
//   * Stations near you and your saved stations, with live departures.
//   * Accessible elevators out of service right now, station by station.
//   * Every station, A–Z by borough.
// How whole lines are running is the Lines page's job, so nothing here repeats it.
//
//   /api/stations/   the station list    /api/arrivals/?station=   live departures
//   /api/elevators/  equipment outages

import { LINE_ORDER, bullet, el, icon, longName } from "./components.js";
import { loadFavorites, onFavoritesChange, savedStations } from "./favorites.js";
import { nearest, walkMinutes } from "./geo.js";
import { locale, t, tn } from "./i18n.js";
import { getJSON, initShell, markReady } from "./shell.js";
import { searchStations, stationOutages } from "./stations.js";
import { lineBadge } from "./trip.js";

const $ = (id) => document.getElementById(id);
const BOROUGHS = ["Manhattan", "Brooklyn", "Queens", "Bronx", "Staten Island"];
const MAX_RESULTS = 40;
const NEAR_COUNT = 4;
const TRAINS_EACH = 3;
const DEPARTURES_MS = 30 * 1000;
const LOCATION_KEY = "nyc-transit-located";
const NYC_MAX_KM = 60;

let stations = [];
let outages = [];
let outagesFailed = false;
let user = null;
let here = null;

const stepFreeOnly = () => $("stations-step-free").checked;
const isStepFree = (s) => s.accessibility === "ADA accessible";

/** Elevators out of service on the accessible route at a station (not planned ones). */
const elevatorsOut = (s) => stationOutages(outages, s).filter((o) => !o.upcoming && o.type === "Elevator" && o.accessible_route);

function stationLink(s, extra = null) {
  const a = el("a", "station-row");
  a.href = `/station/${encodeURIComponent(s.id)}/`;
  const text = el("span", "station-row-text");
  text.append(el("strong", null, s.name));
  const facts = [s.borough];
  if (extra) facts.push(extra);
  text.append(el("span", "meta", facts.join(" · ")));
  const tags = el("span", "station-row-tags");
  if (isStepFree(s)) {
    const ada = el("span", "strip-ada full");
    ada.append(icon("accessibility"), el("span", "visually-hidden", t("strip.adaFull")));
    ada.title = t("strip.adaFull");
    tags.append(ada);
  }
  if (elevatorsOut(s).length) tags.append(el("span", "strip-alert bad", t("strip.elevatorOut")));
  const lines = el("span", "station-lines");
  s.lines.forEach((r) => lines.append(bullet(r, "small")));
  a.append(text, tags, lines);
  return a;
}

// ---------- search ----------

function filtered() {
  const line = $("stations-line").value;
  const borough = $("stations-borough").value;
  return searchStations(stations, $("stations-q").value, line)
    .filter((s) => (!borough || s.borough === borough) && (!stepFreeOnly() || isStepFree(s)));
}

function renderResults() {
  const active = $("stations-q").value.trim() || $("stations-line").value || $("stations-borough").value || stepFreeOnly();
  $("stations-results").hidden = !active;
  if (!active) return;
  const found = filtered();
  $("results-title").textContent = tn("stations.found", found.length);
  const list = found.slice(0, MAX_RESULTS).map((s) => stationLink(s));
  if (!found.length) list.push(el("p", "empty", t("stations.noMatch")));
  if (found.length > MAX_RESULTS) list.push(el("p", "meta", t("stations.more", { n: found.length - MAX_RESULTS })));
  $("results-list").replaceChildren(...list);
}

function fillFilters() {
  const line = $("stations-line");
  const keepLine = line.value;
  const any = el("option", null, t("stations.anyLine"));
  any.value = "";
  line.replaceChildren(any, ...LINE_ORDER.map((r) => { const o = el("option", null, longName(r)); o.value = r; return o; }));
  line.value = keepLine;
  const borough = $("stations-borough");
  const keepBorough = borough.value;
  const anyB = el("option", null, t("stations.anyBorough"));
  anyB.value = "";
  borough.replaceChildren(anyB, ...BOROUGHS.map((b) => { const o = el("option", null, b); o.value = b; return o; }));
  borough.value = keepBorough;
}

// ---------- live departures for a few stations ----------

function departureBlock(s, km = null) {
  const block = el("article", "hub-station");
  block.dataset.station = s.id;
  block.append(stationLink(s, km === null ? null : t("home.walk", { min: walkMinutes(km) })), el("div", "skeleton skeleton-line"));
  return block;
}

async function fillDepartures(block) {
  const target = () => block.querySelector(".hub-departures, .skeleton, .card-error");
  try {
    const data = await getJSON(`/api/arrivals/?station=${encodeURIComponent(block.dataset.station)}`, { timeout: 12000 });
    const list = el("ul", "hub-departures");
    if (!data.available) list.append(el("li", "meta", t("arrivals.unavailable")));
    for (const dir of ["N", "S"]) {
      (data.arrivals?.[dir] || []).slice(0, TRAINS_EACH).forEach((a, i) => {
        const li = el("li", "departure");
        const times = el("span", "departure-times");
        times.append(el(i ? "span" : "strong", null, a.minutes === 0 ? t("arrivals.now") : t("trip.min", { min: a.minutes })));
        li.append(lineBadge(a.route, {}), el("span", "departure-to", a.toward), times);
        list.append(li);
      });
    }
    if (!list.children.length) list.append(el("li", "meta", t("arrivals.none")));
    target()?.replaceWith(list);
  } catch (_) {
    target()?.replaceWith(el("p", "card-error inline", t("home.departuresFailed")));
  }
}

function refreshDepartures() {
  if (document.hidden) return;
  document.querySelectorAll(".hub-station[data-station]").forEach(fillDepartures);
}

// ---------- near you ----------

function renderNearPrompt() {
  const button = el("button", "btn");
  button.type = "button";
  button.append(icon("locate-fixed"), el("span", null, t("home.useLocation")));
  button.addEventListener("click", locate);
  $("near-body").replaceChildren(el("p", "meta", t("home.nearbyHint")), button);
}

function locate() {
  if (!("geolocation" in navigator)) { $("near-body").replaceChildren(el("p", "meta", t("map.noLocation"))); return; }
  $("near-body").replaceChildren(el("p", "meta", t("home.locating")));
  navigator.geolocation.getCurrentPosition((pos) => {
    try { localStorage.setItem(LOCATION_KEY, "1"); } catch (_) {}
    here = { lat: pos.coords.latitude, lon: pos.coords.longitude };
    renderNear();
  }, () => {
    try { localStorage.removeItem(LOCATION_KEY); } catch (_) {}
    $("near-body").replaceChildren(el("p", "meta", t("home.locationDenied")));
  }, { timeout: 10000, maximumAge: 120000 });
}

function renderNear() {
  if (!here || !stations.length) return;
  const pool = stepFreeOnly() ? stations.filter(isStepFree) : stations;
  const close = nearest(pool, here, NEAR_COUNT);
  if (!close.length || close[0].km > NYC_MAX_KM) { $("near-body").replaceChildren(el("p", "meta", t("home.notInNyc"))); return; }
  const blocks = close.map(({ station, km }) => departureBlock(station, km));
  $("near-body").replaceChildren(...blocks);
  blocks.forEach(fillDepartures);
}

async function maybeLocate() {
  let granted = false;
  try { granted = localStorage.getItem(LOCATION_KEY) === "1"; } catch (_) {}
  try {
    const perm = await navigator.permissions?.query({ name: "geolocation" });
    if (perm?.state === "granted") granted = true;
    if (perm?.state === "denied") granted = false;
  } catch (_) {}
  if (granted) locate(); else renderNearPrompt();
}

// ---------- your stations ----------

function renderSaved() {
  const byId = new Map(stations.map((s) => [s.id, s]));
  const list = (user ? savedStations() : []).map((f) => byId.get(f.station_id)).filter(Boolean);
  $("stations-saved").hidden = !list.length;
  if (!list.length) return;
  const blocks = list.slice(0, 4).map((s) => departureBlock(s));
  $("saved-body").replaceChildren(...blocks);
  blocks.forEach(fillDepartures);
}

// ---------- elevators ----------

function renderElevators() {
  const body = $("elevators-body");
  if (outagesFailed) { body.replaceChildren(el("p", "card-error inline", t("warn.elevatorsUnavailable"))); return; }
  const affected = stations.map((s) => [s, elevatorsOut(s)]).filter(([, list]) => list.length)
    .sort((a, b) => a[0].name.localeCompare(b[0].name));
  if (!affected.length) { body.replaceChildren(el("p", "hub-empty good", t("stations.noElevatorsOut"))); return; }
  const rows = affected.map(([s, list]) => stationLink(s, list.map((o) => o.serving || o.equipment).filter(Boolean).slice(0, 1).join("")));
  body.replaceChildren(el("p", "meta", tn("stations.elevatorsIntro", affected.length)), ...rows);
}

// ---------- directory ----------

function renderDirectory() {
  if (!stations.length) return;
  const groups = BOROUGHS.map((borough) => {
    const list = stations.filter((s) => s.borough === borough && (!stepFreeOnly() || isStepFree(s)))
      .sort((a, b) => a.name.localeCompare(b.name, locale()));
    const box = el("details", "directory-group");
    const summary = el("summary");
    summary.append(el("strong", null, borough), el("span", "meta", tn("stations.count", list.length)));
    box.append(summary);
    const grid = el("div", "stations-list compact");
    box.addEventListener("toggle", () => {
      if (box.open && !grid.childElementCount) grid.append(...list.map((s) => stationLink(s)));
    }, { once: false });
    box.append(grid);
    return box;
  });
  $("directory").replaceChildren(...groups);
}

// ---------- start ----------

function renderAll() {
  fillFilters();
  renderResults();
  renderNear();
  renderSaved();
  renderElevators();
  renderDirectory();
}

const params = new URLSearchParams(window.location.search);
if (params.get("q")) $("stations-q").value = params.get("q");
$("stations-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const first = $("results-list").querySelector("a.station-row");
  if (first) window.location.href = first.href;
});
for (const id of ["stations-q", "stations-line", "stations-borough"]) $(id).addEventListener("input", renderResults);
$("stations-step-free").addEventListener("change", () => { renderResults(); renderNear(); renderDirectory(); });
onFavoritesChange(renderSaved);
initShell({
  onLanguage: renderAll,
  onUser: async (u) => {
    user = u;
    try { await loadFavorites(Boolean(u)); } catch (_) {}
    renderSaved();
  },
});
fillFilters();
if (params.get("line")) $("stations-line").value = params.get("line").toUpperCase();

Promise.allSettled([
  getJSON("/api/stations/", { timeout: 20000 }).then((d) => { stations = d.stations || []; }),
  getJSON("/api/elevators/").then((d) => { outages = d.outages || []; }).catch(() => { outagesFailed = true; }),
]).then(() => {
  renderAll();
  maybeLocate();
  markReady();
});
setInterval(refreshDepartures, DEPARTURES_MS);
setTimeout(markReady, 20000);
