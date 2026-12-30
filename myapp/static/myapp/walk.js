// Walking directions for the first and last walks of a trip (door to station, station to door).
//   /api/walk/?from=lat,lon&to=lat,lon   route + turn-by-turn steps (see walking.py)
// The router is a free public OpenStreetMap service; when it can't answer, the server sends a
// labelled straight-line estimate with no steps, and we say so rather than drawing a fake route.

import { el, icon } from "./components.js";
import { duration, locale, t } from "./i18n.js";
import { getJSON } from "./shell.js";
import "./i18n-nav.js";
import { navSettings } from "./nav-settings.js";

const FT_PER_M = 3.28084;
const M_PER_MI = 1609.344;
const FEET_UNTIL_M = 0.1 * M_PER_MI; // under a tenth of a mile, say feet
const FEET_ROUND = 50;
const WALK_TIMEOUT_MS = 9000;
const TILE_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
const MINI_MAX_ZOOM = 18;
const ROUTE_BLUE = "#1a73e8";
const KIND_ICONS = { elevator: "accessibility", ramp: "accessibility", escalator: "move-up-right" };

const answers = new Map(); // "lat,lon>lat,lon" -> Promise<walk>

const pointText = (p) => `${Number(p.lat).toFixed(5)},${Number(p.lon).toFixed(5)}`;

/** The two ends of a walk leg: from the door (or station exit) to the station entrance (or door). */
export function walkEnds(leg) {
  if (!Number.isFinite(leg?.from?.lat) || !Number.isFinite(leg?.to?.lat)) return null;
  const from = leg.exit && Number.isFinite(leg.exit.lat) ? leg.exit : leg.from;
  const to = leg.entrance && Number.isFinite(leg.entrance.lat) ? leg.entrance : leg.to;
  return { from, to };
}

/** Street walks only: to or from an address/place, not changes inside or between stations. */
export const isStreetWalk = (leg) => leg?.kind === "walk" && !leg.transfer && !!walkEnds(leg) && (!leg.from.id || !leg.to.id);

/** Which walking rules this code expects (A2-22). Sent with every /api/walk/ request, so a walk the browser kept
 *  under older rules (they were cacheable for a day) is never reused; and saved trips and navigation carry it, so
 *  one saved under older rules isn't either. Bump it whenever the server's walking or access rules change.
 *  2: no walk across water (A2-19), none from a JFK terminal (CL-70), no straight line for an unchecked walk (N9).
 *  3: a routed walk with a ferry step, or whose ends were moved too far, isn't trusted either (A2-23). */
export const ROUTING_RULES_VERSION = 3;

/** The walk between two points; a street route is kept for the page's life (and by the server/browser for a day). */
export function fetchWalk(from, to) {
  const key = `${pointText(from)}>${pointText(to)}`;
  if (!answers.has(key)) {
    const request = getJSON(`/api/walk/?from=${pointText(from)}&to=${pointText(to)}&v=${ROUTING_RULES_VERSION}`, { timeout: WALK_TIMEOUT_MS });
    // Only a street route is kept. After a failure, or the server's own estimate (the router was busy or down), ask
    // again next time, or the straight-line guide would stay until the page is reloaded (N5).
    request.then((walk) => { if (walk?.estimated !== false) answers.delete(key); }, () => answers.delete(key));
    answers.set(key, request);
  }
  return answers.get(key);
}

export const walkForLeg = (leg) => {
  if (leg?.route?.geometry) return Promise.resolve(leg.route); // a chosen other way
  const ends = walkEnds(leg);
  return ends ? fetchWalk(ends.from, ends.to) : Promise.reject(new Error("no ends"));
};

const METRES_ROUND = 10;

/** "400 ft" / "0.7 mi", or "120 m" / "1.2 km" with metric units (Navigation settings). */
export function distanceText(metres, units = navSettings().units) {
  if (units === "metric") {
    if (metres < 1000) return t("walk.m", { n: Math.max(METRES_ROUND, Math.round(metres / METRES_ROUND) * METRES_ROUND) });
    return t("walk.km", { n: (metres / 1000).toFixed(1) });
  }
  if (metres < FEET_UNTIL_M) return t("walk.ft", { n: Math.max(FEET_ROUND, Math.round((metres * FT_PER_M) / FEET_ROUND) * FEET_ROUND) });
  return t("walk.mi", { n: (metres / M_PER_MI).toFixed(1) });
}

const MODIFIER_KEYS = {
  left: "left", right: "right", "slight left": "slightLeft", "slight right": "slightRight",
  "sharp left": "sharpLeft", "sharp right": "sharpRight", uturn: "uturn", straight: "straight",
};

/** One turn-by-turn step as words: "Turn left onto West 45th Street". */
export function stepText(step, place = "") {
  const road = (step.name || "").trim();
  const named = (key) => (road ? t(`walk.${key}`, { road }) : t(`walk.${key}NoName`));
  switch (step.type) {
    case "depart": return road ? t("walk.depart", { road }) : t("walk.departNoName");
    case "arrive": return place ? t("walk.arriveAt", { place }) : t("walk.arrive");
    case "head": return t("walk.head", { dir: t(`walk.dir.${step.compass || "N"}`) });
    case "roundabout": case "rotary": case "exit roundabout": case "exit rotary": return named("roundabout");
    default: return named(MODIFIER_KEYS[step.modifier] || "straight");
  }
}

