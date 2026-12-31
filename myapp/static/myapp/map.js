// The live subway map: every line in its color, glowing red or amber where there's a
// problem, and every station colored by how its lines are doing.
//   /api/map/        stations with coordinates + line shapes (from the bundled catalog)
//   /api/status/     one status per line
//   /api/elevators/  elevator/escalator outages
//   /api/line/<r>/   every stop on a line, in order (when you tap a line)
//   /api/trip/       directions between two stations (trip.js)

import { BUS_COLOR, iconUrl, LINE_COLORS, LINE_ORDER, LIRR_LINES, MNR_LINES, accessibilityText, bullet, el, icon, isLirr, isMnr, isRail, longName, railLineHidden, railSwitchFor, routeText, statusWord } from "./components.js";
import { elevatorsOutAt, nearest, severity, stationSeverity, walkMinutes } from "./geo.js";
import { compareOrder } from "./compare-routes.js";
import { duration, locale, t, tn } from "./i18n.js";
import { getJSON, initShell, markReady, toast } from "./shell.js";
import { searchStations } from "./stations.js";
import { isDark, onThemeChange, readAloudButton, spokenText } from "./a11y.js";
import {
  arrivalsBoard, clearCommute, planBetween, firstRide, getArrivals, departuresFor, loadCommute, loadDepartures,
  optionCard, optionSteps, saveCommute, exitList, isTimed, lineBadge, clockText, firstWait,
  notOnlyTrains, routeSummary, tripTimes, bestAtLabels, routingPrefs, savePlan, savedPlan, savedPlans, savedPlanSuits,
  stepFreeNotes, markOfflineSavedPlan, savedStepFree,
} from "./trip.js";
import { nextNyAt, nyDateTimeText, nyDayKey, nyInputValue } from "./ny-time.js";
import { createTrainLayer, trainCountText } from "./live-trains.js";
import { createBikeLayer, createBusLayer, createStopLayer, createEntranceLayer, createFerryLayer, savedLayers, saveLayers, createNycFerryLayer } from "./map-layers.js";
import { clearJourney, loadJourney, runJourney } from "./journey.js";
import { arrivalOf, distanceText, fetchWalk, isStreetWalk, walkCard, walkForLeg, walkOption } from "./walk.js";
import { savedNav, startNavigation } from "./nav-live.js";
import {
  SHEET_PEEK_PX,
  SHEET_STOPS,
  chooseSnapStop,
  clampSheetHeight,
  shouldExpandSheetForSearch,
  computeSheetPeekPx,
  computeSheetStops,
  countVisibleTrains,
  createSheetDragState,
  isCoreCityStation,
  nextKeyboardStop,
} from "./sheet-logic.js";
import { distanceM, navStages } from "./nav-core.js";
import { kindIcon, nearbyPicker, reverseGeocode, walkText } from "./nearby.js";
import { attachPlaceSearch } from "./place-search.js";
import { buildShareUrl, isStepFreeLinkOverride, navSettings, openNavSettings, resolveInitialStepFree, saveNavSettings } from "./nav-settings.js";
import "./i18n-nav.js";
import { addRecentTrip, getPlaces, getPrefs, planUrl, recentTrips, recordLines } from "./places.js";
import { parseRequest } from "./assistant.js";
import { openFeedback, track } from "./feedback.js";

const L = window.L;
const NYC_CENTER = [40.73, -73.94];
const START_ZOOM = 11;
const FOCUS_ZOOM = 15;
const MIN_ZOOM = 10;
const MAX_ZOOM = 18;
const REFRESH_MS = 60 * 1000;
const MAX_RESULTS = 8;
const NEAR_COUNT = 5;
const LINE_WEIGHT = 4;
const CASING_EXTRA = 3; // the outline around each line: map-colored, or red/amber when it has a problem
const LABEL_MIN_ZOOM = 11; // line bullets at each end of a line from this zoom in
const DIM_OPACITY = 0.18;
const TRIP_WEIGHT = 7;
const SMALL_ZOOM_WEIGHT = 3;
// Lines that share tracks are drawn side by side instead of on top of each other:
// each line in a group gets its own lane, this many pixels apart.
const TRUNK_GROUPS = [["1", "2", "3"], ["4", "5", "6"], ["A", "C", "E"], ["B", "D", "F", "M"], ["N", "Q", "R", "W"], ["J", "Z"]];
const LANE = Object.fromEntries(TRUNK_GROUPS.flatMap((g) => g.map((r, i) => [r, i - (g.length - 1) / 2])));
// One lane = one line plus a hair of space, so lines that share a track never overlap.
const laneGapPx = (weight) => weight + 1.5;
// OpenStreetMap's own tiles: free, no key. Dark mode darkens them with a CSS filter (site.css).
const TILE_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
const ATTRIBUTION = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors';
const STEP_FREE = "ADA accessible";
const MOBILE = "(max-width: 760px)";

const $ = (id) => document.getElementById(id);
// One page, two jobs: /map/ ("map") explores the network, /plan/ ("plan") plans a trip.
const MODE = document.body.dataset.page === "plan" ? "plan" : "map";
/** Show the trip planner (always on /plan/; on /map/ once a trip is under way). */
function setTripping(on) {
  if (on || MODE === "plan") document.body.dataset.tripping = "1";
  else delete document.body.dataset.tripping;
}

let stations = [];
let byId = new Map();
let paths = {};
let shapes = {}; // route -> [[[lat, lon], ...], ...] real track shapes
const lineCache = new Map(); // route -> /api/line/ data
const stopsClosed = new Set(); // lines whose stop dropdown the rider closed
let alerts = [];
const tripModes = new Set(["subway"]); // what trips may ride: "subway", "lirr"
let travelMode = "transit"; // "transit" (subway + walking) or "walk" (walking only)
const WALK_COMPARE_MAX_M = 5000; // further than this, walking isn't offered
const WALK_FASTER_SLACK_S = 60; // walking wins ties within a minute (no waiting, no fare)
let navigation = null;
let nearbyCenter = null; // a spot picked on the map for "What's nearby"
let openWalkWhenPlanned = false; // picked a nearby place: show its walking directions straight away
let picker = null;
const tripExclude = new Set(); // lines to avoid
let tripFrom = null; // {id, name} or {here: {lat, lon}}
let tripTo = null;
let tripResult = null;
let tripOption = null; // the option being shown step by step
let tripPreview = null;
let fittedFor = null;
const shownTrip = () => tripOption || tripPreview; // what the map highlights (other lines dimmed) // with the list showing: the option drawn on the map (top one, or the one hovered)
let tripDepartures = {};
const tripLayer = L.layerGroup();
let statuses = {};
let outages = [];
let focusLine = null;
let openStationId = null;
let youAreHere = null;
let map;
let tiles;
let dimRenderer; // faded lines go on their own layer, faded as a whole, so overlapping ones don't add up
const linesLayer = L.layerGroup();
const labelsLayer = L.layerGroup();
const stationsLayer = L.layerGroup();
const markers = new Map(); // station id -> circle marker
const TRAINS_KEY = "nyc-transit-show-trains";
const STATION_REFRESH_MS = 30 * 1000;
const COUNTDOWN_TICK_MS = 10 * 1000;
let trainLayer = null;
const layersState = savedLayers();
let busLayer = null;
let stopLayer = null;
let entranceLayer = null;
let ferryLayer = null;
let nycFerryLayer = null;
let journey = null; // the running journey (journey.js), if any
let journeyDot = null;
let stationPanel = null; // {id, timers}
const PLAN_DEDUPE_MS = 2000; // the same trip asked twice in a row (two change events) is planned once
let lastPlan = { key: "", at: 0 };
let reconnected = false; // the connection came back, and the plan shown may still be the saved one
let planSeq = 0;

const cssVar = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
const lineSeverity = (route) => severity(statuses[route]?.status);
const reducedMotion = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

// ---------- drawing ----------

const LIRR_ORDER = Object.keys(LIRR_LINES);
const MNR_ORDER = Object.keys(MNR_LINES);
const showLirr = () => $("show-lirr").checked;
const showMnr = () => $("show-mnr")?.checked;
const RAIL_KINDS = new Set(["lirr", "mnr"]);
const isRailStation = (station) => RAIL_KINDS.has(station?.kind);
const railShown = (kind) => (kind === "mnr" ? showMnr() : showLirr());
const railHidden = (route, inTrip = false) => railLineHidden(route, { showLirr: showLirr(), showMnr: showMnr(), focusLine, inTrip });
const lineLabel = (route) => (isRail(route) ? longName(route) : `${longName(route)}: ${statusWord(statuses[route]?.status)}`);

function lineVisible(route) {
  if (railHidden(route)) return false;
  if (focusLine) return route === focusLine;
  if ($("only-problems").checked) return lineSeverity(route) !== "good";
  return true;
}

/** Shift a line sideways by `px` screen pixels (so lines sharing a track sit side by side). */
function offsetLine(points, px) {
  if (!px || points.length < 2) return points;
  const xy = points.map((p) => map.latLngToLayerPoint(p));
  return xy.map((p, i) => {
    const a = xy[Math.max(0, i - 1)];
    const b = xy[Math.min(xy.length - 1, i + 1)];
    const dx = b.x - a.x;
    const dy = b.y - a.y;
    const length = Math.hypot(dx, dy) || 1;
    return map.layerPointToLatLng(L.point(p.x - (dy / length) * px, p.y + (dx / length) * px));
  });
}

function stretchesFor(route) {
  if (shapes[route]) return shapes[route];
  return (paths[route] || []).map((stretch) => stretch.map((id) => byId.get(id)).filter(Boolean).map((s) => [s.lat, s.lon]));
}

function drawLines() {
  linesLayer.clearLayers();
  labelsLayer.clearLayers();
  const outline = { good: cssVar("--surface"), info: cssVar("--surface"), bad: cssVar("--bad"), planned: cssVar("--planned-mark") };
  const zoom = map.getZoom();
  const weight = lineWeight(zoom);
  const routes = [...new Set([...Object.keys(paths), ...Object.keys(shapes)])];
  const drawn = [];
  for (const route of routes) {
    if (railHidden(route, Boolean(shownTrip()))) continue; // a railroad switched off: not drawn at all (no tooltip, no click)
    const visible = lineVisible(route) && !shownTrip();
    stretchesFor(route).forEach((stretch, i) => {
      drawn.push({ route, visible, main: i === 0, points: offsetLine(stretch, (LANE[route] || 0) * laneGapPx(weight)) });
    });
  }
  // Outlines first (all of them), then the colored lines on top, so a neighbour's
  // outline never covers a line. Problem lines get a red or amber outline.
  for (const { route, visible, points } of drawn) {
    if (!visible) continue;
    L.polyline(points, { color: outline[lineSeverity(route)], weight: weight + (zoom >= 13 ? CASING_EXTRA : 1.5), opacity: 1, interactive: false, lineCap: "round", lineJoin: "round" }).addTo(linesLayer);
  }
  for (const { route, visible, points } of drawn) {
    const line = L.polyline(points, {
      color: LINE_COLORS[route] || "#808183",
      weight,
      opacity: 1,
      ...(visible ? {} : { renderer: dimRenderer }),
      interactive: !shownTrip(),
      bubblingMouseEvents: false, // a click on a line is about the line, not "directions to here"
      lineCap: "round",
      lineJoin: "round",
    });
    if (!shownTrip()) {
      line.bindTooltip(lineLabel(route), { sticky: true });
      line.on("click", () => setFocus(focusLine === route ? null : route));
    }
    line.addTo(linesLayer);
  }
  if (zoom >= LABEL_MIN_ZOOM && !shownTrip()) drawLineLabels(drawn.filter((d) => d.visible));
}

/** A line bullet at each end of every line, so you can tell which line is which. */
function drawLineLabels(drawn) {
  const placed = [];
  for (const { route, points, main } of drawn) {
    if (isRail(route) && !main) continue; // short trips (Great Neck, say) don't get their own bullet
    // Railroad lines all start in the city (Penn, Grand Central), so only their far end gets a bullet.
    for (const end of isRail(route) ? [points[points.length - 1]] : [points[0], points[points.length - 1]]) {
      const at = L.latLng(end);
      const spot = map.latLngToLayerPoint(at);
      // Don't stack bullets on top of each other where several lines end together.
      if (placed.some((p) => p.route === route && p.spot.distanceTo(spot) < 40)) continue;
      const nudge = placed.filter((p) => p.spot.distanceTo(spot) < 18).length;
      placed.push({ route, spot });
      const html = bullet(route, "map-label");
      const marker = L.marker(at, {
        icon: L.divIcon({ className: "line-label", html: html.outerHTML, iconSize: [20, 20], iconAnchor: [10 - nudge * 22, 10] }),
        keyboard: false,
        title: longName(route),
      });
      marker.on("click", () => setFocus(focusLine === route ? null : route));
      marker.addTo(labelsLayer);
    }
  }
}

/** Lines thin out as you zoom out, so the city-wide view stays a map, not a tangle. */
function lineWeight(zoom) {
  return zoom >= 15 ? LINE_WEIGHT + 1 : zoom >= 13 ? LINE_WEIGHT : zoom >= 12 ? SMALL_ZOOM_WEIGHT : zoom >= 11 ? 2 : 1.5;
}

function stationRadius() {
  const zoom = map.getZoom();
  return zoom >= 15 ? 7 : zoom >= 13 ? 5 : zoom >= 12 ? 3.5 : 3;
}

/** Zoomed out, only the big interchanges get a dot; zoom in and the rest appear. A station on
 *  your trip, on a line you picked, or with a problem always shows. */
function stationShownAtZoom(station, zoom) {
  if (zoom >= 13) return true;
  const lines = station.lines.length;
  return zoom >= 12 ? lines >= 2 : lines >= 4;
}

