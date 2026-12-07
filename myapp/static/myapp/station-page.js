// One station's page: its lines and how they're running, its elevators and escalators,
// alerts for its lines, and the closest other stations with walking times.

import { signIn } from "./auth.js";
import { LINE_COLORS, accessibilityText, alertPreview, bullet, el, equipmentReport, icon, longName, routeText, saveControl, statusWord } from "./components.js";
import { isStationSaved, loadFavorites, onFavoritesChange, stationPending, toggleStation } from "./favorites.js";
import { nearest, severity, walkMinutes } from "./geo.js";
import { getLang, locale, t } from "./i18n.js";
import { getJSON, initShell, markReady, toast, when as formatWhen } from "./shell.js";
import { stationAlerts, stationOutages } from "./stations.js";
import { arrivalsBoard, exitList, getArrivals } from "./trip.js";
import { readAloudButton, spokenText } from "./a11y.js";

const L = window.L;
const REFRESH_MS = 60 * 1000;
const ARRIVALS_REFRESH_MS = 30 * 1000; // the MTA updates train positions about this often
const NEARBY_COUNT = 5;
const MINI_MAP_ZOOM = 15;
const STEP_FREE_RANK = { "ADA accessible": 0, "Partially ADA accessible": 1 };
const TILE_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"; // free, no key; darkened in dark mode by site.css
const ATTRIBUTION = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors';

const $ = (id) => document.getElementById(id);
const station = JSON.parse($("station-data").textContent);
const when = (iso) => formatWhen(iso, locale());

let statuses = {};
let alerts = null;
let alertsFailed = false;
let outages = [];
let equipmentWarning = "";
let allStations = [];
let authOn = false;
let user = null;
let saveAfterSignIn = false;
let arrivals = null;
const lineStops = new Map(); // route -> /api/line/ data
let exits = null;
const exitMarkers = []; // exit dots on the small map
const openStops = new Set(); // lines whose stop list is open
let arrivalsFailed = false;

// ---------- sign + actions ----------

function renderSign() {
  $("sign-lines").replaceChildren(...station.lines.map((r) => bullet(r)));
}

function linkButton(href, iconName, text, external = false) {
  const link = el("a", "btn");
  link.href = href;
  if (external) { link.target = "_blank"; link.rel = "noopener"; }
  link.append(icon(iconName), document.createTextNode(text));
  return link;
}

function onSave() {
  if (!user) {
    saveAfterSignIn = true;
    signIn().then((ok) => { if (!ok) saveAfterSignIn = false; }).catch((err) => { saveAfterSignIn = false; toast(err.message); });
    return;
  }
  toggleStation(station.id).catch((err) => toast(t("toast.stationSaveFailed", { error: err.message })));
}

function renderActions() {
  const actions = [];
  if (authOn) {
    actions.push(saveControl({ saved: isStationSaved(station.id), pending: stationPending(station.id), label: "station", key: "save-station", onClick: onSave }));
  }
  actions.push(
    linkButton(`/map/?to=${encodeURIComponent(station.id)}`, "route", t("trip.toHere")),
    linkButton(`/map/?from=${encodeURIComponent(station.id)}`, "navigation", t("trip.fromHere")),
    linkButton(`/map/?station=${encodeURIComponent(station.id)}`, "map", t("stationPage.onMap")),
  );
  $("station-actions").replaceChildren(...actions);
}

// ---------- service ----------

function renderLines() {
  $("line-status").replaceChildren(...station.lines.map((route) => {
    const status = statuses[route]?.status;
    const li = el("li");
    const link = el("a", `line-status ${severity(status)}`);
    link.href = `/lines/?route=${encodeURIComponent(route)}`;
    const text = el("span");
    text.append(el("strong", null, longName(route)), el("span", "status-word", statusWord(status)));
    link.append(bullet(route, "big"), text, icon("chevron-right"));
    link.setAttribute("aria-label", t("line.showDetails", { name: longName(route), status: statusWord(status) }));
    li.append(link);
    return li;
  }));
}

function alertItem(alert) {
  const item = el("article", `alert ${severity(alert.type || "Delays")}`);
  const heading = el("h4");
  heading.append(icon("triangle-alert"), document.createTextNode(!alert.type ? t("alert.fallbackType") : getLang() === "en" ? alert.type : statusWord(alert.type)));
  const header = el("p", "alert-header");
  header.append(routeText(alert.header));
  item.append(heading, header);
  const start = when(alert.start);
  const end = when(alert.end);
  if (start || end) item.append(el("p", "meta", t("alert.window", { start: start || t("alert.now"), end: end || t("alert.furtherNotice") })));
  if (alert.description) {
    const more = el("details");
    const description = el("p", "alert-more");
    description.append(routeText(alert.description));
    more.append(el("summary", null, t("alert.moreDetails")), description);
    item.append(more);
  }
  return item;
}

