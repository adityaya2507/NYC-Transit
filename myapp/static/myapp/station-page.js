// One station's page: a live departure board, how to change trains here, exits, the step-free
// way in and its elevators, alerts for its lines, every stop its trains make, and the closest
// other stations with walking times. (How whole lines are running lives on the Lines page.)

import { signIn } from "./auth.js";
import { LINE_COLORS, accessibilityText, alertPreview, bullet, el, equipmentReport, icon, longName, routeText, saveControl, shortName, statusWord } from "./components.js";
import { isStationSaved, loadFavorites, onFavoritesChange, stationPending, toggleStation } from "./favorites.js";
import { nearest, severity, walkMinutes } from "./geo.js";
import { getLang, locale, t } from "./i18n.js";
import { getJSON, initShell, markReady, toast, when as formatWhen } from "./shell.js";
import { stationAlerts, stationOutages } from "./stations.js";
import { exitList, getArrivals, lineBadge } from "./trip.js";
import { readAloudButton, spokenText } from "./a11y.js";
import { departureStatusText } from "./departure-board.js";

const L = window.L;
const REFRESH_MS = 60 * 1000;
const ARRIVALS_REFRESH_MS = 30 * 1000; // the MTA updates train positions about this often
const COUNTDOWN_TICK_MS = 15 * 1000; // countdowns move between refreshes
const BOARD_ROWS = 6; // trains shown each way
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
  // Each bullet opens that line's dashboard (live route, departures, reliability).
  $("sign-lines").replaceChildren(...station.lines.map((r) => {
    const a = document.createElement("a");
    a.href = `/lines/${encodeURIComponent(r)}/`;
    a.className = "sign-line-link";
    a.setAttribute("aria-label", longName(r));
    a.append(bullet(r));
    return a;
  }));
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

/** Only lines with a problem get a chip (each links to the Lines page); good service stays quiet. */
function renderLines() {
  const chips = station.lines.filter((route) => severity(statuses[route]?.status) !== "good").map((route) => {
    const status = statuses[route]?.status;
    const link = el("a", `board-chip ${severity(status)}`);
    link.href = `/lines/${encodeURIComponent(route)}/`;
    link.append(bullet(route, "small"), el("span", null, statusWord(status)));
    link.setAttribute("aria-label", t("line.showDetails", { name: longName(route), status: statusWord(status) }));
    return link;
  });
  $("line-status").replaceChildren(...chips);
  $("line-status").hidden = !chips.length;
}

// ---------- changing trains ----------

function renderTransfers() {
  const list = station.transfers || [];
  $("transfers-panel").hidden = !list.length;
  if (!list.length) return;
  const items = list.map((x) => {
    const row = el("a", "transfer-row");
    row.href = `/station/${encodeURIComponent(x.id)}/`;
    const lines = el("span", "station-lines");
    x.lines.forEach((r) => lines.append(bullet(r, "small")));
    const text = el("span", "transfer-text");
    text.append(el("strong", null, x.same_name ? t("station.otherPlatform", { lines: x.lines.map(shortName).join(" ") }) : x.name));
    const how = [t("station.walkInside", { min: x.minutes })];
    if (x.ada === "full" && station.accessibility === "ADA accessible") how.push(t("station.stepFreeChange"));
    else if (x.ada !== "full") how.push(t("station.noStepFreeChange"));
    text.append(el("span", "meta", how.join(" · ")));
    row.append(lines, text, icon("chevron-right"));
    return row;
  });
  $("transfers").replaceChildren(el("p", "meta", t("station.transfersIntro")), ...items);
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
  heading.append(document.createTextNode(t("station.accessTitle")));
  card.replaceChildren(heading, el("p", null, accessibilityText(station.accessibility)));
  if (station.accessibility_notes) card.append(el("p", "meta", station.accessibility_notes));
  if (equipmentWarning) card.append(el("p", "data-warning", equipmentWarning));
  const reports = stationOutages(outages, station);
  for (const [upcoming, title] of [[false, t("access.current")], [true, t("access.scheduled")]]) {
    const items = reports.filter((o) => Boolean(o.upcoming) === upcoming);
    card.append(el("h3", null, title), ...(items.length ? items.map((o) => equipmentReport(o, when)) : [el("p", "empty", t("access.none"))]));
  }
  const lifts = (exits || []).filter((e) => e.kind === "elevator" || e.kind === "ramp");
  if (lifts.length || exits) {
    card.append(el("h3", null, t("station.stepFreeIn")));
    if (lifts.length) {
      const list = el("ul", "access-ways");
      lifts.slice(0, 4).forEach((e) => list.append(el("li", null,
        `${t(e.kind === "ramp" ? "station.ramp" : "station.elevatorAt")} ${e.streets ? t("exit.corner", { corner: e.corner, streets: e.streets }) : t("exit.side", { corner: e.corner })}`)));
      card.append(list);
    } else {
      card.append(el("p", "empty", t("station.noStepFreeEntrance")));
    }
    const stepFreeChanges = (station.transfers || []).filter((x) => x.ada === "full");
    if (stepFreeChanges.length && station.accessibility === "ADA accessible") {
      card.append(el("p", "meta", t("station.stepFreeChanges", { lines: [...new Set(stepFreeChanges.flatMap((x) => x.lines.map(shortName)))].join(" ") })));
    }
  }
  card.append(el("p", "meta", t("access.disclaimer")));
}