function stationStyle(station) {
  const kind = stationSeverity(station, statuses);
  const stepFree = $("step-free").checked && station.accessibility === STEP_FREE;
  const onFocus = shownTrip() ? tripStations().has(station.id) : !focusLine || station.lines.includes(focusLine);
  const onVisible = station.lines.some(lineVisible);
  const shown = onFocus && onVisible;
  if (isRailStation(station) && !railShown(station.kind) && !shown) return { radius: 0, opacity: 0, fillOpacity: 0 };
  // A problem shows on the line's own outline (red/amber), so it doesn't pin every station on that line.
  const pinned = (shownTrip() && tripStations().has(station.id)) || (focusLine && station.lines.includes(focusLine));
  // Route preview: only the journey's own stations, unless the rider asked for the rest.
  if (shownTrip() && !pinned && !showContext) return { radius: 0, opacity: 0, fillOpacity: 0, weight: 0 };
  if (!pinned && !stationShownAtZoom(station, map.getZoom())) return { radius: 0, opacity: 0, fillOpacity: 0, weight: 0 };
  const stroke = kind === "bad" ? cssVar("--bad") : kind === "planned" ? cssVar("--planned-mark") : stepFree ? cssVar("--accent") : cssVar("--ink");
  return {
    radius: stationRadius() + (kind === "good" ? 0 : 1),
    color: stroke,
    weight: kind === "good" && !stepFree ? 1.5 : 2.5,
    fillColor: stepFree ? cssVar("--accent") : cssVar("--surface"),
    fillOpacity: shown ? 1 : 0.25,
    opacity: shown ? 1 : 0.2,
  };
}

function drawStations() {
  if (!markers.size) {
    for (const station of stations) {
      const marker = L.circleMarker([station.lat, station.lon], { ...stationStyle(station), bubblingMouseEvents: false });
      marker.bindTooltip(station.name, { direction: "top", offset: [0, -6] });
      if (isRailStation(station)) {
        marker.bindPopup(() => popupFor(station), { maxWidth: 300 });
        marker.on("popupopen", () => { openStationId = station.id; });
        marker.on("popupclose", () => { if (openStationId === station.id) openStationId = null; });
      } else {
        marker.on("click", () => showStationPanel(station));
      }
      marker.addTo(stationsLayer);
      markers.set(station.id, marker);
    }
  } else {
    stations.forEach((s) => markers.get(s.id).setStyle(stationStyle(s)));
  }
}

/** Explore (the network), preview (one journey, the rest faded) or nav (navigating). */
function setMapMode() {
  const mode = navigation ? "nav" : shownTrip() ? "preview" : "explore";
  const changed = document.body.dataset.mapMode !== mode;
  document.body.dataset.mapMode = mode;
  document.body.classList.toggle("show-context", showContext);
  map?.getPane("dimmed") && (map.getPane("dimmed").style.opacity = String(mode === "explore" ? DIM_OPACITY : showContext ? 0.4 : 0.1));
  // Live buses, bus stops and entrances crowd a journey: off while previewing unless asked for.
  const quiet = mode !== "explore" && !showContext;
  busLayer?.set(!quiet && !!layersState.buses);
  stopLayer?.set(!quiet && !!layersState.stops);
  entranceLayer?.set(!quiet && !!layersState.entrances);
  const toggle = document.getElementById("map-context-btn");
  if (toggle) {
    toggle.hidden = mode !== "preview";
    toggle.setAttribute("aria-pressed", String(showContext));
    toggle.title = toggle.getAttribute("aria-label");
  }
  const whole = document.getElementById("map-whole-btn");
  if (whole) whole.hidden = mode !== "preview";
  if (changed && mode === "explore") highlightLayer.clearLayers();
}

let lastTrainUpdate = { count: 0, ok: false };

function trainRouteVisible(route) {
  return shownTrip()
    ? !navigation && (showContext || shownTrip().legs.some((l) => l.kind === "ride" && l.route === route))
    : lineVisible(route);
}

function updateTrainStatus() {
  if (!trainLayer || !trainLayer.isOn()) return;
  const shown = countVisibleTrains(trainLayer.trains(), trainRouteVisible, lastTrainUpdate.ok, lastTrainUpdate.count);
  $("trains-status").textContent = !lastTrainUpdate.ok
    ? t("trains.unavailable")
    : map.getZoom() < 11 ? `${trainCountText(shown)} · ${t("trains.zoomToSee")}` : trainCountText(shown);
}

function redraw() {
  if (!map) return;
  setMapMode();
  trainLayer?.refresh();
  updateTrainStatus();
  drawLines();
  drawStations();
  if (openStationId && !isRailStation(byId.get(openStationId))) markers.get(openStationId)?.setPopupContent(popupFor(byId.get(openStationId)));
  drawTrip();
}

// ---------- station popup ----------

function directionButtons(station) {
  const directions = el("div", "popup-actions");
  for (const [key, set] of [["trip.fromHere", setTripFrom], ["trip.toHere", setTripTo]]) {
    const button = el("button", "btn small", t(key));
    button.type = "button";
    button.addEventListener("click", () => { map.closePopup(); closeStationPanel(); set({ id: station.id, name: station.name }); setPanel(true); });
    directions.append(button);
  }
  return directions;
}

function lirrPopup(station) {
  const box = el("div", "popup");
  box.append(el("h3", null, station.name), el("p", "meta", t(station.kind === "mnr" ? "mnr.station" : "lirr.station")));
  const lines = el("div", "popup-lines");
  station.lines.forEach((route) => {
    const row = el("div", "popup-line");
    row.append(bullet(route), el("span", "good", (LIRR_LINES[route] || MNR_LINES[route])?.[0] || route));
    lines.append(row);
  });
  box.append(lines);
  if (station.subway?.length) {
    const change = el("p", "meta");
    change.append(document.createTextNode(`${t("lirr.subway")} `));
    station.subway.forEach((r) => change.append(bullet(r, "small")));
    box.append(change);
  }
  box.append(el("p", "meta", accessibilityText(station.accessibility)));
  const live = el("div", "popup-arrivals");
  live.append(el("p", "meta", t("map.loading")));
  box.append(live, directionButtons(station));
  getArrivals(station.id)
    .then((data) => live.replaceChildren(el("h4", null, t("arrivals.title")), arrivalsBoard(data, statuses)))
    .catch(() => live.replaceChildren(el("p", "empty", t("arrivals.unavailable"))));
  return box;
}

function popupFor(station) {
  if (isRailStation(station)) return lirrPopup(station);
  const box = el("div", "popup");
  box.append(el("h3", null, station.name), el("p", "meta", station.borough));
  const lines = el("div", "popup-lines");
  station.lines.forEach((route) => {
    const row = el("div", "popup-line");
    row.append(bullet(route), el("span", lineSeverity(route), statusWord(statuses[route]?.status)));
    lines.append(row);
  });
  box.append(lines, el("p", "meta", accessibilityText(station.accessibility)));
  const out = elevatorsOutAt(station, outages);
  if (out) box.append(el("p", "bad", tn("elevatorsOut", out)));
  const link = el("a", "btn primary");
  link.href = `/station/${encodeURIComponent(station.id)}/`;
  link.append(document.createTextNode(t("map.openStation")), icon("chevron-right"));
  box.append(link, directionButtons(station));
  return box;
}

function openStation(station) {
  const marker = markers.get(station.id);
  map.flyTo([station.lat, station.lon], Math.max(map.getZoom(), FOCUS_ZOOM), { duration: reducedMotion() ? 0 : 0.8 });
  if (isRailStation(station)) {
    map.once("moveend", () => marker.openPopup());
    if (window.matchMedia(MOBILE).matches) setPanel(false);
    return;
  }
  showStationPanel(station, false);
}

// ---------- station panel: live departures, lines, elevators, exits, alerts ----------

function countdownList(data) {
  const box = el("div", "departures");
  if (!data.available) {
    box.append(el("p", "empty", t("arrivals.unavailable")));
    return box;
  }
  for (const direction of ["N", "S"]) {
    const trains = (data.arrivals[direction] || []).slice(0, 5);
    const column = el("section", "departure-dir");
    const toward = [...new Set(trains.map((a) => a.toward))].slice(0, 2).join(" / ");
    column.append(el("h4", null, toward ? t("arrivals.toward", { place: toward }) : t(direction === "N" ? "arrivals.north" : "arrivals.south")));
    if (!trains.length) column.append(el("p", "empty", t("arrivals.none")));
    const list = el("ul", "departure-list");
    trains.forEach((a) => {
      const li = el("li");
      const minutes = Math.max(0, Math.round((a.at * 1000 - Date.now()) / 60000));
      const count = el("strong", `countdown${minutes <= 1 ? " soon" : ""}`, minutes === 0 ? t("arrivals.now") : t("trip.min", { min: minutes }));
      count.dataset.at = a.at;
      li.append(lineBadge(a.route, statuses), el("span", "arrivals-to", a.toward), count);
      list.append(li);
    });
    column.append(list);
    box.append(column);
  }
  return box;
}

/** "4:30 PM" today, or "Tue 4:30 PM" another day. */
function backText(iso) {
  const when = new Date(iso);
  const sameDay = nyDayKey(when) === nyDayKey(new Date());
  return sameDay ? clockText(when) : nyDateTimeText(when, document.documentElement.lang || locale(), { weekday: "short", hour: "numeric", minute: "2-digit" });
}

function tickCountdowns() {
  document.querySelectorAll("#station-panel .countdown").forEach((node) => {
    const minutes = Math.max(0, Math.round((Number(node.dataset.at) * 1000 - Date.now()) / 60000));
    node.textContent = minutes === 0 ? t("arrivals.now") : t("trip.min", { min: minutes });
    node.classList.toggle("soon", minutes <= 1);
  });
}

function closeStationPanel() {
  if (!stationPanel) return;
  stationPanel.timers.forEach(clearInterval);
  markers.get(stationPanel.id)?.setStyle(stationStyle(byId.get(stationPanel.id)));
  stationPanel = null;
  setStationUrl(null);
  $("station-panel").hidden = true;
  showPanelSection();
}

/** Which part of the panel shows: a station, a journey, a trip's steps, or search + directions. */
function showPanelSection() {
  const station = Boolean(stationPanel);
  const travelling = Boolean(journey) && !station;
  $("station-panel").hidden = !station;
  $("journey").hidden = !travelling;
  $("trip-detail").hidden = true; // the chosen way now shows inside the planner (route preview)
  $("trip-planner").hidden = station || travelling;
  $("explore").hidden = station || travelling || Boolean(tripResult);
}

function setStationUrl(id) {
  const url = new URL(window.location.href);
  if (id) url.searchParams.set("station", id); else url.searchParams.delete("station");
  window.history.replaceState(null, "", url);
}

function showStationPanel(station, fly = true) {
  if (stationPanel) stationPanel.timers.forEach(clearInterval);
  stationPanel = { id: station.id, timers: [] };
  setStationUrl(station.id); // a link to the map with this station open
  showPanelSection();
  $("map-panel-body").scrollTop = 0;
  setPanel(true);
  markers.get(station.id)?.setStyle({ ...stationStyle(station), weight: 4, radius: stationRadius() + 3 });
  if (fly && map.getZoom() < FOCUS_ZOOM - 1) map.flyTo([station.lat, station.lon], FOCUS_ZOOM - 1, { duration: reducedMotion() ? 0 : 0.6 });
  const body = $("station-panel-body");
  const head = el("div", "station-head");
  const title = el("h2", "station-title", station.name);
  title.id = "station-panel-title";
  head.append(title, el("p", "meta", station.borough));
  const lines = el("div", "station-line-status");
  station.lines.forEach((route) => {
    const row = el("span", `line-status ${lineSeverity(route)}`);
    row.append(bullet(route), el("span", null, statusWord(statuses[route]?.status)));
    lines.append(row);
  });
  head.append(lines, directionButtons(station));
  const live = el("section", "station-section");
  const liveHead = el("div", "station-section-head");
  const updated = el("span", "meta");
  liveHead.append(el("h3", null, t("station.departures")), updated);
  const board = el("div");
  board.append(el("div", "skeleton skeleton-card"));
  live.append(liveHead, board, el("p", "meta", t("station.liveNote")));
  const access = el("section", "station-section");
  access.append(el("h3", null, t("station.accessTitle")));
  access.append(el("p", "meta", accessibilityText(station.accessibility)));
  const out = outages.filter((o) => !o.upcoming && (station.outage_names || [station.name]).includes(o.station) && o.lines.some((r) => station.lines.includes(r)));
  if (out.length) {
    const list = el("ul", "outage-list");
    out.forEach((o) => {
      const li = el("li", "bad");
      li.append(icon("triangle-alert"), document.createTextNode(` ${o.type}: ${o.serving || o.equipment}${o.back ? ` · ${t("station.backAt", { time: backText(o.back) })}` : ""}`));
      list.append(li);
    });
    access.append(list);
  } else {
    access.append(el("p", "good", t("station.elevatorsOk")));
  }
  const lineAlerts = alerts.filter((a) => a.active && a.routes.some((r) => station.lines.includes(r)));
  const alertBox = el("section", "station-section");
  alertBox.append(el("h3", null, t("station.alerts")));
  if (!lineAlerts.length) alertBox.append(el("p", "meta", t("station.noAlerts")));
  lineAlerts.slice(0, 4).forEach((a) => {
    const item = el("details", "station-alert");
    const summary = el("summary");
    a.routes.filter((r) => station.lines.includes(r)).forEach((r) => summary.append(bullet(r, "small")));
    summary.append(routeText(a.header));
    item.append(summary);
    if (a.description) item.append(el("p", "meta", a.description));
    alertBox.append(item);
  });
  const exits = el("section", "station-section");
  const full = el("a", "btn");
  full.href = `/station/${encodeURIComponent(station.id)}/`;
  full.append(document.createTextNode(t("station.fullPage")), icon("chevron-right"));
  body.replaceChildren(head, live, access, alertBox, exits, full);

  const refresh = async () => {
    try {
      const data = await getArrivals(station.id);
      if (stationPanel?.id !== station.id) return;
      board.replaceChildren(countdownList(data));
      updated.textContent = t("station.updated", { time: clockText(new Date(data.updated * 1000)) });
    } catch (_) {
      if (stationPanel?.id === station.id && !board.querySelector(".departures")) board.replaceChildren(el("p", "empty", t("arrivals.unavailable")));
    }
  };
  refresh();
  stationPanel.timers.push(setInterval(() => { if (!document.hidden) refresh(); }, STATION_REFRESH_MS), setInterval(tickCountdowns, COUNTDOWN_TICK_MS));
  getJSON(`/api/exits/${encodeURIComponent(station.id)}/`).then((data) => {
    if (stationPanel?.id === station.id && data.exits?.length) exits.append(exitList(data.exits, station.name, false));
  }).catch(() => {});
}