/** "Enter at the NW corner of 6th Ave & 50th St · elevator" */
export function doorText(door, entering = true) {
  if (!door) return "";
  const where = door.streets ? t("exit.corner", { corner: door.corner, streets: door.streets }) : t("exit.side", { corner: door.corner });
  return t(entering ? "walk.enterAt" : "walk.exitAt", { place: where });
}

/** "NE corner, 6th Ave & 50th St" */
export const exitLabel = (exit) => (exit.streets ? t("exit.corner", { corner: exit.corner, streets: exit.streets }) : t("exit.side", { corner: exit.corner }));

/**
 * Show a spot (or a walking route) on the app's own map. The planner page listens for this; on
 * other pages it opens the planner's map at that spot. Never sends anyone to another maps app.
 */
export function showOnMap({ lat, lon, label = "", route = null }) {
  const event = new CustomEvent("nyc:show-on-map", { detail: { lat, lon, label, route }, cancelable: true });
  if (window.dispatchEvent(event) && Number.isFinite(lat)) {
    window.location.href = `/plan/?focus=${lat},${lon}&focus_name=${encodeURIComponent(label)}`;
  }
}

function doorLine(door, entering) {
  const line = el("button", "walk-door");
  line.type = "button";
  line.addEventListener("click", () => showOnMap({ lat: door.lat, lon: door.lon, label: doorText(door, entering) }));
  line.append(icon(KIND_ICONS[door.kind] || (entering ? "log-in" : "log-out")));
  const text = el("span");
  text.append(el("strong", null, doorText(door, entering)));
  if (door.kind) text.append(el("span", "meta", t(`exit.kind.${door.kind}`)));
  line.append(text);
  return line;
}

/**
 * The street part of a walk leg: which entrance/exit, then (once loaded) distance, a
 * collapsible turn-by-turn list and the map credit. onRoute(walk) lets the map draw the line.
 */
export function walkDetails(leg, { onRoute, legIndex = null, map = false } = {}) {
  const box = el("div", "walk-details");
  if (leg.exit) box.append(doorLine(leg.exit, false));
  if (leg.entrance) box.append(doorLine(leg.entrance, true));
  if (!walkEnds(leg)) return box;
  const status = el("p", "meta walk-status", t("walk.loading"));
  status.setAttribute("aria-live", "polite");
  box.append(status);
  walkForLeg(leg).then((walk) => {
    status.textContent = t("walk.summary", { min: Math.max(1, Math.round(walk.duration_s / 60)), dist: distanceText(walk.distance_m) });
    if (walk.estimated) {
      box.append(el("p", "meta walk-estimated", t("walk.estimated")));
      return;
    }
    if (walk.steps?.length) {
      const steps = el("details", "walk-steps");
      const summary = el("summary");
      summary.append(icon("footprints"), document.createTextNode(t("walk.steps")));
      const list = el("ol", "walk-step-list");
      const place = leg.to?.name || "";
      for (const step of walk.steps) {
        const item = el("li");
        item.append(el("span", null, stepText(step, place)));
        if (step.distance_m >= 1 && step.type !== "arrive") item.append(el("span", "meta", distanceText(step.distance_m)));
        list.append(item);
      }
      steps.append(summary, list);
      box.append(steps);
    }
    const credit = el("p", "meta walk-credit");
    credit.append(document.createTextNode(`${walk.attribution || "© OpenStreetMap contributors"} · `));
    const fix = el("a", null, t("walk.fix"));
    fix.href = walk.fix_the_map || "https://www.openstreetmap.org/fixthemap";
    fix.target = "_blank";
    fix.rel = "noopener";
    credit.append(fix);
    box.append(credit);
    if (map) box.append(miniMap(walk, leg), walkActions(walk, legIndex));
    onRoute?.(walk);
  }).catch(() => { status.textContent = t("walk.failed"); });
  return box;
}

/** "Show on map" and "Start navigation" for one walk. */
function walkActions(walk, legIndex) {
  const row = el("div", "walk-actions");
  const show = el("button", "btn small");
  show.type = "button";
  show.append(icon("map"), document.createTextNode(t("walk.showOnMap")));
  show.addEventListener("click", () => showOnMap({ route: walk.geometry }));
  row.append(show);
  if (Number.isInteger(legIndex)) {
    const go = el("button", "btn small primary");
    go.type = "button";
    go.append(icon("navigation"), document.createTextNode(t("nav.start")));
    go.addEventListener("click", () => window.dispatchEvent(new CustomEvent("nyc:navigate-walk", { detail: { legIndex } })));
    row.append(go);
  }
  return row;
}

/**
 * A small map of the walk inside the trip step: the street route in blue, where you start and
 * end. Built only when it scrolls into view (Leaflet is on the planner page).
 */