function renderAlerts() {
  if (!alerts) {
    $("station-alerts").replaceChildren(el("p", "empty", alertsFailed ? t("alertsUnavailable") : t("loadingAlerts")));
    return;
  }
  const columns = el("div", "alert-columns");
  columns.append(
    alertPreview(t("happeningNow"), alerts.filter((a) => a.active), "station-now", alertItem, t("noCurrentAlerts")),
    alertPreview(t("comingUp"), alerts.filter((a) => !a.active), "station-upcoming", alertItem, t("noUpcomingAlerts")),
  );
  $("station-alerts").replaceChildren(columns);
}

// ---------- accessibility ----------

function renderAccess() {
  const card = $("access");
  const heading = el("h2", "section-title");
  heading.append(document.createTextNode(t("access.title")));
  card.replaceChildren(heading, el("p", null, accessibilityText(station.accessibility)));
  if (station.accessibility_notes) card.append(el("p", "meta", station.accessibility_notes));
  if (equipmentWarning) card.append(el("p", "data-warning", equipmentWarning));
  const reports = stationOutages(outages, station);
  for (const [upcoming, title] of [[false, t("access.current")], [true, t("access.scheduled")]]) {
    const items = reports.filter((o) => Boolean(o.upcoming) === upcoming);
    card.append(el("h3", null, title), ...(items.length ? items.map((o) => equipmentReport(o, when)) : [el("p", "empty", t("access.none"))]));
  }
  card.append(el("p", "meta", t("access.disclaimer")));
}

// ---------- nearby ----------

function renderNearby() {
  if (!allStations.length) return;
  const close = nearest(allStations, station, NEARBY_COUNT, station.id);
  // Riders who need step-free access care most about the closest accessible alternative.
  const stepFree = station.accessibility in STEP_FREE_RANK ? null
    : allStations.filter((s) => s.accessibility === "ADA accessible" && s.id !== station.id)
      .map((s) => nearest([s], station, 1)[0]).sort((a, b) => a.km - b.km)[0];
  $("nearby").replaceChildren(...close.map(({ station: s, km }) => nearbyLink(s, km)));
  if (stepFree) {
    $("nearby").append(el("p", "meta", t("stationPage.closestStepFree")), nearbyLink(stepFree.station, stepFree.km));
  }
  drawMiniMap(close.map((c) => c.station));
}

function nearbyLink(s, km) {
  const link = el("a", "station-result");
  link.href = `/station/${encodeURIComponent(s.id)}/`;
  link.append(el("strong", null, s.name), el("span", "distance", t("map.walk", { min: walkMinutes(km) })));
  const lines = el("span", "station-lines");
  s.lines.forEach((r) => lines.append(bullet(r)));
  link.append(lines);
  return link;
}

let miniMap = null;
function drawMiniMap(neighbours) {
  if (!L || miniMap || !Number.isFinite(station.lat)) return;
  miniMap = L.map("mini-map", { scrollWheelZoom: false, zoomControl: true }).setView([station.lat, station.lon], MINI_MAP_ZOOM);
  L.tileLayer(TILE_URL, { attribution: ATTRIBUTION, maxZoom: 19 }).addTo(miniMap);
  const ink = getComputedStyle(document.documentElement).getPropertyValue("--ink").trim();
  const surface = getComputedStyle(document.documentElement).getPropertyValue("--surface").trim();
  neighbours.forEach((s) => {
    L.circleMarker([s.lat, s.lon], { radius: 6, color: ink, weight: 2, fillColor: surface, fillOpacity: 1 })
      .bindTooltip(s.name).on("click", () => { window.location.href = `/station/${encodeURIComponent(s.id)}/`; })
      .addTo(miniMap);
  });
  L.circleMarker([station.lat, station.lon], { radius: 10, color: "#fff", weight: 3, fillColor: "#0039A6", fillOpacity: 1 })
    .bindTooltip(station.name, { permanent: true, direction: "top", offset: [0, -10] }).addTo(miniMap);
  renderExits(); // exits may have loaded before the map existed
}

// ---------- loading ----------