// ---------- panel: search, lines, toggles, near me ----------

function stationButton(station, extra) {
  const button = el("button", "station-result");
  button.type = "button";
  button.append(el("strong", null, station.name));
  if (extra) button.append(el("span", "distance", extra));
  const lines = el("span", "station-lines");
  station.lines.forEach((r) => lines.append(bullet(r)));
  button.append(lines);
  button.addEventListener("click", () => openStation(station));
  return button;
}

let searchCollapsedQuery = null;

function renderResults() {
  const query = $("map-query").value.trim();
  if (!query || (searchCollapsedQuery && searchCollapsedQuery !== query)) searchCollapsedQuery = null;
  const results = query ? searchStations(stations, query).slice(0, MAX_RESULTS) : [];
  $("map-results").replaceChildren(
    ...(query && !results.length ? [el("p", "meta", t("station.none"))] : results.map((s) => stationButton(s))),
  );
  if (isPhone()) {
    const stops = sheetStops();
    const target = Math.min(Math.max(sheetPeekPx() + 240, stops[1] || 480), stops[stops.length - 1] || 480);
    if (shouldExpandSheetForSearch({ query, resultCount: results.length, sheetHeight, targetHeight: target, collapsedQuery: searchCollapsedQuery })) {
      setSheet(target);
    }
  }
}

function renderChips() {
  const routes = [...LINE_ORDER.filter((r) => paths[r] || shapes[r]), ...LIRR_ORDER.filter((r) => shapes[r]), ...MNR_ORDER.filter((r) => shapes[r])];
  $("line-chips").replaceChildren(...routes.map((route) => {
    const chip = el("button", `line-chip ${lineSeverity(route)}`);
    chip.type = "button";
    chip.setAttribute("aria-pressed", String(focusLine === route));
    chip.setAttribute("aria-label", lineLabel(route));
    chip.title = lineLabel(route);
    chip.append(bullet(route));
    chip.addEventListener("click", () => setFocus(focusLine === route ? null : route));
    return chip;
  }));
}

function setFocus(route) {
  focusLine = route;
  const url = new URL(window.location.href);
  if (route) url.searchParams.set("line", route); else url.searchParams.delete("line");
  window.history.replaceState(null, "", url);
  renderChips();
  redraw();
  renderLineStops();
  $("line-pick").value = route || "";
  if (route) {
    const points = stations.filter((s) => s.lines.includes(route)).map((s) => [s.lat, s.lon]);
    if (points.length) map.flyToBounds(points, { ...panelPadding(), duration: reducedMotion() ? 0 : 0.8 });
  }
}

// ---------- every stop on the focused line ----------

async function renderLineStops() {
  const box = $("line-stops");
  const route = focusLine;
  if (!route) { box.hidden = true; box.replaceChildren(); return; }
  box.hidden = false;
  if (!lineCache.has(route)) {
    box.replaceChildren(el("p", "meta", t("map.loading")));
    try { lineCache.set(route, await getJSON(`/api/line/${encodeURIComponent(route)}/`)); } catch (_) {
      box.replaceChildren(el("p", "meta", t("line.stopsFailed")));
      return;
    }
    if (focusLine !== route) return; // tapped another line meanwhile
  }
  const data = lineCache.get(route);
  const head = el("summary", "line-stops-head");
  const title = el("span", "section-title");
  title.append(bullet(route), document.createTextNode(` ${t("line.allStops", { n: data.stops.length + data.branches.reduce((n, b) => n + b.stops.length, 0) })}`));
  head.append(title, el("span", "meta", t("line.between", { a: data.south, b: data.north })));
  const list = (stops) => {
    const ol = el("ol", "line-stop-list");
    ol.style.setProperty("--line", LINE_COLORS[route] || "#808183");
    stops.forEach((stop) => {
      const li = el("li");
      const button = el("button", "line-stop");
      button.type = "button";
      button.append(el("span", "line-stop-name", stop.name));
      const others = el("span", "station-lines");
      stop.lines.filter((r) => r !== route).forEach((r) => others.append(bullet(r, "small")));
      button.append(others);
      const station = byId.get(stop.id);
      if (station) button.addEventListener("click", () => openStation(station));
      li.append(button);
      ol.append(li);
    });
    return ol;
  };
  // North end at the top, like a strip map.
  const parts = [head, list([...data.stops].reverse())];
  data.branches.forEach((branch) => {
    parts.push(el("h3", "branch-title", t("line.branch", { place: branch.toward })), list([...branch.stops].reverse()));
  });
  const dropdown = el("details", "line-stops-dropdown");
  dropdown.open = !stopsClosed.has(route);
  dropdown.addEventListener("toggle", () => { if (dropdown.open) stopsClosed.delete(route); else stopsClosed.add(route); });
  dropdown.append(...parts);
  box.replaceChildren(dropdown);
}

function renderLinePicker() {
  const select = $("line-pick");
  const all = el("option", null, t("map.allLines"));
  all.value = "";
  select.replaceChildren(all, ...lineOptionGroups());
  select.value = focusLine || "";
}

// ---------- directions ----------

const tripStations = () => new Set((shownTrip()?.legs || []).flatMap((l) => (l.stops || []).map((s) => s.id).concat(l.to?.id ? [l.to.id] : [])));

// ---------- route preview: the chosen journey drawn on the map ----------

// Buses get one colour of their own (not MTA line colours, and never red, which reads as a
// problem); walking is the app's blue; everything not chosen is grey.
const legColor = (leg) => (leg.mode === "bus" ? BUS_COLOR : leg.mode === "ferry" || leg.mode === "nycferry" ? (leg.color || "#0B4F8A") : LINE_COLORS[leg.route] || "#808183");
let legGeo = []; // leg index -> [[lat, lon], ...] as drawn (walks upgrade to the street route when it arrives)
let showContext = false; // the rider asked to see the rest of the network while previewing
const highlightLayer = L.layerGroup();

/** Bearing in degrees from a to b (for the direction arrows). */
function bearingOf(a, b) {
  const k = Math.PI / 180;
  const y = Math.sin((b[1] - a[1]) * k) * Math.cos(b[0] * k);
  const x = Math.cos(a[0] * k) * Math.sin(b[0] * k) - Math.sin(a[0] * k) * Math.cos(b[0] * k) * Math.cos((b[1] - a[1]) * k);
  return (Math.atan2(y, x) / k + 360) % 360;
}

/** The point a share of the way along a polyline, and the direction there. */
function alongLine(points, share) {
  let total = 0;
  const seg = [];
  for (let i = 1; i < points.length; i += 1) { const d = distanceM({ lat: points[i - 1][0], lon: points[i - 1][1] }, { lat: points[i][0], lon: points[i][1] }); seg.push(d); total += d; }
  let goal = total * share;
  for (let i = 1; i < points.length; i += 1) {
    if (goal <= seg[i - 1] || i === points.length - 1) {
      const f = seg[i - 1] ? Math.min(1, goal / seg[i - 1]) : 0;
      const a = points[i - 1];
      const b = points[i];
      return { at: [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f], bearing: bearingOf(a, b) };
    }
    goal -= seg[i - 1];
  }
  return { at: points[0], bearing: 0 };
}

/** Black or white, whichever reads on this colour (the yellow N/Q/R/W needs black). */
function inkOn(hex) {
  const n = parseInt((hex || "#808183").replace("#", ""), 16);
  const lum = (0.299 * ((n >> 16) & 255) + 0.587 * ((n >> 8) & 255) + 0.114 * (n & 255)) / 255;
  return lum > 0.6 ? "#111" : "#fff";
}
const arrowIcon = (deg, color) => L.divIcon({ className: "", html: `<span class="route-arrow" style="--deg:${Math.round(deg)}deg;--c:${color};--k:${inkOn(color)}"></span>`, iconSize: [18, 18] });

function drawTrip() {
  tripLayer.clearLayers();
  highlightLayer.clearLayers();
  legGeo = [];
  const shown = tripOption || tripPreview; // the chosen option, or the top one
  if (!shown) return;
  const surface = cssVar("--surface");
  const walkBlue = cssVar("--walk") || cssVar("--accent");
  // Other options first, thin and grey, so the chosen one sits on top.
  for (const other of tripResult?.options || []) {
    if (other === shown) continue;
    for (const leg of other.legs) {
      if (leg.kind === "ride" && leg.shape?.length) {
        L.polyline(leg.shape, { pane: "tripPane", color: cssVar("--faint") || "#9AA0A6", weight: 4, opacity: 0.55, interactive: false, lineCap: "round", lineJoin: "round" }).addTo(tripLayer);
      }
    }
  }
  const rides = shown.legs.filter((l) => l.kind === "ride");
  shown.legs.forEach((leg, i) => {
    if (leg.kind === "walk" && layersState.walks && Number.isFinite(leg.from?.lat) && Number.isFinite(leg.to?.lat)) {
      const straight = [[leg.from.lat, leg.from.lon], [leg.to.lat, leg.to.lon]];
      legGeo[i] = straight;
      // Until the walking router answers, a dotted guide; then the street route, solid.
      // Walking is drawn as a chain of blue dots (so it never looks like a blue rail line, e.g. the
      // LIRR Port Jefferson Branch); until the walking router answers, a thin grey dashed guide.
      const casing = L.polyline(straight, { pane: "tripPane", color: surface, weight: 10, opacity: 0, dashArray: "0.1 11", interactive: false, lineCap: "round", lineJoin: "round" }).addTo(tripLayer);
      const line = L.polyline(straight, { pane: "tripPane", color: cssVar("--muted") || "#80868B", weight: 3, opacity: 0.8, dashArray: "6 7", lineCap: "round", lineJoin: "round", interactive: false }).addTo(tripLayer);
      if (isStreetWalk(leg)) {
        const drawnFor = shown;
        walkForLeg(leg).then((route) => {
          if ((tripOption || tripPreview) !== drawnFor || route.estimated || !(route.geometry?.length > 1)) return;
          legGeo[i] = route.geometry;
          casing.setLatLngs(route.geometry).setStyle({ opacity: 1 });
          line.setLatLngs(route.geometry).setStyle({ color: walkBlue, weight: 6, dashArray: "0.1 11", opacity: 1 });
        }).catch(() => { /* keep the dotted guide: it is not a checked route */ });
      }
      if (leg.final || !leg.from.id) {
        const end = leg.final ? straight[1] : straight[0];
        const html = leg.final ? '<div class="trip-end-pin"></div>' : '<div class="you-are-here"></div>';
        L.marker(end, { pane: "tripMarkers", icon: L.divIcon({ className: "", html, iconSize: [18, 18] }), title: leg.final ? leg.to.name || "" : t("map.youAreHere"), keyboard: false }).addTo(tripLayer);
      }
      return;
    }
    if (leg.kind !== "ride" || !leg.shape?.length) return;
    legGeo[i] = leg.shape;
    const color = legColor(leg);
    L.polyline(leg.shape, { pane: "tripPane", color: surface, weight: TRIP_WEIGHT + 4, opacity: 1, interactive: false, lineCap: "round", lineJoin: "round" }).addTo(tripLayer);
    L.polyline(leg.shape, { pane: "tripPane", color, weight: TRIP_WEIGHT, opacity: 1, interactive: false, lineCap: "round", lineJoin: "round" }).addTo(tripLayer);
    // Direction arrows a third and two thirds of the way, the line's bullet in the middle.
    if (leg.shape.length > 1) {
      [0.3, 0.72].forEach((share) => {
        const { at, bearing } = alongLine(leg.shape, share);
        L.marker(at, { pane: "tripMarkers", icon: arrowIcon(bearing, color), interactive: false, keyboard: false }).addTo(tripLayer);
      });
      const { at } = alongLine(leg.shape, 0.5);
      const label = leg.mode === "bus" ? `<span class="route-label bus">${leg.route}</span>` : `<span class="route-label" style="--c:${color};--k:${inkOn(color)}">${leg.route}</span>`;
      L.marker(at, { pane: "tripMarkers", icon: L.divIcon({ className: "", html: label, iconSize: null }), interactive: false, keyboard: false }).addTo(tripLayer);
    }
    // Where you board and where you change: a white ring you can tap for what happens there.
    const first = rides[0] === leg;
    const prev = rides[rides.indexOf(leg) - 1];
    const ring = L.circleMarker(leg.shape[0], { pane: "tripMarkers", radius: first ? 6 : 8, color: cssVar("--ink"), weight: 2.5, fillColor: surface, fillOpacity: 1 });
    const words = first ? t("preview.boardAt", { line: leg.route, place: leg.from?.name || "" })
      : t("preview.changeAt", { from: prev?.route || "", line: leg.route, place: leg.from?.name || "" });
    ring.bindTooltip(words, { direction: "top", offset: [0, -8] });
    ring.on("click", () => { const step = document.querySelector(`.trip-step[data-leg="${i}"]`); step?.scrollIntoView({ block: "nearest", behavior: reducedMotion() ? "auto" : "smooth" }); zoomToLeg(i); });
    ring.addTo(tripLayer);
  });
}

/** Emphasise one part of the journey (a hovered or chosen step). */
function highlightLeg(i) {
  highlightLayer.clearLayers();
  const pts = legGeo[i];
  if (!pts?.length) return;
  const leg = shownTrip()?.legs[i];
  const color = leg?.kind === "walk" ? (cssVar("--walk") || cssVar("--accent")) : legColor(leg || {});
  L.polyline(pts, { pane: "tripMarkers", color: cssVar("--ink"), weight: TRIP_WEIGHT + 9, opacity: 0.18, interactive: false, lineCap: "round", lineJoin: "round" }).addTo(highlightLayer);
  L.polyline(pts, { pane: "tripMarkers", color, weight: TRIP_WEIGHT + 2, opacity: 1, interactive: false, lineCap: "round", lineJoin: "round" }).addTo(highlightLayer);
}