export function miniMap(walk, leg, onOpen = () => showOnMap({ route: walk.geometry })) {
  const box = el("div", "walk-minimap");
  box.setAttribute("role", "button");
  box.tabIndex = 0;
  box.setAttribute("aria-label", `${t("walk.mapLabel", { place: leg.to?.name || "" })} — ${t("preview.showOnMap")}`);
  const L = globalThis.L || globalThis.window?.L;
  if (!L || !(walk.geometry?.length > 1)) { box.hidden = true; return box; }
  const openMap = () => onOpen(walk.geometry);
  box.addEventListener("click", openMap);
  // Activate on Enter/Space before lazy build() so keyboard users can open the map immediately.
  box.addEventListener("keydown", (event) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      openMap();
    }
  });
  const build = () => {
    if (box.dataset.built) return;
    box.dataset.built = "1";
    const mini = L.map(box, { zoomControl: false, attributionControl: false, dragging: false, scrollWheelZoom: false, doubleClickZoom: false,
      boxZoom: false, keyboard: false, tap: false, touchZoom: false });
    L.tileLayer(TILE_URL, { maxZoom: MINI_MAX_ZOOM, attribution: "© OpenStreetMap" }).addTo(mini);
    const line = walk.estimated ? { dashArray: "2 10" } : {};
    L.polyline(walk.geometry, { color: "#0b4bb3", weight: 8, opacity: 0.9, interactive: false }).addTo(mini);
    L.polyline(walk.geometry, { color: ROUTE_BLUE, weight: 5, interactive: false, ...line }).addTo(mini);
    const dot = (p, cls) => L.marker(p, { icon: L.divIcon({ className: "", html: `<span class="mini-dot ${cls}"></span>`, iconSize: [14, 14] }), interactive: false, keyboard: false }).addTo(mini);
    dot(walk.geometry[0], "start");
    dot(walk.geometry[walk.geometry.length - 1], "end");
    mini.fitBounds(walk.geometry, { padding: [16, 16], maxZoom: MINI_MAX_ZOOM - 1 });
  };
  if (typeof IntersectionObserver === "function") {
    const seen = new IntersectionObserver((entries) => {
      if (entries.some((e) => e.isIntersecting)) { seen.disconnect(); build(); }
    });
    (globalThis.requestAnimationFrame || ((fn) => setTimeout(fn, 0)))(() => seen.observe(box));
  } else (globalThis.requestAnimationFrame || ((fn) => setTimeout(fn, 0)))(build);
  return box;
}

// ---------- walking-only trips ----------

const clock = (date) => date.toLocaleTimeString(locale(), { hour: "numeric", minute: "2-digit" });
const plainPoint = (p) => ({ id: null, name: p.name || "", lat: p.lat, lon: p.lon });

/** A trip option that is just a walk, in the same shape the planner's options have. */
export function walkOption(from, to, walk, { other = false } = {}) {
  const minutes = Math.max(1, Math.round(walk.duration_s / 60));
  const now = Date.now() / 1000;
  return {
    walk_only: true, minutes, labels: ["walk"], transfers: 0, stops: 0, walk_m: Math.round(walk.distance_m),
    leave_at: now, arrive_at: now + walk.duration_s, estimated: !!walk.estimated,
    legs: [{ kind: "walk", from: plainPoint(from), to: plainPoint(to), minutes, final: true, ...(other ? { route: walk } : {}) }],
    other, alternatives: other ? [] : (walk.alternatives || []).map((alt) => walkOption(from, to, alt, { other: true })),
  };
}

/** The card for a walking-only option: time, distance, arrival; "Walking is faster" when it is. */
export function walkCard(option, { faster = false, onOpen } = {}) {
  const card = el("article", `trip-option route-card walk-option${faster ? " best" : ""}`);
  const open = el("button", "trip-option-open");
  open.type = "button";
  const top = el("div", "trip-option-top");
  const head = el("span", "trip-option-head");
  head.append(el("strong", "trip-minutes", duration(option.minutes)));
  if (faster) head.append(el("span", "trip-tag fastest", t("walk.faster")));
  if (option.other) head.append(el("span", "trip-tag", t("walk.otherWay")));
  top.append(head);
  const what = el("p", "walk-option-what");
  what.append(icon("footprints"), el("span", null, t("walk.only")));
  open.append(top, what, el("p", "trip-when-line", t("walk.onlyFacts", {
    dist: distanceText(option.walk_m), time: clock(new Date(option.arrive_at * 1000)),
  })));
  if (option.estimated) open.append(el("p", "trip-when-line walk-estimated", t("walk.estimated")));
  open.addEventListener("click", () => onOpen?.());
  card.append(open);
  return card;
}

/** When you'd get there on a planner option, in epoch seconds (live wait included when known). */
export function arrivalOf(option, waitMinutes = 0) {
  if (Number.isFinite(option.arrive_at)) return option.arrive_at;
  return Date.now() / 1000 + (option.minutes + waitMinutes) * 60;
}