// Every stop each line makes, with this station marked, as a dropdown per line.
function renderTrainStops() {
  $("train-stops").replaceChildren(...station.lines.map((route) => {
    const data = lineStops.get(route);
    const box = el("details", "train-stops");
    box.open = openStops.has(route);
    box.addEventListener("toggle", () => {
      if (box.open) openStops.add(route); else openStops.delete(route);
      if (box.open) box.querySelector(".here")?.scrollIntoView({ block: "nearest" });
    });
    const summary = el("summary");
    summary.append(bullet(route), el("strong", null, longName(route)));
    if (data) summary.append(el("span", "meta", t("line.between", { a: data.south, b: data.north })));
    box.append(summary);
    if (!data) { box.append(el("p", "meta", t("map.loading"))); return box; }
    const list = (stops) => {
      const ol = el("ol", "line-stop-list");
      ol.style.setProperty("--line", LINE_COLORS[route] || "#808183");
      [...stops].reverse().forEach((stop) => {
        const li = el("li", stop.id === station.id ? "here" : "");
        const item = el(stop.id === station.id ? "span" : "a", "line-stop");
        if (stop.id !== station.id) item.href = `/station/${encodeURIComponent(stop.id)}/`;
        item.append(el("span", "line-stop-name", stop.name));
        if (stop.id === station.id) item.append(el("span", "here-tag", t("map.youAreHere")));
        const others = el("span", "station-lines");
        stop.lines.filter((r) => r !== route).forEach((r) => others.append(bullet(r, "small")));
        item.append(others);
        li.append(item);
        ol.append(li);
      });
      return ol;
    };
    box.append(list(data.stops));
    data.branches.forEach((b) => box.append(el("h3", "branch-title", t("line.branch", { place: b.toward })), list(b.stops)));
    return box;
  }));
}

function renderExits() {
  if (!exits) return;
  $("station-exits").replaceChildren(exits.length ? exitList(exits, station.name) : el("p", "empty", t("exit.none")));
  if (!miniMap || exitMarkers.length || !exits.length) return;
  // Small square dots for exits (green for elevators) around the station on the map.
  exits.forEach((e) => {
    const marker = L.marker([e.lat, e.lon], {
      icon: L.divIcon({ className: "", html: `<div class="exit-dot ${e.kind}"></div>`, iconSize: [12, 12] }),
      title: e.streets ? t("exit.corner", { corner: e.corner, streets: e.streets }) : t("exit.side", { corner: e.corner }),
      keyboard: false,
    }).addTo(miniMap);
    exitMarkers.push(marker);
  });
}

async function loadExits() {
  try { exits = (await getJSON(`/api/exits/${encodeURIComponent(station.id)}/`)).exits; } catch (_) { exits = []; }
  renderExits();
}

async function loadTrainStops() {
  await Promise.all(station.lines.map(async (route) => {
    try { lineStops.set(route, await getJSON(`/api/line/${encodeURIComponent(route)}/`)); } catch (_) { /* leave it loading */ }
  }));
  renderTrainStops();
}

function renderArrivals() {
  if (!arrivals && !arrivalsFailed) return;
  $("arrivals").replaceChildren(
    arrivalsFailed ? el("p", "empty", t("arrivals.unavailable")) : arrivalsBoard(arrivals, statuses),
    readAloudButton(() => `${station.name}. ${t("arrivals.title")}. ${spokenText($("arrivals"))}`),
  );
  $("arrivals-updated").textContent = arrivals && !arrivalsFailed
    ? t("arrivals.updated", { time: new Date(arrivals.updated * 1000).toLocaleTimeString(locale(), { hour: "numeric", minute: "2-digit", second: "2-digit" }) })
    : "";
}

async function loadArrivals() {
  try {
    arrivals = await getArrivals(station.id);
    arrivalsFailed = false;
  } catch (_) {
    arrivalsFailed = true;
  }
  renderArrivals();
}

function renderAll() {
  renderSign();
  renderExits();
  renderTrainStops();
  renderArrivals();
  renderActions();
  renderLines();
  renderAlerts();
  renderAccess();
  renderNearby();
}

async function load() {
  try {
    const status = await getJSON("/api/status/");
    statuses = status.routes || {};
    $("warning").hidden = !status.warning;
    $("warning").textContent = status.warning || "";
  } catch (err) {
    $("warning").hidden = false;
    $("warning").textContent = t("warn.statusFailed", { error: err.message });
  }
  const [alertData, elevators] = await Promise.all([
    getJSON("/api/alerts/").catch(() => null),
    getJSON("/api/elevators/").catch(() => ({ outages, warning: t("warn.elevatorsUnavailable") })),
  ]);
  alertsFailed = !alertData;
  if (alertData) alerts = stationAlerts(alertData.alerts, station);
  outages = elevators.outages || [];
  equipmentWarning = elevators.warning || "";
  renderAll();
}

initShell({
  onLanguage: () => { document.title = `${station.name} · NYC Transit Hub`; renderAll(); },
  onUser: async (newUser) => {
    authOn = true;
    user = newUser;
    try { await loadFavorites(Boolean(user)); } catch (err) { toast(t("toast.loadSavedFailed", { error: err.message })); }
    if (user && saveAfterSignIn && !isStationSaved(station.id)) onSave();
    saveAfterSignIn = false;
    renderActions();
  },
});
onFavoritesChange(renderActions);
renderAll();
Promise.allSettled([load(), loadArrivals(), loadTrainStops(), loadExits()]).then(markReady);
setInterval(load, REFRESH_MS);
setInterval(loadArrivals, ARRIVALS_REFRESH_MS);
setTimeout(markReady, 15000);
getJSON("/api/map/").then((data) => { allStations = data.stations; renderNearby(); }).catch(() => {});