function zoomToLeg(i) {
  const pts = legGeo[i];
  if (!pts?.length) return;
  highlightLeg(i);
  if (pts.length === 1) map.setView(pts[0], 17);
  else map.flyToBounds(pts, { ...panelPadding(), maxZoom: 17, duration: reducedMotion() ? 0 : 0.6 });
}

/** A trip end is {id, name} (a station) or {lat, lon, name, here?} (an address, a landmark, or you). */
const coordLabel = (p) => (Number.isFinite(p?.lat) && Number.isFinite(p?.lon) ? `${p.lat.toFixed(4)}, ${p.lon.toFixed(4)}` : p?.id || "");
const savedPlaceLabel = (p) => {
  if (!p) return "";
  if (p.savedHere || p.here) {
    const coords = Number.isFinite(p.lat) && Number.isFinite(p.lon) ? ` (${p.lat.toFixed(4)}, ${p.lon.toFixed(4)})` : "";
    return `${t("offline.savedLocation")}${coords}`;
  }
  return p.name || coordLabel(p);
};
const placeName = (p) => (p ? (p.here ? t("trip.myLocation") : p.savedHere ? savedPlaceLabel(p) : p.name) : "");
const isPoint = (p) => p && !p.id && Number.isFinite(p.lat);

function setTripFrom(value) {
  tripFrom = value;
  setTripping(true);
  $("trip-from").value = placeName(value);
  $("trip-from-results").replaceChildren();
  maybePlan();
}

// ---------- the trip assistant (/plan/?ask=...) ----------
let askAvoid = []; // kinds of transport the request asked to leave out (not saved as preferences)
let askPick = null; // option label the request asked for

/** Apply a plain-language request with the planner's own controls (assistant.js has the rules). */
function applyAsk(text) {
  const ask = parseRequest(text);
  $("ask-note")?.remove();
  const note = (key, vars) => {
    const p = el("p", "trip-advisory ask-note", t(key, vars));
    p.id = "ask-note";
    $("trip-results").before(p);
  };
  if (!ask) { $("trip-to").value = text; $("trip-to").dispatchEvent(new Event("input", { bubbles: true })); return; }
  if (ask.kind === "entrance") { note("ask.entrance"); return; }
  if (ask.kind === "replan") {
    const last = recentTrips()[0];
    note("ask.replan");
    useMyLocation();
    if (last?.to) setTripTo(last.to);
    return;
  }
  if (ask.kind === "nearby") {
    setPanel(true);
    $("nearby-box").open = true;
    if (ask.at === "destination" && tripTo && Number.isFinite(tripTo.lat)) nearbyCenter = { lat: tripTo.lat, lon: tripTo.lon };
    picker?.show(ask.nearby, nearbyCenter || undefined);
    if (ask.note === "unfiltered") note("ask.unfiltered");
    return;
  }
  askAvoid = ask.avoid;
  askPick = ask.pick;
  if (ask.stepFree) $("trip-step-free").checked = true;
  const when = ask.arriveBy || ask.departAt;
  if (when) {
    $("trip-when").value = ask.arriveBy ? "arrive" : "depart";
    $("trip-time").hidden = false;
    $("trip-time").value = nyInputValue(when);
  }
  if (!tripFrom) useMyLocation();
  if (ask.saved) {
    const place = getPlaces()[ask.saved];
    if (place) setTripTo(place);
    else note("ask.noSaved", { place: t(`places.${ask.saved}`) });
  } else if (ask.to) {
    // The place goes through the normal search: the rider picks the right match.
    setPanel(true);
    $("trip-to").value = ask.to;
    $("trip-to").focus();
    $("trip-to").dispatchEvent(new Event("input", { bubbles: true }));
  } else if (tripFrom && tripTo) maybePlan();
  const said = [ask.arriveBy && t("ask.saidBy", { time: clockText(ask.arriveBy) }), ask.departAt && t("ask.saidAt", { time: clockText(ask.departAt) }),
    ask.stepFree && t("ask.saidStepFree"), ...ask.avoid.map((k) => t(`ask.saidNo.${k}`)), ask.pick && t(`trip.label.${ask.pick}`)].filter(Boolean);
  if (said.length) note("ask.understood", { what: said.join(" · ") });
}

function setTripTo(value) {
  tripTo = value;
  setTripping(true);
  $("trip-to").value = placeName(value);
  $("trip-to-results").replaceChildren();
  maybePlan();
}

// ---------- nearby ----------

/** Where "nearby" means: a spot picked on the map, your trip start, or (asked) your location. */
function nearbyCentre() {
  if (nearbyCenter) return Promise.resolve(nearbyCenter);
  if (isPoint(tripFrom)) return Promise.resolve(tripFrom);
  if (tripFrom?.id) { const s = byId.get(tripFrom.id); if (s) return Promise.resolve(s); }
  return new Promise((resolve) => {
    locate().then((position) => {
      const here = { here: true, lat: position.coords.latitude, lon: position.coords.longitude, name: t("trip.myLocation") };
      if (!tripFrom) setTripFrom(here);
      resolve(here);
    }, (err) => { if (err) locationError(err); resolve(null); });
  });
}

let nearbyLayer = null;

/** Nearby places on the map too: a marker per place, tap for walking directions. */
function showNearbyOnMap(places, kind, here) {
  nearbyLayer?.remove();
  nearbyLayer = null;
  if (!places.length || !layersState.nearby) return;
  nearbyLayer = L.layerGroup().addTo(map);
  const pts = [];
  for (const place of places) {
    const marker = L.marker([place.lat, place.lon], {
      icon: L.divIcon({ className: "", html: `<span class="nearby-pin ${kind}"><span class="icon" style="--icon:url('${iconUrl(kindIcon(kind))}')"></span></span>`, iconSize: [30, 30], iconAnchor: [15, 30] }),
      title: place.name, keyboard: true,
    }).addTo(nearbyLayer);
    marker.bindTooltip(`${place.name} · ${walkText(place)}`, { direction: "top", offset: [0, -28] });
    marker.on("click", () => picker && pickNearby(place));
    pts.push([place.lat, place.lon]);
  }
  if (here) pts.push([here.lat, here.lon]);
  map.fitBounds(pts, { padding: [40, 40], maxZoom: 17 });
}

function pickNearby(place) {
  if (!tripFrom && nearbyCenter) setTripFrom({ ...nearbyCenter });
  setTravel("walk", false);
  openWalkWhenPlanned = true;
  nearbyLayer?.remove();
  setTripTo({ lat: place.lat, lon: place.lon, name: place.name, label: place.label });
}

function initNearby() {
  picker = nearbyPicker({
    getCenter: nearbyCentre,
    onResults: showNearbyOnMap,
    onPick: pickNearby,
  });
  $("nearby-slot").replaceChildren(picker.element);
}

// Click (or long-press) anywhere on the map: directions from or to that spot.
const PLACE_MENU_ZOOM = 15; // zoomed out, a plain click just closes things; right-click always works
const PLACE_NEAR_COUNT = 3;
const CLOSE_CLICK_MS = 300;

function placeMenu(latlng) {
  if (!stations.length) return;
  const spot = { lat: +latlng.lat.toFixed(5), lon: +latlng.lng.toFixed(5) };
  const seen = new Set(); // a complex can be several station entries with one name
  const close = nearest(stations, spot, PLACE_NEAR_COUNT * 5).filter(({ station }) => !seen.has(station.name) && seen.add(station.name)).slice(0, PLACE_NEAR_COUNT);
  const place = { ...spot, name: close.length ? t("map.ctx.pin", { place: close[0].station.name }) : `${spot.lat}, ${spot.lon}` };
  const box = el("div", "map-context");
  box.append(el("h3", null, t("map.ctx.title")), el("p", "meta", place.name));
  const action = (iconName, label, run) => {
    const button = el("button");
    button.type = "button";
    button.append(icon(iconName), el("span", null, label));
    button.addEventListener("click", () => { map.closePopup(); run(); });
    box.append(button);
  };
  action("navigation", t("map.ctx.from"), () => setTripFrom(place));
  action("map-pin", t("map.ctx.to"), () => setTripTo(place));
  action("coffee", t("map.ctx.nearby"), () => {
    nearbyCenter = spot;
    setPanel(true);
    showPanelSection();
    $("nearby-box").open = true;
    picker?.show("subway", spot);
    $("nearby-box").scrollIntoView({ block: "nearest" });
  });
  // Name the spot by its address once we know it (the nearest station until then).
  reverseGeocode(spot).then((found) => {
    if (!found) return;
    place.name = found.name;
    const line = box.querySelector(".meta");
    if (line) line.textContent = [found.name, found.label].filter(Boolean).join(", ");
  });
  for (const { station, km } of close) {
    action("train-front", `${station.name} · ${t("map.walk", { min: walkMinutes(km) })}`, () => openStation(station));
  }
  L.popup({ className: "map-context-popup", maxWidth: 280, autoPanPadding: [24, 24] }).setLatLng(latlng).setContent(box).openOn(map);
  box.querySelector("button")?.focus({ preventScroll: true });
}

// Saved places and recent trips, one tap away while the trip isn't complete yet.
function renderQuickPicks() {
  const box = $("plan-quick");
  if (!box) return;
  const show = !(tripFrom && tripTo);
  box.hidden = !show;
  if (!show) return;
  const places = getPlaces();
  const chips = el("div", "quick-chips");
  const placeChip = (iconName, label, place) => {
    const button = el("button", "quick-chip");
    button.type = "button";
    button.append(icon(iconName), el("span", null, label));
    button.addEventListener("click", () => {
      if (!tripFrom && !tripTo) useMyLocation();
      if (tripTo && !tripFrom) setTripFrom(place); else setTripTo(place);
    });
    return button;
  };
  if (places.home) chips.append(placeChip("house", t("places.home"), places.home));
  if (places.work) chips.append(placeChip("briefcase", t("places.work"), places.work));
  places.other.slice(0, 4).forEach((p) => chips.append(placeChip("star", p.label || p.name, p)));
  if (!places.home || !places.work) {
    const add = el("a", "quick-chip ghost");
    add.href = "/profile/#places";
    add.append(icon("plus"), el("span", null, t("places.add")));
    chips.append(add);
  }
  const recent = recentTrips().slice(0, 4);
  const list = el("div", "quick-recent");
  if (recent.length) list.append(el("p", "result-group", t("places.recent")));
  const stepFree = Boolean($("trip-step-free")?.checked);
  recent.forEach((trip) => {
    const button = el("button", "station-result recent-trip");
    button.type = "button";
    const text = el("span");
    const offlineHint = savedPlanSuits(savedPlan(trip.from, trip.to), { stepFree }) ? ` · ${t("offline.savedShort")}` : "";
    text.append(el("strong", null, trip.to.name), el("span", "meta", `${t("places.fromPlace", { place: trip.from ? trip.from.name : t("trip.myLocation") })}${offlineHint}`));
    button.append(icon("history"), text);
    button.addEventListener("click", () => {
      if (trip.from) { tripFrom = trip.from; $("trip-from").value = placeName(trip.from); setTripTo(trip.to); }
      else { setTripTo(trip.to); useMyLocation(); }
    });
    list.append(button);
  });
  box.replaceChildren(chips, list);
}

const GEO_DENIED = 1; // GeolocationPositionError codes
const LOCATION_HELP_MS = 12000;
const GPS_OPTIONS = { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 };
const WIFI_OPTIONS = { enableHighAccuracy: false, timeout: 15000, maximumAge: 300000 };

/** Say why "My location" failed: blocked (and how to unblock) or just slow / unavailable. */
function locationError(err) {
  toast(t(err?.code === GEO_DENIED ? "map.locationBlocked" : err?.code ? "map.locationSlow" : "map.noLocation"), LOCATION_HELP_MS);
}

/** Your position: GPS first, then (laptops without GPS often time out) once more at Wi-Fi accuracy. */
function locate() {
  return new Promise((resolve, reject) => {
    if (!("geolocation" in navigator)) { reject(null); return; }
    navigator.geolocation.getCurrentPosition(resolve, (err) => {
      if (err.code === GEO_DENIED) { reject(err); return; }
      navigator.geolocation.getCurrentPosition(resolve, reject, WIFI_OPTIONS);
    }, GPS_OPTIONS);
  });
}

function useMyLocation() {
  $("trip-here").disabled = true;
  locate().then((position) => {
    setTripFrom({ here: true, lat: position.coords.latitude, lon: position.coords.longitude, name: t("trip.myLocation") });
  }, locationError).finally(() => { $("trip-here").disabled = false; });
}

// The trip lives in the address bar, so a link to it can be shared (except "my location").
const URL_KEYS = ["from", "to", "from_lat", "from_lon", "from_name", "to_lat", "to_lon", "to_name", "travel", "step_free"];

function updateTripUrl() {
  const url = new URL(window.location.href);
  URL_KEYS.forEach((key) => url.searchParams.delete(key));
  for (const [end, place] of [["from", tripFrom], ["to", tripTo]]) {
    if (place?.id) url.searchParams.set(end, place.id);
    else if (isPoint(place) && !place.here && !place.savedHere) { // where the rider is, or was, never goes in a link
      url.searchParams.set(`${end}_lat`, place.lat);
      url.searchParams.set(`${end}_lon`, place.lon);
      const label = placeName(place) || coordLabel(place);
      if (label) url.searchParams.set(`${end}_name`, label);
    }
  }
  if (travelMode === "walk") url.searchParams.set("travel", "walk");
  const stepFreeChecked = Boolean($("trip-step-free")?.checked);
  const defaultStepFree = Boolean(getPrefs().stepFree || navSettings().stepFree);
  if (stepFreeChecked) url.searchParams.set("step_free", "1");
  else if (defaultStepFree) url.searchParams.set("step_free", "0");
  window.history.replaceState(null, "", url);
}

