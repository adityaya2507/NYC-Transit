// The live subway map: every line in its color, glowing red or amber where there's a
// problem, and every station colored by how its lines are doing.
//   /api/map/        stations with coordinates + line shapes (from the bundled catalog)
//   /api/status/     one status per line
//   /api/elevators/  elevator/escalator outages

import { LINE_COLORS, LINE_ORDER, accessibilityText, bullet, el, icon, longName, statusWord } from "./components.js";
import { elevatorsOutAt, nearest, severity, stationSeverity, walkMinutes } from "./geo.js";
import { t, tn } from "./i18n.js";
import { getJSON, initShell, toast } from "./shell.js";
import { searchStations } from "./stations.js";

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
const GLOW_WEIGHT = 13;
const DIM_OPACITY = 0.12;
const TILE_URL = "https://{s}.basemaps.cartocdn.com/{theme}/{z}/{x}/{y}{r}.png";
const TILE_THEMES = { light: "light_all", dark: "dark_all" };
const ATTRIBUTION = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors &copy; <a href="https://carto.com/attributions">CARTO</a>';
const STEP_FREE = "ADA accessible";
const MOBILE = "(max-width: 760px)";

const $ = (id) => document.getElementById(id);
const darkQuery = window.matchMedia("(prefers-color-scheme: dark)");

let stations = [];
let byId = new Map();
let paths = {};
let statuses = {};
let outages = [];
let focusLine = null;
let openStationId = null;
let youAreHere = null;
let map;
let tiles;
const linesLayer = L.layerGroup();
const stationsLayer = L.layerGroup();
const markers = new Map(); // station id -> circle marker

const cssVar = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
const lineSeverity = (route) => severity(statuses[route]?.status);
const reducedMotion = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

// ---------- drawing ----------

function lineVisible(route) {
  if (focusLine) return route === focusLine;
  if ($("only-problems").checked) return lineSeverity(route) !== "good";
  return true;
}

function drawLines() {
  linesLayer.clearLayers();
  const glow = { bad: cssVar("--bad"), planned: cssVar("--planned-mark") };
  // Good lines first, so problem lines (and their glow) sit on top.
  const order = Object.keys(paths).sort((a, b) => (lineSeverity(b) === "good") - (lineSeverity(a) === "good"));
  for (const route of order) {
    const visible = lineVisible(route);
    const kind = lineSeverity(route);
    for (const stretch of paths[route]) {
      const points = stretch.map((id) => byId.get(id)).filter(Boolean).map((s) => [s.lat, s.lon]);
      if (visible && glow[kind]) {
        L.polyline(points, { color: glow[kind], weight: GLOW_WEIGHT, opacity: 0.38, interactive: false, lineCap: "round" }).addTo(linesLayer);
      }
      L.polyline(points, {
        color: LINE_COLORS[route] || "#808183",
        weight: LINE_WEIGHT,
        opacity: visible ? 0.95 : DIM_OPACITY,
        interactive: false,
        lineCap: "round",
        lineJoin: "round",
      }).addTo(linesLayer);
    }
  }
}

function stationRadius() {
  const zoom = map.getZoom();
  return zoom >= 15 ? 7 : zoom >= 13 ? 5 : zoom >= 12 ? 4 : 3;
}

function stationStyle(station) {
  const kind = stationSeverity(station, statuses);
  const stepFree = $("step-free").checked && station.accessibility === STEP_FREE;
  const onFocus = !focusLine || station.lines.includes(focusLine);
  const onVisible = station.lines.some(lineVisible);
  const shown = onFocus && onVisible;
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
      const marker = L.circleMarker([station.lat, station.lon], stationStyle(station));
      marker.bindTooltip(station.name, { direction: "top", offset: [0, -6] });
      marker.bindPopup(() => popupFor(station), { maxWidth: 300 });
      marker.on("popupopen", () => { openStationId = station.id; });
      marker.on("popupclose", () => { if (openStationId === station.id) openStationId = null; });
      marker.addTo(stationsLayer);
      markers.set(station.id, marker);
    }
  } else {
    stations.forEach((s) => markers.get(s.id).setStyle(stationStyle(s)));
  }
}

function redraw() {
  drawLines();
  drawStations();
  if (openStationId) markers.get(openStationId)?.setPopupContent(popupFor(byId.get(openStationId)));
}

// ---------- station popup ----------

function popupFor(station) {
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
  box.append(link);
  return box;
}