// ---------- nearby ----------

function renderNearby() {
  if (!allStations.length) return;
  // Platforms you can reach inside the station are under "Changing trains here", not here.
  const inside = new Set((station.transfers || []).map((x) => x.id));
  const close = nearest(allStations.filter((s) => !inside.has(s.id)), station, NEARBY_COUNT, station.id);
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
  renderAccess();
}

async function loadTrainStops() {
  await Promise.all(station.lines.map(async (route) => {
    try { lineStops.set(route, await getJSON(`/api/line/${encodeURIComponent(route)}/`)); } catch (_) { /* leave it loading */ }
  }));
  renderTrainStops();
}

function countdown(at) {
  const minutes = Math.max(0, Math.round((at * 1000 - Date.now()) / 60000));
  return minutes === 0 ? t("arrivals.now") : t("trip.min", { min: minutes });
}

/** The departure board: each direction, its next trains with destination, countdown and time. */
function renderArrivals() {
  if (!arrivals && !arrivalsFailed) return;
  if (arrivalsFailed || !arrivals?.available) {
    const box = el("div", "card-error");
    box.append(icon("cloud-off"), el("p", null, t("arrivals.unavailable")));
    const retry = el("button", "btn small", t("home.retry"));
    retry.type = "button";
    retry.addEventListener("click", loadArrivals);
    box.append(retry);
    $("arrivals").replaceChildren(box);
    $("arrivals-updated").textContent = "";
    delete $("arrivals-updated").dataset.freshness;
    return;
  }
  const board = el("div", "board");
  for (const direction of ["N", "S"]) {
    const trains = (arrivals.arrivals[direction] || []).filter((a) => a.at * 1000 > Date.now() - 60000).slice(0, BOARD_ROWS);
    const column = el("section", "board-dir");
    const toward = [...new Set(trains.map((a) => a.toward))].slice(0, 2).join(" / ");
    const title = toward ? t("arrivals.toward", { place: toward }) : t(direction === "N" ? "arrivals.north" : "arrivals.south");
    column.setAttribute("aria-label", title);
    column.append(el("h3", "board-dir-title", t(direction === "N" ? "arrivals.north" : "arrivals.south")));
    if (!trains.length) column.append(el("p", "empty", t("arrivals.none")));
    const list = el("ol", "board-rows");
    trains.forEach((a, i) => {
      const li = el("li", `board-row${i === 0 ? " next" : ""}`);
      const time = new Date(a.at * 1000).toLocaleTimeString(locale(), { hour: "numeric", minute: "2-digit" });
      const due = el("strong", "board-due", countdown(a.at));
      due.dataset.at = String(a.at);
      li.append(lineBadge(a.route, statuses), el("span", "board-to", a.toward), due, el("span", "board-time", time));
      list.append(li);
    });
    column.append(list);
    board.append(column);
  }
  $("arrivals").replaceChildren(board,
    readAloudButton(() => `${station.name}. ${t("arrivals.title")}. ${spokenText($("arrivals"))}`));
  const status = departureStatusText(arrivals, t, locale());
  $("arrivals-updated").textContent = status.text;
  $("arrivals-updated").dataset.freshness = status.state;
}

function tickCountdowns() {
  document.querySelectorAll(".board-due[data-at]").forEach((node) => { node.textContent = countdown(Number(node.dataset.at)); });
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
  renderTransfers();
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
  if (alertData) {
    // Alerts that name this station come first.
    const name = station.name.toLowerCase();
    alerts = stationAlerts(alertData.alerts, station)
      .sort((a, b) => Number(!(a.header || "").toLowerCase().includes(name)) - Number(!(b.header || "").toLowerCase().includes(name)));
  }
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
setInterval(() => { if (!document.hidden) loadArrivals(); }, ARRIVALS_REFRESH_MS);
setInterval(tickCountdowns, COUNTDOWN_TICK_MS);
setTimeout(markReady, 15000);
getJSON("/api/map/").then((data) => { allStations = data.stations; renderNearby(); }).catch(() => {});