function placeFromUrl(params, end) {
  const station = byId.get(params.get(end));
  if (station) return { id: station.id, name: station.name };
  const lat = Number(params.get(`${end}_lat`));
  const lon = Number(params.get(`${end}_lon`));
  if (params.get(`${end}_lat`) && Number.isFinite(lat) && Number.isFinite(lon)) return { lat, lon, name: params.get(`${end}_name`) || "" };
  return null;
}

/** "Leave now", "Depart at 9:00" or "Arrive by 9:00", from the time controls. */
function tripWhen() {
  const mode = $("trip-when").value;
  if (mode === "now" || !$("trip-time").value) return { mode: "now" };
  const [hours, minutes] = $("trip-time").value.split(":").map(Number);
  return { mode, time: nextNyAt(hours, minutes) };
}

function renderExcludeChips() {
  const box = $("trip-exclude");
  box.replaceChildren(...LINE_ORDER.filter((r) => shapes[r] || paths[r]).map((route) => {
    const chip = el("button", "line-chip");
    chip.type = "button";
    chip.setAttribute("aria-pressed", String(tripExclude.has(route)));
    chip.setAttribute("aria-label", t("trip.avoidLine", { name: longName(route) }));
    chip.title = t("trip.avoidLine", { name: longName(route) });
    chip.append(bullet(route));
    chip.addEventListener("click", () => {
      if (tripExclude.has(route)) tripExclude.delete(route); else tripExclude.add(route);
      renderExcludeChips();
      maybePlan();
    });
    return chip;
  }));
  $("trip-exclude-count").textContent = tripExclude.size ? `(${tripExclude.size})` : "";
}

async function shareTrip() {
  updateTripUrl();
  const url = buildShareUrl(window.location.href);
  const title = t("trip.to", { place: placeName(tripTo) });
  try {
    if (navigator.share) { await navigator.share({ title, url }); return; }
    await navigator.clipboard.writeText(url);
    toast(t("trip.linkCopied"));
  } catch (_) { /* the rider closed the share sheet */ }
}

async function maybePlan() {
  if (navigator.onLine === false) reconnected = false;
  updateTripUrl();
  renderQuickPicks();
  closeTripDetail();
  if (!tripFrom || !tripTo) { $("trip-results").replaceChildren(); return; }
  if (travelMode === "walk") { planWalk(); return; }
  // Placeholder cards while the trip is worked out (screen readers hear "Finding the best way").
  const skeletons = [0, 1].map(() => el("div", "skeleton skeleton-card"));
  const finding = el("p", "visually-hidden", t("trip.finding"));
  $("trip-results").replaceChildren(finding, ...skeletons);
  const prefer = $("trip-prefer").value;
  const stepFree = $("trip-step-free").checked;
  // Going to or from a railroad station means riding the railroad ("lirr" mode covers LIRR and Metro-North),
  // and showing that station's railroad on the map (the Metro-North switch for a Metro-North station).
  const railEnds = [tripFrom, tripTo].map((p) => p?.id && byId.get(p.id)).filter(isRailStation);
  if (railEnds.length) {
    setMode("lirr", true, false);
    showRailroads(railEnds.map((s) => s.kind));
  }
  const modes = [...tripModes];
  const asked = { from: tripFrom, to: tripTo };
  const prefs = routingPrefs(navSettings());
  if (askAvoid.length) prefs.avoid = [...new Set([...prefs.avoid, ...askAvoid])]; // "without buses" asked for this trip only
  const request = { prefer, stepFree, modes, exclude: [...tripExclude], when: tripWhen(), ...prefs };
  const key = JSON.stringify([tripFrom, tripTo, request]);
  if (key === lastPlan.key && Date.now() - lastPlan.at < PLAN_DEDUPE_MS && tripResult) { renderTripOptions(); return; }
  lastPlan = { key, at: Date.now() };
  const seq = ++planSeq;
  const walking = walkFor(tripFrom, tripTo); // compared with the subway once both are in
  let result;
  try {
    result = await planBetween(tripFrom, tripTo, request);
  } catch (err) {
    // No connection (or the server is down): the plan kept from earlier for this trip, clearly marked.
    // A step-free search never falls back to a plan that wasn't made step-free (A2-20 / #261).
    const saved = seq === planSeq ? savedPlan(tripFrom, tripTo) : null;
    const kept = savedPlanSuits(saved, { stepFree }) ? saved : null;
    if (kept) {
      track("trip_offline_plan");
      tripResult = kept;
      renderQuickPicks();
      renderTripOptions();
      return;
    }
    if (seq === planSeq) {
      // Nothing that suits this search: forget the earlier answer too, or the next redraw (the 60 s status refresh,
      // a language switch) would show it again, as if it answered this one (Account 1 on #277).
      tripResult = null;
      tripOption = null;
      tripPreview = null; // ...and take its route off the map, or every redraw puts it back (Account 1 on #277)
      drawTrip();
      track("trip_error");
      const retry = el("button", "btn small", t("home.retry"));
      retry.type = "button";
      retry.addEventListener("click", () => { lastPlan = { key: "", at: 0 }; maybePlan(); });
      const box = el("div", "card-error");
      box.setAttribute("role", "alert");
      box.append(icon("cloud-off"), el("p", null, t("trip.failed", { error: err.message })));
      const backups = savedPlans(Date.now(), globalThis.localStorage, { stepFree }).filter((p) => p.from && p.to);
      if (stepFree && !backups.length) box.append(el("p", "meta offline-step-free-empty", t("offline.noStepFreeSaved")));
      box.append(retry);
      const nodes = [box];
      if (backups.length) {
        const cleanBackupPlace = (x) => (x?.here ? { ...x, here: false, name: undefined, savedHere: true } : x);
        const list = el("div", "quick-recent offline-backups");
        list.append(el("p", "result-group", t("offline.savedList")));
        backups.forEach((p) => {
          const fromPlace = cleanBackupPlace(p.from);
          const toPlace = cleanBackupPlace(p.to);
          const btn = el("button", "station-result recent-trip");
          btn.type = "button";
          const txt = el("span");
          txt.append(
            el("strong", null, `${savedPlaceLabel(fromPlace)} → ${savedPlaceLabel(toPlace)}`),
            el("span", "meta", `${clockText(new Date(p.at))} · ${t("offline.savedShort")}`),
          );
          btn.append(icon("history"), txt);
          btn.addEventListener("click", () => {
            tripFrom = fromPlace; tripTo = toPlace; tripOption = null;
            $("trip-from").value = savedPlaceLabel(fromPlace);
            $("trip-to").value = savedPlaceLabel(toPlace);
            updateTripUrl();
            tripResult = savedStepFree(markOfflineSavedPlan(p.result, p.at));
            renderQuickPicks();
            renderTripOptions();
          });
          list.append(btn);
        });
        nodes.push(list);
      }
      $("trip-results").replaceChildren(...nodes);
    }
    return;
  }
  // Only the newest request counts: an older answer arriving late must not replace it.
  if (seq !== planSeq || asked.from !== tripFrom || asked.to !== tripTo) return;
  tripResult = result;
  track(result.options?.length ? "trip_ok" : "trip_none");
  if (result.options?.length) { addRecentTrip(tripFrom, tripTo); savePlan(tripFrom, tripTo, { ...result, step_free_request: stepFree }); }
  renderQuickPicks();
  renderTripOptions();
  walking.then((walk) => {
    if (seq !== planSeq || tripResult !== result || !walk) return;
    tripResult.walk = walk;
    renderTripOptions();
  });
  if (tripResult.timed) return; // the timetable already has the times
  // Live "departs in" for each option's first train.
  const firsts = tripResult.options.map(firstRide).filter(Boolean);
  const boards = [...new Set(firsts.map((leg) => leg.from.id))];
  const live = new Map();
  await Promise.all(boards.map(async (id) => { try { live.set(id, await getArrivals(id)); } catch (_) {} }));
  tripResult.options.forEach((option) => {
    const leg = firstRide(option);
    option.departures = leg && live.has(leg.from.id) ? departuresFor(leg, live.get(leg.from.id)) : [];
  });
  renderTripOptions();
}

/** Where a trip end is, for walking: stations by their own coordinates. */
function pointOf(place) {
  if (!place) return null;
  if (place.id) { const s = byId.get(place.id); return s ? { name: s.name, lat: s.lat, lon: s.lon } : null; }
  return Number.isFinite(place.lat) ? { name: placeName(place), lat: place.lat, lon: place.lon } : null;
}

/** The walking-only option between two trip ends, or null when it's too far or can't be had. */
async function walkFor(from, to) {
  const a = pointOf(from), b = pointOf(to);
  if (!a || !b || distanceM(a, b) > WALK_COMPARE_MAX_M) return null;
  try { return walkOption(a, b, await fetchWalk(a, b)); } catch (_) { return null; }
}

async function planWalk() {
  const seq = ++planSeq;
  const a = pointOf(tripFrom), b = pointOf(tripTo);
  if (a && b && distanceM(a, b) > WALK_COMPARE_MAX_M) {
    tripResult = null;
    $("trip-results").replaceChildren(el("p", "meta", t("walk.tooFar", { dist: distanceText(distanceM(a, b)) })));
    return;
  }
  $("trip-results").replaceChildren(el("p", "visually-hidden", t("trip.finding")), el("div", "skeleton skeleton-card"));
  const walk = await walkFor(tripFrom, tripTo);
  if (seq !== planSeq) return;
  if (!walk) { tripResult = null; $("trip-results").replaceChildren(el("p", "card-error", t("walk.failedPlan"))); return; }
  tripResult = { options: [], walk, walk_only: true };
  addRecentTrip(tripFrom, tripTo);
  renderTripOptions();
  if (openWalkWhenPlanned) { openWalkWhenPlanned = false; openTripDetail(walk); }
}

/** Is walking at least as quick as the quickest subway option, door to door? */
function walkIsFaster() {
  const walk = tripResult?.walk;
  if (!walk) return false;
  if (!tripResult.options?.length) return true;
  const best = Math.min(...tripResult.options.map((o) => arrivalOf(o, isTimed(o) ? 0 : firstWait(o, o.departures))));
  return walk.arrive_at <= best + WALK_FASTER_SLACK_S;
}

const WALK_MUCH_FASTER_S = 20 * 60; // a transit option arriving this much later than walking isn't worth showing

/** Every way shown for this trip: the transit options, plus walking when it is worth comparing. */
function shownOptions() {
  const walk = tripResult?.walk;
  if (walk && (tripResult.walk_only || !tripResult.options?.length)) return [walk, ...(walk.alternatives || [])];
  const options = [...(tripResult?.options || [])];
  if (walk && tripWhen().mode === "now") options[walkIsFaster() ? "unshift" : "push"](walk);
  return options;
}

// Keep the map preview independent of the explicit choice that opens directions.
function comparisonCard(option, when, faster, chosen) {
  const onOpen = () => chooseOption(option);
  const card = option.walk_only
    ? walkCard(option, { faster, onOpen })
    : optionCard(option, { statuses, alerts, departures: option.departures, fare: tripResult.fare, when, result: tripResult, onOpen });
  card.classList.add("alt-option");
  card.__option = option;
  const open = card.querySelector(".trip-option-open");
  if (!option.walk_only) {
    const times = tripTimes(option, option.departures, when);
    const facts = [option.transfers ? tn("trip.transfers", option.transfers) : t("preview.noTransfers")];
    if (option.walk_m) facts.unshift(t("trip.walkDistance", { distance: distanceText(option.walk_m) }));
    const badge = open.querySelector(".freshness-badge");
    if (badge && (!isTimed(option) || badge.dataset.freshness === "scheduled" || badge.dataset.freshness === "live")) badge.remove();
    const eta = open.querySelector(".trip-eta");
    if (eta) eta.textContent = t("preview.leaveArrive", { leave: clockText(times.leave), arrive: clockText(times.arrive) });
    open.append(el("span", "meta", facts.join(" · ")));
  }
  const preview = (target) => {
    if (tripPreview !== target) { tripPreview = target; drawTrip(); }
  };
  card.addEventListener("mouseenter", () => preview(option));
  card.addEventListener("mouseleave", () => preview(chosen));
  open.addEventListener("focus", () => preview(option));
  open.addEventListener("blur", () => preview(chosen));
  return card;
}