function openStation(station) {
  const marker = markers.get(station.id);
  map.flyTo([station.lat, station.lon], Math.max(map.getZoom(), FOCUS_ZOOM), { duration: reducedMotion() ? 0 : 0.8 });
  map.once("moveend", () => marker.openPopup());
  if (window.matchMedia(MOBILE).matches) setPanel(false);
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

function renderResults() {
  const query = $("map-query").value.trim();
  const results = query ? searchStations(stations, query).slice(0, MAX_RESULTS) : [];
  $("map-results").replaceChildren(
    ...(query && !results.length ? [el("p", "meta", t("station.none"))] : results.map((s) => stationButton(s))),
  );
}

function renderChips() {
  const routes = LINE_ORDER.filter((r) => paths[r]);
  $("line-chips").replaceChildren(...routes.map((route) => {
    const chip = el("button", `line-chip ${lineSeverity(route)}`);
    chip.type = "button";
    chip.setAttribute("aria-pressed", String(focusLine === route));
    chip.setAttribute("aria-label", `${longName(route)}: ${statusWord(statuses[route]?.status)}`);
    chip.title = `${longName(route)}: ${statusWord(statuses[route]?.status)}`;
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
  if (route) {
    const points = stations.filter((s) => s.lines.includes(route)).map((s) => [s.lat, s.lon]);
    if (points.length) map.flyToBounds(points, { ...panelPadding(), duration: reducedMotion() ? 0 : 0.8 });
  }
}

// Room for the panel, so the city isn't hidden behind it.
function panelPadding() {
  const panel = $("map-panel").getBoundingClientRect();
  return window.matchMedia(MOBILE).matches
    ? { paddingTopLeft: [20, 20], paddingBottomRight: [20, panel.height + 20] }
    : { paddingTopLeft: [panel.right + 20, 20], paddingBottomRight: [20, 20] };
}

function fitAll() {
  map.fitBounds(stations.map((s) => [s.lat, s.lon]), { ...panelPadding(), animate: false });
}

function setPanel(open) {
  $("map-panel").classList.toggle("collapsed", !open);
  $("panel-toggle").setAttribute("aria-expanded", String(open));
  $("panel-toggle").textContent = t(open ? "map.hide" : "map.show");
}

function nearMe() {
  if (!("geolocation" in navigator)) { toast(t("map.noLocation")); return; }
  $("near-me").disabled = true;
  navigator.geolocation.getCurrentPosition((position) => {
    $("near-me").disabled = false;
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
  }, () => {
    $("near-me").disabled = false;
    toast(t("map.noLocation"));
  }, { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 });
}

// ---------- loading ----------

async function loadStatus() {
  try {
    const [status, elevators] = await Promise.all([
      getJSON("/api/status/"),
      getJSON("/api/elevators/").catch(() => ({ outages })),
    ]);
    statuses = status.routes || {};
    outages = elevators.outages || [];
    const warning = status.warning || elevators.warning;
    $("warning").hidden = !warning;
    $("warning").textContent = warning || "";
  } catch (err) {
    $("warning").hidden = false;
    $("warning").textContent = t("warn.statusFailed", { error: err.message });
  }
  renderChips();
  redraw();
  const bad = Object.keys(statuses).filter((r) => lineSeverity(r) === "bad").length;
  $("map-message").textContent = bad ? tn("summary.problems", bad) : t("headline.allGood");
}

function setTiles() {
  if (tiles) tiles.remove();
  const theme = darkQuery.matches ? TILE_THEMES.dark : TILE_THEMES.light;
  tiles = L.tileLayer(TILE_URL.replace("{theme}", theme), {
    attribution: ATTRIBUTION, subdomains: "abcd", maxZoom: MAX_ZOOM, minZoom: MIN_ZOOM,
  }).addTo(map);
}

async function start() {
  map = L.map("map", { zoomControl: false, preferCanvas: true, minZoom: MIN_ZOOM, maxZoom: MAX_ZOOM })
    .setView(NYC_CENTER, START_ZOOM);
  L.control.zoom({ position: "topright" }).addTo(map);
  setTiles();
  darkQuery.addEventListener?.("change", () => { setTiles(); redraw(); });
  linesLayer.addTo(map);
  stationsLayer.addTo(map);
  if (window.matchMedia(MOBILE).matches) setPanel(false); // phones: map first, panel one tap away
  map.on("zoomend", drawStations);

  try {
    const data = await getJSON("/api/map/");
    stations = data.stations;
    paths = data.paths;
    byId = new Map(stations.map((s) => [s.id, s]));
  } catch (err) {
    $("map-message").textContent = t("map.loadFailed", { error: err.message });
    return;
  }
  fitAll();
  const params = new URLSearchParams(window.location.search);
  if (paths[params.get("line")]) focusLine = params.get("line");
  await loadStatus();
  if (focusLine) setFocus(focusLine);
  const station = byId.get(params.get("station"));
  if (station) openStation(station);
  setInterval(loadStatus, REFRESH_MS);
}

$("map-query").addEventListener("input", renderResults);
$("only-problems").addEventListener("change", () => { if (focusLine) setFocus(null); else redraw(); });
$("step-free").addEventListener("change", drawStations);
$("near-me").addEventListener("click", nearMe);
$("panel-toggle").addEventListener("click", () => setPanel($("map-panel").classList.contains("collapsed")));
initShell({ onLanguage: () => { renderChips(); renderResults(); redraw(); setPanel(!$("map-panel").classList.contains("collapsed")); } });
start();