function renderTripOptions() {
  const box = $("trip-results");
  const walk = tripResult?.walk;
  if (walk && tripResult?.options?.length && !tripResult.walk_only && tripWhen().mode === "now") {
    // e.g. 1 AM in Whitestone: the buses have stopped and the "transit" plan is a 2-hour hike via the 7.
    const kept = tripResult.options.filter((o) => arrivalOf(o, isTimed(o) ? 0 : firstWait(o, o.departures)) <= walk.arrive_at + WALK_MUCH_FASTER_S);
    if (kept.length !== tripResult.options.length) tripResult = { ...tripResult, options: kept, hidden_slower: tripResult.options.length - kept.length };
  }
  const options = compareOrder(shownOptions(), tripWhen().mode === "now" &&
    !$("trip-prefer").value && !$("trip-step-free").checked && !tripResult?.avoid?.includes("bus"));
  if (!options.length) {
    tripOption = null;
    tripPreview = null;
    box.replaceChildren(el("p", "meta", t(tripResult?.same_place ? "trip.samePlace" : tripResult?.no_service ? "trip.noService" : "trip.none")));
    redraw();
    return;
  }
  const faster = walkIsFaster();
  if (faster) tripResult.options.forEach((o) => { o.labels = (o.labels || []).filter((l) => l !== "fastest"); });
  bestAtLabels(tripResult.options || []);
  if (askPick) { // "the cheapest way", "less walking": choose that option if the planner found one
    const wanted = options.find((o) => (o.labels || []).includes(askPick));
    if (wanted) tripOption = wanted;
    else toast(t("ask.noSuch"));
    askPick = null;
  }
  if (!options.includes(tripOption)) {
    tripOption = null;
    tripDepartures = {};
  }
  const chosen = tripOption || options[0];
  tripPreview = chosen;
  const when = tripWhen();

  const named = new Set(chosen.accessibility?.stations?.station_not_step_free || []); // said below, by stepFreeNotes
  const warnings = (tripResult.not_step_free || []).filter((name) => !named.has(name))
    .map((name) => el("p", "trip-advisory", `${name}: ${t("trip.notStepFree")}`));
  if (isStepFreeLinkOverride(new URLSearchParams(window.location.search), $("trip-step-free")?.checked, getPrefs().stepFree || navSettings().stepFree)) {
    const notice = el("div", "trip-advisory step-free-override");
    const restore = el("button", "btn small", t("trip.turnStepFreeOn"));
    restore.type = "button";
    restore.addEventListener("click", () => { $("trip-step-free").checked = true; maybePlan(); });
    notice.append(el("span", null, t("trip.stepFreeLinkOff")), restore);
    warnings.unshift(notice);
  }
  if (tripResult.saved_at) {
    const savedBox = el("div", "trip-advisory saved-plan");
    const retry = el("button", "btn small", t("home.retry"));
    retry.type = "button";
    retry.addEventListener("click", () => { lastPlan = { key: "", at: 0 }; maybePlan(); });
    savedBox.append(el("span", null, t("offline.savedPlan", { time: clockText(new Date(tripResult.saved_at)) })), retry);
    warnings.push(savedBox);
  }
  // a saved step-free plan was checked against the elevators as they were then, not now (A2-20 / #261)
  if (tripResult.saved_at && tripResult.step_free_request) warnings.push(el("p", "trip-advisory saved-plan", t("warn.elevatorsUnavailable")));
  if (tripResult.arrive_by_missed) warnings.push(el("p", "trip-advisory", t("trip.arriveByMissed")));
  if (tripResult.max_walk_unmet) warnings.push(el("p", "trip-advisory", t("pref.walkUnmet")));
  if (chosen.airtrain) { // this option takes the AirTrain: its own fare, not in the total (airtrain.py)
    const a = chosen.airtrain;
    warnings.push(el("p", "trip-advisory airtrain-note", t(`airtrain.${a.direction === "to_airport" ? "to" : "from"}`, {
      fare: `$${a.fare.toFixed(2)}`, min: a.every_min[0], max: a.every_min[1],
    })));
  }
  stepFreeNotes(tripResult, chosen).forEach((note) => warnings.push(el("p", "trip-advisory step-free-note", note.text)));
  if (tripResult.elevator_outages_considered === false) warnings.push(el("p", "trip-advisory", t("a11y.outagesUnknown")));
  if ("elevator_outages_considered" in tripResult) warnings.push(el("p", "meta a11y-limits", t("a11y.stepFreeLimits")));
  const status = $("trip-status");
  if (tripResult.bus_pending && !tripResult.saved_at) {
    const note = el("div", "trip-advisory", t("trip.busPending"));
    const retry = el("button", "btn small", t("home.retry"));
    retry.type = "button";
    retry.addEventListener("click", () => { lastPlan = { key: "", at: 0 }; maybePlan(); });
    note.append(" ", retry);
    warnings.unshift(note);
  }
  if (!tripOption) {
    const cards = options.map((o) => comparisonCard(o, when, o === walk && faster, chosen));
    if (!tripResult.timed && !tripResult.walk_only) warnings.push(el("p", "meta", t("trip.basisTypical")));
    const focused = document.activeElement?.closest(".alt-option")?.__option;
    box.replaceChildren(...warnings, ...cards);
    if (focused) cards.find((c) => c.__option === focused)?.querySelector(".trip-option-open")?.focus({ preventScroll: true });
    if (status) status.textContent = t("trip.back") + " (" + cards.length + ")";
  } else {
    const back = el("button", "btn small", t("trip.back"));
    back.type = "button";
    back.prepend(icon("arrow-left"));
    back.addEventListener("click", () => {
      closeTripDetail();
      if (refreshAfterReconnect()) return;
      const card = [...box.querySelectorAll(".alt-option")].find((node) => node.__option === chosen);
      card?.querySelector(".trip-option-open")?.focus();
    });
    const summary = routeSummary(chosen, {
      statuses, alerts, fare: tripResult.fare, when, departures: chosen.walk_only ? undefined : firstLeaving(chosen),
      actions: [START_BTN, SHARE_BTN],
    });
    const steps = optionSteps(chosen, { statuses, alerts, departures: tripDepartures, fare: tripResult.fare, when });
    wireSteps(steps);
    const nodes = [back, ...warnings, summary, el("h3", "rs-section", t("preview.journey")), steps];
    nodes.push(el("p", "meta trip-basis", t(chosen.walk_only ? "walk.basis" : !tripResult.timed ? "trip.basisTypical"
      : chosen.live ? "trip.basisLive" : notOnlyTrains(chosen) ? "trip.basisPublished" : "trip.basisScheduled")));
    if (!chosen.walk_only && tripFrom?.id && tripTo?.id) nodes.push(COMMUTE_BTN);
    box.replaceChildren(...nodes);
    if (status) status.textContent = summary.querySelector(".rs-times")?.textContent || "";
    renderCommuteButton();
  }
  const where = JSON.stringify([pointOf(tripFrom), pointOf(tripTo)]);
  if (fittedFor !== where) { // a new trip only, not refreshes
    fittedFor = where;
    if (isPhone()) {
      setSheet($("map-panel").parentElement.clientHeight * SHEET_STOPS[1]);
      box.firstElementChild?.scrollIntoView({ block: "start" });
    }
    fitTrip(chosen);
  }
  redraw();
}

// Start, Share and "Save as my commute" live in the template; the route summary borrows them.
const START_BTN = document.getElementById("trip-start");
const SHARE_BTN = document.getElementById("trip-share");
const COMMUTE_BTN = document.getElementById("trip-commute");
const firstLeaving = (option) => tripDepartures[option.legs.indexOf(firstRide(option))] || option.departures;

/** Steps on the map: hovering shows a step's part of the route, a tap on its heading zooms to it. */
function wireSteps(steps) {
  steps.querySelectorAll(".trip-step[data-leg]").forEach((step) => {
    const i = Number(step.dataset.leg);
    step.addEventListener("mouseenter", () => highlightLeg(i));
    step.addEventListener("mouseleave", () => highlightLayer.clearLayers());
    const title = step.querySelector(".trip-step-title");
    if (!title) return;
    const go = () => { if (isPhone()) setSheet(SHEET_PEEK_PX + 60); zoomToLeg(i); };
    const button = el("button", "step-zoom-btn");
    button.type = "button";
    button.setAttribute("aria-label", `${t("preview.showOnMap")}: ${title.textContent}`);
    button.title = t("preview.showOnMap");
    button.append(icon("map-pin"));
    button.addEventListener("click", (e) => { e.stopPropagation(); go(); });
    title.append(button);
  });
}

/** Make another option the chosen one (from its card). */
function chooseOption(option) {
  tripOption = option;
  tripDepartures = {};
  renderTripOptions();
  fitTrip(option, true);
  const back = $("trip-results").firstElementChild;
  back?.focus({ preventScroll: true });
  back?.scrollIntoView({ block: "start" });
  openTripDetail(option, { quiet: true });
}

function renderCommuteButton() {
  const saved = loadCommute();
  const isCommute = saved && tripFrom?.id && tripTo?.id && saved.from.id === tripFrom.id && saved.to.id === tripTo.id;
  const button = COMMUTE_BTN;
  button.hidden = !(tripFrom?.id && tripTo?.id) || !!tripOption?.walk_only;
  button.textContent = t(isCommute ? "commute.saved" : "commute.save");
  button.setAttribute("aria-pressed", String(Boolean(isCommute)));
}

/** Zoom the map to a whole trip (every point drawn), leaving room for the panel or sheet. */
function fitTrip(option, animate = false) {
  if (!option) return;
  const pts = option.legs.flatMap((l) => [l.from, l.to, ...(l.stops || [])]).filter((p) => Number.isFinite(p?.lat)).map((p) => [p.lat, p.lon])
    .concat(option.legs.flatMap((l) => l.shape || []));
  if (pts.length < 2) return;
  const opts = { ...panelPadding(), maxZoom: 16 };
  if (animate && !reducedMotion()) map.flyToBounds(pts, { ...opts, duration: 0.6 });
  else map.fitBounds(pts, opts);
}

/** Load live departures for the chosen option (times the plan doesn't have yet). */
async function openTripDetail(option, { quiet = false } = {}) {
  if (!quiet && option !== tripOption) { chooseOption(option); return; }
  tripOption = option;
  recordLines(option.legs.filter((l) => l.kind === "ride").map((l) => l.route));
  closeStationPanel();
  showPanelSection();
  if (option.walk_only) return;
  if (isTimed(option) && !option.legs.some((l) => l.mode === "bus")) return;
  const got = await loadDepartures(option, { busOnly: isTimed(option) });
  if (tripOption === option) { tripDepartures = got; renderTripOptions(); }
}

function renderTripDetail() {
  if (tripResult) renderTripOptions();
}

/** The connection came back: plan again if the page shows a saved plan or none. Never under a rider who has a trip open
 * or is on the way: that waits until they're back at the list. Returns whether it planned. */
function refreshAfterReconnect() {
  if (!reconnected || journey || !(tripFrom && tripTo && !tripOption && !navigation && !tripFrom.savedHere)) return false;
  reconnected = false;
  if (tripResult && !tripResult.saved_at) return false;
  lastPlan = { key: "", at: 0 };
  maybePlan();
  return true;
}

/** Back to the plain list: no option chosen (the top one is still drawn). */
function closeTripDetail() {
  if (!tripOption) return;
  tripOption = null;
  showPanelSection();
  if (tripResult) renderTripOptions();
  else redraw();
}

// ---------- live navigation ----------

function openNavigation(option = tripOption, resumed = null) {
  if (!resumed) track("nav_start");
  if (!option) return;
  tripOption = option;
  navigation?.stop();
  journey?.stop();
  journey = null;
  if (isPhone()) setPanel(false);
  map.removeLayer(tripLayer); // navigation draws its own route
  const back = () => { if (!map.hasLayer(tripLayer)) tripLayer.addTo(map); };
  window.nycNavState = () => navigation?.state?.(); // read-only, for tests and debugging
  navigation = startNavigation({
    map, L, option, from: resumed?.from || tripFrom, to: resumed?.to || tripTo,
    stage: resumed?.stage, shift: resumed?.shift, routes: resumed?.routes,
    onEnd: () => { navigation = null; back(); showPanelSection(); redraw(); if (isPhone()) setPanel(true); },
    onReplan: (from) => {
      navigation = null;
      back();
      tripOption = null;
      if (from) setTripFrom(from); else maybePlan();
      showPanelSection();
      redraw();
      setPanel(true);
    },
  });
  redraw();
}

// "Start navigation" on one walk of the open trip: navigation from that walk on.
window.addEventListener("nyc:navigate-walk", (event) => {
  if (!tripOption) return;
  const stage = navStages(tripOption).findIndex((s) => s.index === event.detail.legIndex);
  openNavigation(tripOption, { stage: Math.max(0, stage) });
});

// "Show on map" from a trip step, an exit or an entrance: our own map, never another app.
let focusLayer = null;
function showSpot({ lat, lon, label, route }) {
  focusLayer?.remove();
  focusLayer = L.layerGroup().addTo(map);
  if (route?.length > 1) {
    L.polyline(route, { color: "#0b4bb3", weight: 10, opacity: 0.9, interactive: false }).addTo(focusLayer);
    L.polyline(route, { color: "#1a73e8", weight: 6, interactive: false }).addTo(focusLayer);
    map.fitBounds(route, { padding: [40, 40], maxZoom: 18 });
  } else if (Number.isFinite(lat)) {
    const pin = L.marker([lat, lon], { icon: L.divIcon({ className: "", html: '<div class="trip-end-pin"></div>', iconSize: [18, 18] }), keyboard: false }).addTo(focusLayer);
    if (label) pin.bindTooltip(label, { permanent: true, direction: "top", offset: [0, -10] });
    map.setView([lat, lon], 18);
  }
  if (isPhone()) setPanel(false);
}
window.addEventListener("nyc:show-on-map", (event) => { event.preventDefault(); showSpot(event.detail); });

// ---------- journey mode ----------

function startJourney(option = tripOption, resumed = null) {
  if (!option) return;
  tripOption = option;
  journey?.stop();
  $("journey-title").textContent = t("journey.title", { place: placeName(resumed?.to || tripTo) });
  journey = runJourney($("journey-body"), {
    option,
    to: resumed?.to || tripTo,
    from: resumed?.from || tripFrom,
    index: resumed?.manual ? resumed.index : undefined,
    shift: resumed?.shift,
    statuses,
    onEnd: () => { journey = null; journeyDot?.remove(); journeyDot = null; showPanelSection(); redraw(); },
    onReroute: (from, avoid) => {
      journey?.stop();
      journey = null;
      if (avoid) { tripExclude.add(avoid); renderExcludeChips(); }
      tripOption = null;
      if (from) setTripFrom(from); else maybePlan();
      showPanelSection();
      redraw();
    },
    onStage: (stage) => {
      const leg = stage.leg;
      const points = (leg?.shape?.length ? leg.shape : [])
        .concat(Number.isFinite(leg?.from?.lat) ? [[leg.from.lat, leg.from.lon]] : [])
        .concat(Number.isFinite(leg?.to?.lat) ? [[leg.to.lat, leg.to.lon]] : []);
      if (points.length > 1) map.flyToBounds(points, { ...panelPadding(), maxZoom: 16, duration: reducedMotion() ? 0 : 0.6 });
    },
    onLocation: (point) => {
      journeyDot?.remove();
      journeyDot = point ? L.marker([point.lat, point.lon], { icon: L.divIcon({ className: "", html: '<div class="you-are-here"></div>', iconSize: [18, 18] }), keyboard: false, title: t("map.youAreHere") }).addTo(map) : null;
    },
  });
  closeStationPanel();
  showPanelSection();
  $("map-panel-body").scrollTop = 0;
  if (isPhone()) setPanel(true);
  redraw();
}

// ---------- extra layers: live buses, bus stops, subway entrances, nearby, walks ----------

function initLayers() {
  busLayer = createBusLayer(map, { onStatus: (text) => { $("buses-status").textContent = text; } });
  stopLayer = createStopLayer(map, { onDirections: (place) => setTripTo(place) });
  entranceLayer = createEntranceLayer(map);
  const terminal = (id, key) => { const s = byId.get(id); return s ? { name: t(key), lat: s.lat, lon: s.lon } : null; };
  nycFerryLayer = createNycFerryLayer(map, (epoch) => clockText(new Date(epoch * 1000)));
  ferryLayer = createFerryLayer(map, () => [terminal("501", "ferry.stGeorge"), terminal("330", "ferry.whitehall")]); // St George / South Ferry
  const bikeLayer = createBikeLayer(map, { onStatus: (text) => { const box = $("citibike-status"); if (box) box.textContent = text; } });
  const apply = { buses: (on) => busLayer.set(on), stops: (on) => stopLayer.set(on), entrances: (on) => entranceLayer.set(on), ferry: (on) => ferryLayer.set(on), nycferry: (on) => nycFerryLayer.set(on),
    citibike: (on) => bikeLayer.set(on),
    nearby: (on) => { if (!on) nearbyLayer?.remove(); }, walks: () => redraw() };
  for (const [name, set] of Object.entries(apply)) {
    const box = $(`layer-${name}`);
    if (!box) continue;
    box.checked = !!layersState[name];
    if (layersState[name] && name !== "walks" && name !== "nearby") set(true);
    box.addEventListener("change", () => { layersState[name] = box.checked; saveLayers(layersState); set(box.checked); });
  }
}

// ---------- trains on the map ----------

function setTrains(on) {
  try { localStorage.setItem(TRAINS_KEY, on ? "1" : "0"); } catch (_) {}
  $("show-trains").checked = on;
  if (on) trainLayer.start(); else { trainLayer.stop(); $("trains-status").textContent = ""; }
}

function toggleCommute() {
  const saved = loadCommute();
  if (saved && saved.from.id === tripFrom.id && saved.to.id === tripTo.id) {
    clearCommute();
  } else if (saveCommute(tripFrom, tripTo)) {
    toast(t("commute.savedToast"));
  }
  renderTripDetail();
}

/** <optgroup>s for a line dropdown: subway lines, then LIRR branches. */
function lineOptionGroups() {
  const group = (label, routes) => {
    const node = el("optgroup");
    node.label = label;
    node.append(...routes.map((route) => {
      const option = el("option", null, longName(route));
      option.value = route;
      return option;
    }));
    return node;
  };
  return [
    group(t("lirr.subwayGroup"), LINE_ORDER.filter((r) => shapes[r] || paths[r])),
    group("LIRR", LIRR_ORDER.filter((r) => shapes[r])),
    group("Metro-North", MNR_ORDER.filter((r) => shapes[r])),
  ].filter((g) => g.children.length);
}

/** Walking only, or subway + walking. */
function setTravel(mode, replan = true) {
  travelMode = mode === "walk" ? "walk" : "transit";
  document.body.dataset.travel = travelMode;
  document.querySelectorAll(".travel-btn").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.travel === travelMode)));
  if (replan) { lastPlan = { key: "", at: 0 }; maybePlan(); }
}

function setMode(mode, on, replan = true) {
  if (!on && tripModes.size === 1 && tripModes.has(mode)) return; // keep at least one
  if (on) tripModes.add(mode); else tripModes.delete(mode);
  document.querySelectorAll(".mode-btn").forEach((b) => b.setAttribute("aria-pressed", String(tripModes.has(b.dataset.mode))));
  if (replan) maybePlan();
}

/** Tick the map switches for these railroad station kinds ("lirr", "mnr"); redraw if any changed. */
function showRailroads(kinds) {
  let changed = false;
  for (const kind of new Set(kinds)) {
    const box = $(railSwitchFor(kind));
    if (box && !box.checked) { box.checked = true; changed = true; }
  }
  if (changed) redraw();
}

function renderPreferOptions() {
  const select = $("trip-prefer");
  const chosen = select.value;
  const any = el("option", null, t("trip.anyLine"));
  any.value = "";
  select.replaceChildren(any, ...lineOptionGroups());
  select.value = chosen;
}

// Room for the panel, so the city isn't hidden behind it.
function panelPadding() {
  const panel = $("map-panel").getBoundingClientRect();
  return window.matchMedia(MOBILE).matches
    ? { paddingTopLeft: [20, 70], paddingBottomRight: [64, (sheetHeight ?? panel.height) + 20] } // the sheet's resting height, not mid-animation
    : { paddingTopLeft: [panel.right + 20, 20], paddingBottomRight: [20, 20] };
}

function fitAll(includeAll = false) {
  // Fit the four-borough subway core by default (excluding LIRR, MNR/optional rail, and SI-only tip).
  const core = includeAll ? stations : stations.filter((s) => !isRailStation(s) && isCoreCityStation(s));
  const pts = (core.length ? core : stations).map((s) => [s.lat, s.lon]);
  if (pts.length) map.fitBounds(pts, { ...panelPadding(), animate: includeAll && !reducedMotion() });
}

// ---------- bottom sheet (phones) ----------

const isPhone = () => window.matchMedia("(max-width: 760px)").matches;
let sheetHeight = null;

function sheetPeekPx() {
  const handle = $("sheet-handle")?.getBoundingClientRect().height || 0;
  const head = document.querySelector(".map-panel-head");
  const headH = head && getComputedStyle(head).display !== "none" ? head.getBoundingClientRect().height : 0;
  return computeSheetPeekPx(handle, headH, SHEET_PEEK_PX);
}

function sheetStops() {
  const max = $("map-panel").parentElement.clientHeight;
  return computeSheetStops(max, sheetPeekPx(), SHEET_STOPS);
}

function setSheet(px) {
  const max = $("map-panel").parentElement.clientHeight;
  const peek = Math.min(sheetPeekPx(), max * SHEET_STOPS[0]);
  sheetHeight = clampSheetHeight(px, max, peek, SHEET_STOPS);
  $("map-panel").style.setProperty("--sheet-h", `${sheetHeight}px`);
  const open = sheetHeight > peek + 20;
  if (!open) {
    const q = $("map-query")?.value?.trim();
    if (q) searchCollapsedQuery = q;
  }
  $("map-panel").classList.toggle("collapsed", !open);
  $("panel-toggle").setAttribute("aria-expanded", String(open));
  $("panel-toggle").textContent = t(open ? "map.hide" : "map.show");
}


function snapSheet(px, velocityY = 0) {
  setSheet(chooseSnapStop(px, sheetStops(), velocityY));
}

function initSheet() {
  const panel = $("map-panel");
  const handle = $("sheet-handle");
  const head = document.querySelector(".map-panel-head");
  const INTERACTIVE_SEL = "input, button, a, select, textarea, summary, label, .map-results";
  const drag = createSheetDragState();

  const finishDrag = (target, event, cancelled) => {
    const result = cancelled
      ? drag.cancel({ target, pointerId: event.pointerId, stops: sheetStops() })
      : drag.up({ target, pointerId: event.pointerId, stops: sheetStops(), isHandle: target === handle });
    if (!result) return;
    panel.classList.remove("dragging");
    if (target.hasPointerCapture?.(event.pointerId)) target.releasePointerCapture(event.pointerId);
    if (result.kind !== "ignore") setSheet(result.targetPx);
  };

  const bindDrag = (target, skipInteractive) => {
    if (!target) return;
    target.addEventListener("pointerdown", (event) => {
      if (!isPhone()) return;
      if (skipInteractive && event.target.closest?.(INTERACTIVE_SEL)) return;
      const started = drag.down({
        target,
        pointerId: event.pointerId,
        clientY: event.clientY,
        timeStamp: event.timeStamp || performance.now(),
        startHeight: panel.getBoundingClientRect().height,
      });
      if (!started) return;
      panel.classList.add("dragging");
      target.setPointerCapture?.(event.pointerId);
    });
    target.addEventListener("pointermove", (event) => {
      const nextH = drag.move({
        target,
        pointerId: event.pointerId,
        clientY: event.clientY,
        timeStamp: event.timeStamp || performance.now(),
      });
      if (nextH !== null) setSheet(nextH);
    });
    target.addEventListener("pointerup", (event) => finishDrag(target, event, false));
    target.addEventListener("pointercancel", (event) => finishDrag(target, event, true));
  };

  bindDrag(handle, false);
  bindDrag(head, true);

  handle.addEventListener("keydown", (event) => {
    const target = nextKeyboardStop(panel.getBoundingClientRect().height, sheetStops(), event.key);
    if (target === null) return;
    event.preventDefault();
    setSheet(target);
  });
}

// Desktop: drag the planner's right edge (or use the arrow keys on it) to make it wider or narrower.
const PANEL_W_KEY = "nyc-transit-panel-width";
const PANEL_MIN_W = 320;
const PANEL_MAX_W = 560;
function initPanelResize() {
  const panel = $("map-panel");
  const handle = el("div", "panel-resize");
  handle.setAttribute("role", "separator");
  handle.setAttribute("aria-orientation", "vertical");
  handle.setAttribute("aria-label", t("map.resizePanel"));
  handle.setAttribute("aria-valuemin", String(PANEL_MIN_W));
  handle.setAttribute("aria-valuemax", String(PANEL_MAX_W));
  handle.tabIndex = 0;
  const apply = (w, keep = true) => {
    const width = Math.round(Math.max(PANEL_MIN_W, Math.min(PANEL_MAX_W, w)));
    panel.style.setProperty("--panel-w", `${width}px`);
    handle.setAttribute("aria-valuenow", String(width));
    if (keep) { try { localStorage.setItem(PANEL_W_KEY, String(width)); } catch (_) {} }
    map?.invalidateSize({ pan: false });
  };
  let saved = 380;
  try { saved = Number(localStorage.getItem(PANEL_W_KEY)) || 380; } catch (_) {}
  apply(saved, false);
  handle.addEventListener("pointerdown", (e) => {
    e.preventDefault();
    handle.setPointerCapture(e.pointerId);
    handle.classList.add("dragging");
    const left = panel.getBoundingClientRect().left;
    const move = (ev) => apply(ev.clientX - left);
    const up = () => {
      handle.classList.remove("dragging");
      handle.removeEventListener("pointermove", move);
      handle.removeEventListener("pointerup", up);
      handle.removeEventListener("pointercancel", up);
    };
    handle.addEventListener("pointermove", move);
    handle.addEventListener("pointerup", up);
    handle.addEventListener("pointercancel", up);
  });
  handle.addEventListener("keydown", (e) => {
    const now = Number(handle.getAttribute("aria-valuenow")) || 380;
    if (e.key === "ArrowRight") { apply(now + 20); e.preventDefault(); }
    if (e.key === "ArrowLeft") { apply(now - 20); e.preventDefault(); }
  });
  panel.append(handle);
}

function setPanel(open, full = false) {
  if (isPhone()) {
    const max = $("map-panel").parentElement.clientHeight;
    setSheet(open ? max * SHEET_STOPS[full ? 1 : 0] : sheetPeekPx());
    return;
  }
  $("map-panel").classList.toggle("collapsed", !open);
  $("panel-toggle").setAttribute("aria-expanded", String(open));
  $("panel-toggle").textContent = t(open ? "map.hide" : "map.show");
}

function nearMe() {
  $("near-me").disabled = true;
  locate().then((position) => {
    const here = { lat: position.coords.latitude, lon: position.coords.longitude };
    const close = nearest(stations, here, NEAR_COUNT);
    if (youAreHere) youAreHere.remove();
    youAreHere = L.marker([here.lat, here.lon], {
      icon: L.divIcon({ className: "", html: '<div class="you-are-here"></div>', iconSize: [18, 18] }),
      title: t("map.youAreHere"),
      keyboard: false,
    }).addTo(map);
    map.flyToBounds([[here.lat, here.lon], ...close.map(({ station }) => [station.lat, station.lon])], { ...panelPadding(), maxZoom: 16, duration: reducedMotion() ? 0 : 0.8 });
    $("near-list").replaceChildren(
      el("p", "meta", t("map.nearTitle")),
      ...close.map(({ station, km }) => stationButton(station, t("map.walk", { min: walkMinutes(km) }))),
    );
  }, locationError).finally(() => { $("near-me").disabled = false; });
}

// ---------- loading ----------

async function loadStatus() {
  try {
    const [status, elevators, alertData] = await Promise.all([
      getJSON("/api/status/"),
      getJSON("/api/elevators/").catch(() => ({ outages })),
      getJSON("/api/alerts/?active=1").catch(() => ({ alerts })),
    ]);
    statuses = status.routes || {};
    outages = elevators.outages || [];
    alerts = alertData.alerts || [];
    const warning = status.warning || elevators.warning;
    $("warning").hidden = !warning;
    $("warning").textContent = warning || "";
  } catch (err) {
    $("warning").hidden = false;
    $("warning").textContent = t("warn.statusFailed", { error: err.message });
  }
  renderChips();
  redraw();
  if (tripResult && !tripOption) renderTripOptions();
  if (tripOption) renderTripDetail();
  const bad = Object.keys(statuses).filter((r) => lineSeverity(r) === "bad").length;
  $("map-message").textContent = bad ? tn("summary.problems", bad) : t("headline.allGood");
}

function setTiles() {
  if (tiles) return;
  tiles = L.tileLayer(TILE_URL, { attribution: ATTRIBUTION, maxZoom: MAX_ZOOM, minZoom: MIN_ZOOM }).addTo(map);
}

// ---------- map styles and full screen ----------

const MAP_STYLES = ["auto", "street", "dark", "lines"]; // auto follows the light/dark setting
const STYLE_KEY = "nyc-transit-map-style";

function applyMapStyle(style) {
  MAP_STYLES.forEach((s) => $("map").classList.toggle(`map-style-${s}`, s === style));
  document.querySelectorAll(".map-style-btn").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.style === style)));
  try { localStorage.setItem(STYLE_KEY, style); } catch (_) {}
}

function savedMapStyle() {
  try { return MAP_STYLES.includes(localStorage.getItem(STYLE_KEY)) ? localStorage.getItem(STYLE_KEY) : "auto"; } catch (_) { return "auto"; }
}

/** A small control under the zoom buttons: map style picker and full screen. */
function addMapControls() {
  const Controls = L.Control.extend({
    options: { position: "topright" },
    onAdd() {
      const box = L.DomUtil.create("div", "leaflet-bar map-controls");
      L.DomEvent.disableClickPropagation(box);
      const styles = el("details", "map-style");
      const summary = el("summary");
      summary.setAttribute("aria-label", t("map.style"));
      summary.title = t("map.style");
      summary.append(icon("layers-2"));
      const menu = el("div", "map-style-menu");
      ["auto", "street", "dark", "lines"].forEach((style) => {
        const button = el("button", "map-style-btn", t(`map.style.${style}`));
        button.type = "button";
        button.dataset.style = style;
        button.addEventListener("click", () => { applyMapStyle(style); styles.open = false; });
        menu.append(button);
      });
      styles.append(summary, menu);
      const full = el("button", "map-full-btn");
      full.type = "button";
      full.setAttribute("aria-label", t("map.fullscreen"));
      full.title = t("map.fullscreen");
      full.append(icon("maximize"));
      full.addEventListener("click", () => {
        const shell = document.querySelector(".map-shell");
        if (document.fullscreenElement) document.exitFullscreen?.();
        else shell.requestFullscreen?.().then(() => map.invalidateSize()).catch(() => {});
      });
      full.hidden = !document.fullscreenEnabled;
      const whole = el("button", "map-whole-btn");
      whole.id = "map-whole-btn";
      whole.type = "button";
      whole.hidden = true;
      whole.setAttribute("aria-label", t("preview.wholeJourney"));
      whole.title = t("preview.wholeJourney");
      whole.append(icon("route"));
      whole.addEventListener("click", () => { highlightLayer.clearLayers(); fitTrip(shownTrip(), true); });
      const context = el("button", "map-context-btn");
      context.id = "map-context-btn";
      context.type = "button";
      context.hidden = true;
      context.setAttribute("aria-label", t("preview.otherTransit"));
      context.setAttribute("aria-pressed", "false");
      context.append(icon("eye"));
      context.addEventListener("click", () => { showContext = !showContext; redraw(); });
      const fitNet = el("button", "map-whole-btn");
      fitNet.id = "map-fit-network-btn";
      fitNet.type = "button";
      fitNet.setAttribute("aria-label", t("map.fitNetwork"));
      fitNet.title = t("map.fitNetwork");
      fitNet.append(icon("map"));
      fitNet.addEventListener("click", () => fitAll(true));
      box.append(styles, whole, context, fitNet, full);
      return box;
    },
  });
  map.addControl(new Controls());
  document.addEventListener("fullscreenchange", () => setTimeout(() => map.invalidateSize(), 50));
  applyMapStyle(savedMapStyle());
}

async function start() {
  map = L.map("map", { zoomControl: false, preferCanvas: true, minZoom: MIN_ZOOM, maxZoom: MAX_ZOOM })
    .setView(NYC_CENTER, START_ZOOM);
  initPanelResize();
  L.control.zoom({ position: "topright" }).addTo(map);
  addMapControls();
  map.createPane("dimmed").style.opacity = String(DIM_OPACITY);
  map.getPane("dimmed").style.zIndex = "390"; // under the normal lines (400)
  dimRenderer = L.canvas({ pane: "dimmed" });
  setTiles();
  onThemeChange(() => { setTiles(); redraw(); });
  map.createPane("tripPane").style.zIndex = "450"; // the chosen journey, above every network line
  map.createPane("tripMarkers").style.zIndex = "640"; // its arrows, labels and change points
  linesLayer.addTo(map);
  tripLayer.addTo(map);
  highlightLayer.addTo(map);
  trainLayer = createTrainLayer(map, {
    visibleRoutes: trainRouteVisible,
    onStation: (id) => { const s = byId.get(id); if (s) { map.closePopup(); openStation(s); } },
  });
  trainLayer.onUpdate(({ count, ok }) => {
    lastTrainUpdate = { count, ok };
    updateTrainStatus();
  });
  initLayers();
  stationsLayer.addTo(map);
  labelsLayer.addTo(map);
  if (window.matchMedia(MOBILE).matches) setPanel(false); // phones: map first, panel one tap away
  map.on("zoomend", () => { drawLines(); drawStations(); updateTrainStatus(); }); // lanes are measured in pixels
  map.on("contextmenu", (e) => placeMenu(e.latlng)); // right-click, or a long press on a phone
  let popupClosedAt = 0; // a click that just closed a popup shouldn't open the menu
  map.on("popupclose", () => { popupClosedAt = Date.now(); });
  map.on("click", (e) => {
    if (Date.now() - popupClosedAt < CLOSE_CLICK_MS) return;
    if (document.body.dataset.tripping === "1" || map.getZoom() >= PLACE_MENU_ZOOM) placeMenu(e.latlng);
  });

  try {
    const data = await getJSON("/api/map/");
    stations = data.stations;
    paths = data.paths;
    shapes = data.shapes || {};
    byId = new Map(stations.map((s) => [s.id, s]));
    // No Metro-North in this map data (not built yet): no switch for it.
    $("show-mnr")?.closest("label")?.toggleAttribute("hidden", !stations.some((s) => s.kind === "mnr"));
    ferryLayer?.redraw(); // its terminals are stations
  } catch (err) {
    $("map-message").textContent = t("map.loadFailed", { error: err.message });
    markReady();
    return;
  }
  fitAll();
  const params = new URLSearchParams(window.location.search);
  if (paths[params.get("line")] || shapes[params.get("line")]) focusLine = params.get("line");
  if (focusLine && isLirr(focusLine)) $("show-lirr").checked = true;
  if (focusLine && isMnr(focusLine) && $("show-mnr")) $("show-mnr").checked = true;
  renderPreferOptions();
  renderLinePicker();
  await loadStatus();
  if (focusLine) setFocus(focusLine);
  const station = byId.get(params.get("station"));
  if (station) openStation(station);
  const from = placeFromUrl(params, "from");
  const to = placeFromUrl(params, "to");
  renderExcludeChips();
  $("trip-step-free").checked = resolveInitialStepFree(params, getPrefs().stepFree, navSettings().stepFree);
  setTripping(Boolean(from || to));
  renderQuickPicks();
  if (params.get("travel") === "walk") setTravel("walk", false);
  if (MODE === "plan" && params.get("ask")) setTimeout(() => applyAsk(params.get("ask").slice(0, 200)), 0);
  const focus = (params.get("focus") || "").split(",").map(Number);
  if (focus.length === 2 && focus.every(Number.isFinite)) setTimeout(() => showSpot({ lat: focus[0], lon: focus[1], label: params.get("focus_name") || "" }), 300);
  if (from || to || MODE === "plan") {
    setPanel(true);
    if (from) { tripFrom = from; $("trip-from").value = placeName(from); }
    if (to) setTripTo(to);
    else if (MODE === "plan" && !isPhone()) $(from ? "trip-to" : "trip-from").focus();
    if (params.get("from") === "here") useMyLocation();
  }
  let showTrains = true;
  try { showTrains = localStorage.getItem(TRAINS_KEY) !== "0"; } catch (_) {}
  setTrains(showTrains);
  const navSaved = savedNav();
  const samePlace0 = (a, b) => (!a && !b) || (a && b && (a.id ? a.id === b.id : a.lat === b.lat && a.lon === b.lon));
  if (navSaved && ((!from && !to) || (samePlace0(from, navSaved.from) && samePlace0(to, navSaved.to)))) {
    tripFrom = navSaved.from; tripTo = navSaved.to;
    $("trip-from").value = placeName(tripFrom); $("trip-to").value = placeName(tripTo);
    openNavigation(navSaved.option, navSaved);
  }
  const saved = navSaved ? null : loadJourney();
  const samePlace = (a, b) => (!a && !b) || (a && b && (a.id ? a.id === b.id : a.lat === b.lat && a.lon === b.lon));
  if (saved && ((!from && !to) || (samePlace(from, saved.from) && samePlace(to, saved.to)))) {
    tripFrom = saved.from; tripTo = saved.to;
    $("trip-from").value = placeName(tripFrom); $("trip-to").value = placeName(tripTo);
    startJourney(saved.option, saved);
  }
  setInterval(loadStatus, REFRESH_MS);
  markReady();
}

$("map-query").addEventListener("input", renderResults);
$("only-problems").addEventListener("change", () => { if (focusLine) setFocus(null); else redraw(); });
$("step-free").addEventListener("change", drawStations);
$("show-lirr").addEventListener("change", () => { if (focusLine && isLirr(focusLine)) setFocus(null); else redraw(); });
$("show-mnr")?.addEventListener("change", () => { if (focusLine && isMnr(focusLine)) setFocus(null); else redraw(); });
$("near-me").addEventListener("click", nearMe);
$("panel-toggle").addEventListener("click", () => setPanel($("map-panel").classList.contains("collapsed")));
initSheet();
initNearby();
/** Where to rank search answers around: the trip's start, else the map view when zoomed in. */
function searchArea(end) {
  const start = end === "to" ? tripFrom : null;
  if (start?.here) return start.here;
  if (Number.isFinite(start?.lat)) return start;
  if (start?.id) { const s = byId.get(start.id); if (s && Number.isFinite(s.lat)) return s; }
  if (!map || map.getZoom() < 12) return null;
  const c = map.getCenter();
  return { lat: c.lat, lon: c.lng };
}
const tripSearch = {
  from: attachPlaceSearch({
    input: $("trip-from"), results: $("trip-from-results"), stations: () => stations, allowHere: true, near: () => searchArea("from"),
    onPick: (place) => setTripFrom(place), onHere: useMyLocation, onClear: () => { tripFrom = null; },
  }),
  to: attachPlaceSearch({
    input: $("trip-to"), results: $("trip-to-results"), stations: () => stations, near: () => searchArea("to"),
    onPick: (place) => setTripTo(place), onClear: () => { tripTo = null; },
  }),
};
$("trip-here").addEventListener("click", useMyLocation);
$("trip-swap").addEventListener("click", () => {
  const [from, to] = [tripFrom, tripTo];
  tripFrom = to;
  tripTo = from && !from.here ? from : null; // "my location" can't be a destination
  $("trip-from").value = tripFrom?.name || "";
  $("trip-to").value = tripTo?.name || "";
  maybePlan();
});
$("trip-prefer").addEventListener("change", maybePlan);
$("trip-step-free").addEventListener("change", () => { renderQuickPicks(); maybePlan(); });
$("trip-when").addEventListener("change", () => {
  $("trip-time").hidden = $("trip-when").value === "now";
  if (!$("trip-time").hidden && !$("trip-time").value) {
    const soon = new Date(Date.now() + 15 * 60 * 1000);
    $("trip-time").value = nyInputValue(soon);
  }
  maybePlan();
});
$("trip-time").addEventListener("change", maybePlan);
$("trip-share").addEventListener("click", shareTrip);
document.querySelectorAll(".mode-btn").forEach((b) => b.addEventListener("click", () => setMode(b.dataset.mode, !tripModes.has(b.dataset.mode))));
$("line-pick").addEventListener("change", (event) => setFocus(event.target.value || null));
$("trip-back").addEventListener("click", () => { closeTripDetail(); refreshAfterReconnect(); });
$("trip-start").addEventListener("click", () => openNavigation());
document.querySelectorAll(".travel-btn").forEach((b) => b.addEventListener("click", () => setTravel(b.dataset.travel)));
$("nav-settings-open").addEventListener("click", () => openNavSettings());
$("trip-report").addEventListener("click", () => openFeedback({
  journey: tripFrom && tripTo ? { from: tripFrom, to: tripTo, legs: tripOption?.legs || [], basis: tripResult?.basis } : null,
}));

const MAX_WALK_STEPS = [400, 800, 1200, 1600]; // metres; labelled in the rider's units
/** The planner's "Leave out" and "Walk at most" choices, from Navigation settings (kept on this device). */
function renderRoutingPrefs() {
  const s = navSettings();
  document.querySelectorAll("[data-pref]").forEach((box) => { box.checked = !!s[box.dataset.pref]; });
  const select = $("trip-max-walk");
  const any = el("option", null, t("pref.anyWalk"));
  any.value = "";
  select.replaceChildren(any, ...MAX_WALK_STEPS.map((m) => { const o = el("option", null, distanceText(m)); o.value = String(m); return o; }));
  select.value = MAX_WALK_STEPS.includes(Number(s.maxWalk)) ? String(s.maxWalk) : "";
}
document.querySelectorAll("[data-pref]").forEach((box) => box.addEventListener("change", () => {
  saveNavSettings({ [box.dataset.pref]: box.checked });
  maybePlan();
}));
$("trip-max-walk").addEventListener("change", (event) => { saveNavSettings({ maxWalk: event.target.value }); maybePlan(); });
renderRoutingPrefs();
// Step-free by default (Navigation settings), unless the link says otherwise.
if (navSettings().stepFree && !new URLSearchParams(window.location.search).has("step_free")) $("trip-step-free").checked = true;
$("station-back").addEventListener("click", closeStationPanel);
$("show-trains").addEventListener("change", (event) => setTrains(event.target.checked));
$("trip-commute").addEventListener("click", toggleCommute);
initShell({ onLanguage: () => {
  renderChips(); renderResults(); renderPreferOptions(); renderLinePicker(); renderLineStops(); renderExcludeChips(); renderRoutingPrefs(); redraw();
  if (tripResult) renderTripOptions();
  if (tripFrom?.here || tripFrom?.savedHere) $("trip-from").value = placeName(tripFrom);
  renderQuickPicks();
  setPanel(!$("map-panel").classList.contains("collapsed"));
} });
window.addEventListener("online", () => { reconnected = true; refreshAfterReconnect(); });
start();
