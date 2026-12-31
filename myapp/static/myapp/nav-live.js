// Live, full-screen turn-by-turn navigation (like a phone maps app) for one trip option:
// walking legs follow your GPS along the real street route (rerouting if you go another way),
// subway legs are followed from the timetable with "I'm on the train" / "I got off" taps
// (GPS doesn't work underground), and the last walk takes you to the door.
// Location is only used while navigation is open, only on this device, and only after the
// browser asks you. Voice uses the browser's own text-to-speech and can be muted.

import { BUS_COLOR, LINE_COLORS, bullet, el, icon } from "./components.js";
import { getLang, t, tn } from "./i18n.js";
import { track } from "./feedback.js";
import { getJSON } from "./shell.js";
import { clockText, departuresFor, rideArrivals, serviceText } from "./trip.js";
import { rideProgress, rideProgressPercent } from "./journey.js";
import { ROUTING_RULES_VERSION, distanceText, doorText, fetchWalk, stepText, walkEnds } from "./walk.js";
import {
  airtrainStep, bearing, blendHeading, boardedShift, boarding, busLike, cameraZoom, captureTime, changeHow, cumulative, distanceM, filterFix, guidance, isShuttle, matchRoute, navStages, nextLive,
  offRouteCheck, oncePerJourney, pointAlong, reachedEnd, rideCheck, rideSeconds, routeBearing, sideOf, smooth, snapToRoute, STILL_MS, straightRoute,
  tripAhead, turnCue, turnList, unsureCueKey, upcomingStops,
} from "./nav-core.js";
import { navSettings, openNavSettings, paced } from "./nav-settings.js";
import { createVoice, VOICE_KEY, VOICE_LANGS } from "./voice.js";
export { VOICE_LANGS };
import "./i18n-nav.js";

const STORE_KEY = "nyc-transit-nav";
const MUTE_KEY = "nyc-transit-nav-muted";
const MAX_AGE_MS = 4 * 60 * 60 * 1000;
const NO_WALK_STATUS = 404; // /api/walk/: there's no walking path here at all (JFK's terminals), so no saved copy counts
const FOLLOW_ZOOM = 18;
const ROUTE_BLUE = "#1a73e8";
const ROUTE_CASING = "#0b4bb3";
const ARROW_EVERY_M = 40; // direction arrows along the walking route
const LOOK_AHEAD_M = 25; // the camera looks a little ahead of you on the route
const NEAR_STATION_M = 150; // above ground this close to your stop: "Off the train?"
const HEADING_MIN_MOVE_M = 4; // compute a heading from two fixes at least this far apart
const ARRIVALS_POLL_MS = 30000;
const TICK_MS = 10000;
const FRESH_FIX_MS = 30000;
const WEAK_ACCURACY_M = 50; // worse than this: say the GPS is weak (and don't reroute on it)
const STALE_FIX_MS = 20000; // no fix for this long: grey dot, "last known position"
const PROGRESS_STEP_M = 3; // redraw the walked/remaining split after moving this far
const ROUTE_DONE = "#9aa3ad";
const ARROWS = {
  left: "corner-up-left", right: "corner-up-right", "slight left": "arrow-up-left", "slight right": "arrow-up-right",
  "sharp left": "corner-up-left", "sharp right": "corner-up-right", uturn: "undo-2", straight: "arrow-up",
};

export function savedNav() {
  try {
    const saved = JSON.parse(localStorage.getItem(STORE_KEY) || "null");
    // a trip saved under older walking rules (its routes may cross water or leave a JFK terminal on foot) isn't resumed (A2-22)
    return saved && Date.now() - saved.at < MAX_AGE_MS && saved.rules === ROUTING_RULES_VERSION ? saved : null;
  } catch (_) { return null; }
}

function save(state) { try { localStorage.setItem(STORE_KEY, JSON.stringify({ ...state, at: Date.now(), rules: ROUTING_RULES_VERSION })); } catch (_) {} }
export function clearNav() { try { localStorage.removeItem(STORE_KEY); } catch (_) {} }

/** The spoken cue for boarding a train: the line and direction, then whether it runs express or local
 *  on this ride when the published patterns say so (CL-40), so a rider listening alone knows which of
 *  the trains on a shared platform to take. */
export function trainBoardSpeech(leg) {
  const board = t("nav.sayBoard", { line: leg.route, toward: leg.toward?.[0] || "", stops: leg.stops?.length ? leg.stops.length - 1 : "" });
  const service = serviceText(leg);
  return service ? `${board} ${service}` : board;
}

/** "bus" / "boat" / "train": what the rider is waiting for. */
const vehicle = (leg) => (busLike(leg) ? "bus" : leg?.mode === "ferry" ? "boat" : "train");

const muted = () => { try { return localStorage.getItem(MUTE_KEY) === "1"; } catch (_) { return false; } };

/**
 * Open navigation. opts: {map, L, option, from, to, stage?, shift?, onEnd(), onReplan(fromPlace)}
 * Returns {stop()}.
 */
export function startNavigation(opts) {
  const { map, L, option } = opts;
  const stages = navStages(option);
  let index = Math.min(opts.stage || 0, stages.length - 1);
  let shift = Number.isFinite(opts.shift) ? opts.shift : 0; // s late vs the plan (negative: early), after "I'm on the train"
  let route = null; // current walking route
  let routeFor = -1;
  let stepsOpen = false; // "All steps" opened by the rider
  let stopsOpen = false; // "All upcoming stops" opened by the rider
  let routeLayer = null;
  let fix = null; // {lat, lon, accuracy, heading, at}
  let lastFix = null;
  let heading = null;
  let follow = true;
  let headingUp = false;
  let watchId = null;
  let wakeLock = null;
  const preferredVoice = () => { try { return localStorage.getItem(VOICE_KEY) || null; } catch (_) { return null; } };
  const voice = createVoice({
    synth: window.speechSynthesis,
    Utterance: window.SpeechSynthesisUtterance,
    lang: () => VOICE_LANGS[getLang()] || "en-US",
    muted,
    preferredVoice,
  });
  let departures = null; // minutes until each live one, as of departuresAt
  let departuresAt = 0;
  const alerted = new Set(); // one spoken alert per stage and kind (approaching, next stop, missed)
  function alertOnce(id, text) {
    if (alerted.has(id)) return;
    alerted.add(id);
    say(text, "urgent"); // approaching your stop, next stop, missed it: never behind a routine cue
    try { navigator.vibrate?.([120, 80, 120]); } catch (_) {}
  }
  let rerouting = false;
  let rerouteFailed = false; // no new route the last time: "rerouting" and the turns already said aren't said again (N7)
  let ended = false; // answers still on their way after End change nothing (N8)
  const countOnce = oncePerJourney(track); // usage events sent at most once for this journey
  let routeProblem = ""; // "" | "offline" | "down": couldn't get a new walking route, kept the last good one
  // Checked walking routes per stage, kept with the saved trip so a refresh or a dropped
  // connection doesn't swap a real route for a straight-line guess.
  const goodRoutes = { ...(opts.routes || {}) };
  let gpsProblem = "";
  let manualStep = 0; // without GPS you can step through the turns
  let settings = navSettings();
  const fixFilter = {}; // GPS jump filter (walking only)
  let smoothed = null;
  let walkFix = null; // the last fix used while walking, before smoothing (matchRoute wants those)
  let shown = null; // where the dot is drawn (snapped to the route when you're on it)
  let nextMarker = null;
  let routeCum = null; // cumulative metres along the walking route
  let doneLine = null; // the part already walked, greyed out
  let restLines = []; // casing + blue for the part still to walk
  let arrowMarks = []; // [{d, marker}] direction arrows, hidden once passed
  let progressAt = -Infinity;
  let rideWatch = { index: -1 }; // past your stop or the wrong way, from the GPS (CL-58), per ride
  let lastRaw = null;
  const spoken = new Set();
  const offState = {};
  const timers = [];

  // ---------- screen ----------
  document.body.classList.add("navigating");
  const screen = el("div", "nav-screen");
  screen.setAttribute("role", "dialog");
  screen.setAttribute("aria-label", t("nav.title"));
  const banner = el("section", "nav-banner");
  banner.setAttribute("aria-live", "polite");
  const side = el("div", "nav-side");
  const sheet = el("section", "nav-sheet");
  screen.append(banner, side, sheet);
  document.body.append(screen);
  map.invalidateSize();
  map.getContainer().classList.add("map-style-street-nav");

  const control = (name, label, run) => {
    const b = el("button", "nav-ctl");
    b.type = "button";
    b.setAttribute("aria-label", label);
    b.title = label;
    b.append(icon(name));
    b.addEventListener("click", run);
    side.append(b);
    return b;
  };
  const recenterBtn = control("locate-fixed", t("nav.recenter"), () => { follow = true; recenterBtn.hidden = true; centre(true); });
  recenterBtn.hidden = true;
  const compassBtn = control("compass", t("nav.compass"), () => setHeadingUp(!headingUp));
  const overviewBtn = control("maximize", t("nav.overview"), () => { follow = false; recenterBtn.hidden = false; setHeadingUp(false); overview(); });
  const syncMuteButton = (isMuted) => {
    muteBtn.replaceChildren(icon(isMuted ? "volume-x" : "volume-2"));
    const label = t(isMuted ? "nav.unmute" : "nav.mute");
    muteBtn.setAttribute("aria-label", label);
    muteBtn.title = label;
    muteBtn.setAttribute("aria-pressed", String(isMuted));
  };
  const muteBtn = control(muted() ? "volume-x" : "volume-2", t(muted() ? "nav.unmute" : "nav.mute"), () => {
    const now = !muted();
    try { localStorage.setItem(MUTE_KEY, now ? "1" : "0"); } catch (_) {}
    if (now) voice.cancel();
    else voice.resume();
    syncMuteButton(now);
    render();
  });
  muteBtn.setAttribute("aria-pressed", String(muted()));
  control("settings", t("nav.settings"), () => openNavSettings({
    preview: (sample) => voice.say(sample, { priority: "info", repeat: true }),
  }));
  const onSettings = () => {
    settings = navSettings();
    syncMuteButton(muted());
    map.getContainer().classList.toggle("nav-dark", settings.look === "dark");
    if ((settings.orientation === "heading") !== headingUp) setHeadingUp(settings.orientation === "heading");
    render();
  };
  const onVoicesChanged = () => render();
  window.addEventListener("nyc:nav-settings", onSettings);
  window.speechSynthesis?.addEventListener?.("voiceschanged", onVoicesChanged);
  // Connection lost: keep guiding on the route we have. Back: replace a straight-line guide.
  const onOffline = () => { if (stage().kind === "walk" && route) { routeProblem = "offline"; render(); } };
  const onOnline = () => {
    if (stage().kind !== "walk") return;
    if (!route || route.estimated) retryWalk();
    else if (routeProblem) { routeProblem = ""; render(); }
  };
  window.addEventListener("offline", onOffline);
  window.addEventListener("online", onOnline);
  compassBtn.setAttribute("aria-pressed", "false");

  map.on("dragstart", onDrag);
  function onDrag() { if (follow) { follow = false; recenterBtn.hidden = false; } }

  // ---------- map layers ----------
  const layer = L.layerGroup().addTo(map);
  const accuracyCircle = L.circle([0, 0], { radius: 1, color: ROUTE_BLUE, weight: 1, opacity: 0.4, fillColor: ROUTE_BLUE, fillOpacity: 0.12, interactive: false });
  const dot = L.marker([0, 0], {
    icon: L.divIcon({ className: "", html: '<div class="nav-dot"><span class="nav-dot-cone"></span><span class="nav-dot-core"></span></div>', iconSize: [28, 28], iconAnchor: [14, 14] }),
    keyboard: false, interactive: false, zIndexOffset: 1000,
  });
  const markers = L.layerGroup().addTo(layer);

  function drawStageMarkers() {
    markers.clearLayers();
    const end = option.legs[option.legs.length - 1]?.to;
    if (Number.isFinite(end?.lat)) markers.addLayer(L.marker([end.lat, end.lon], { icon: L.divIcon({ className: "", html: '<div class="trip-end-pin"></div>', iconSize: [18, 18] }), keyboard: false, title: end.name || "" }));
    for (const leg of option.legs) {
      for (const [door, kind] of [[leg.entrance, "in"], [leg.exit, "out"]]) {
        if (door && Number.isFinite(door.lat)) {
          markers.addLayer(L.marker([door.lat, door.lon], { icon: L.divIcon({ className: "", html: `<div class="nav-door ${kind}">M</div>`, iconSize: [22, 22] }), keyboard: false, title: doorText(door, kind === "in") }));
        }
      }
      if (leg.kind === "ride" && leg.shape?.length) {
        L.polyline(leg.shape, { color: "#fff", weight: 10, opacity: 0.9, interactive: false }).addTo(markers);
        L.polyline(leg.shape, { color: leg.mode === "bus" ? BUS_COLOR : leg.mode === "ferry" ? (leg.color || "#0B4F8A") : LINE_COLORS[leg.route] || "#808183", weight: 6, opacity: 1, interactive: false }).addTo(markers);
      }
    }
  }

  function drawRoute() {
    routeLayer?.remove();
    progressAt = -Infinity;
    if (!route) { routeCum = null; nextMarker?.remove(); return; }
    routeCum = cumulative(route.geometry);
    doneLine = L.polyline([], { color: ROUTE_DONE, weight: 7, opacity: 0.75, interactive: false, lineCap: "round", lineJoin: "round" });
    restLines = [
      L.polyline(route.geometry, { color: ROUTE_CASING, weight: 11, opacity: 0.95, interactive: false, lineCap: "round", lineJoin: "round" }),
      L.polyline(route.geometry, { color: ROUTE_BLUE, weight: 7, opacity: 1, interactive: false, lineCap: "round", lineJoin: "round", ...(route.estimated ? { dashArray: "2 12" } : {}) }),
    ];
    routeLayer = L.layerGroup([doneLine, ...restLines]).addTo(layer);
    // Clear directional chevrons along the remaining blue walking route.
    arrowMarks = [];
    const totalM = routeCum[routeCum.length - 1];
    const stepStart = Math.min(ARROW_EVERY_M / 2, Math.max(12, totalM * 0.25));
    for (let d = stepStart; d < totalM - 8; d += ARROW_EVERY_M) {
      const at = pointAlong(route.geometry, d, routeCum);
      const deg = routeBearing(route.geometry, d, routeCum);
      const marker = L.marker(at, { icon: L.divIcon({ className: "", html: `<span class="nav-route-arrow" style="transform:rotate(${deg}deg)"></span>`, iconSize: [18, 18], iconAnchor: [9, 9] }),
        interactive: false, keyboard: false }).addTo(routeLayer);
      arrowMarks.push({ d, marker });
    }
  }

  /** Grey out the part of the walk already done; the blue line starts where you are. */
  function showProgress(along) {
    if (!route || !routeCum || Math.abs(along - progressAt) < PROGRESS_STEP_M) return;
    progressAt = along;
    const line = route.geometry;
    const split = pointAlong(line, along, routeCum);
    const done = [];
    const rest = [split];
    for (let i = 0; i < line.length; i += 1) (routeCum[i] <= along ? done : rest).push(line[i]);
    done.push(split);
    doneLine.setLatLngs(done.length > 1 ? done : []);
    restLines.forEach((l) => l.setLatLngs(rest.length > 1 ? rest : []));
    arrowMarks.forEach(({ d, marker }) => marker.setOpacity(d < along + 6 ? 0 : d <= along + 120 ? 1 : 0.72));
  }

  function overview() {
    const pts = [];
    if (route) pts.push(...route.geometry);
    option.legs.forEach((l) => { if (l.shape) pts.push(...l.shape); if (Number.isFinite(l.to?.lat)) pts.push([l.to.lat, l.to.lon]); });
    if (fix) pts.push([fix.lat, fix.lon]);
    if (pts.length > 1) map.fitBounds(pts, { paddingTopLeft: [24, banner.offsetHeight + 24], paddingBottomRight: [70, sheet.offsetHeight + 24], maxZoom: 17 });
  }

  function centre(animate) {
    if (!fix || !follow) return;
    const here = shown || fix;
    let target = [here.lat, here.lon];
    let zoom = Math.max(map.getZoom(), FOLLOW_ZOOM - 1);
    if (stage().kind === "walk" && route && routeFor === index && shown?.snapped) {
      const g = guidance(route, shown.along);
      zoom = cameraZoom(g.toNext); // closer in as a turn comes up
      target = pointAlong(route.geometry, Math.min(g.total, shown.along + LOOK_AHEAD_M));
    }
    map.setView(target, zoom, { animate: !!animate, duration: 0.6 });
  }

  // Heading-up: rotate an oversized map so it can turn without showing empty corners.
  function setHeadingUp(on) {
    headingUp = on;
    compassBtn.setAttribute("aria-pressed", String(on));
    const box = map.getContainer();
    box.classList.toggle("nav-rotated", on);
    if (on) {
      const d = Math.ceil(Math.hypot(window.innerWidth, window.innerHeight));
      Object.assign(box.style, { width: `${d}px`, height: `${d}px`, left: `${(window.innerWidth - d) / 2}px`, top: `${(window.innerHeight - d) / 2}px` });
      map.dragging.disable();
      follow = true;
      recenterBtn.hidden = true;
    } else {
      Object.assign(box.style, { width: "", height: "", left: "", top: "", transform: "" });
      box.style.removeProperty("--nav-map-rot");
      map.dragging.enable();
    }
    map.invalidateSize({ pan: false });
    rotate();
    centre(false);
  }
  function rotate() {
    const deg = headingUp && Number.isFinite(heading) ? heading : 0;
    const box = map.getContainer();
    if (headingUp) {
      box.style.transform = `rotate(${-deg}deg)`;
      box.style.setProperty("--nav-map-rot", `${deg}deg`);
    } else {
      box.style.removeProperty("--nav-map-rot");
    }
    compassBtn.querySelector(".icon").style.transform = `rotate(${-deg - 45}deg)`; // the needle in this icon points NE; turn it to north
    const cone = dot.getElement()?.querySelector(".nav-dot-cone");
    if (cone) { cone.hidden = !Number.isFinite(heading); cone.style.transform = `rotate(${(heading || 0) - deg}deg)`; }
  }

  // ---------- voice ----------
  // Cues wait their turn instead of cancelling each other (voice.js, CL-23).
  function say(text, priority = "normal") {
    voice.say(text, { priority });
  }

  // ---------- screen wake lock ----------
  async function keepAwake() {
    try { if ("wakeLock" in navigator && document.visibilityState === "visible") wakeLock = await navigator.wakeLock.request("screen"); } catch (_) {}
  }
  const onVisible = () => { if (document.visibilityState === "visible") { keepAwake(); voice.resume(); } };
  document.addEventListener("visibilitychange", onVisible);

  // ---------- stages ----------
  const stage = () => stages[index];
  const stageEnd = (s) => {
    if (s.kind !== "walk") return null;
    const ends = walkEnds(s.leg);
    return ends?.to || s.leg.to;
  };

  function persist() {
    if (ended) return;
    save({ option, from: opts.from, to: opts.to, stage: index, shift, routes: goodRoutes });
  }

  /** Keep a checked route for this stage (only street routes, never a straight-line guess). */
  function remember(walk, at = index) {
    if (walk?.estimated || !(walk?.geometry?.length > 1)) return;
    const { geometry, steps, distance_m: distance, duration_s: duration } = walk;
    goodRoutes[at] = { geometry, steps, distance_m: distance, duration_s: duration };
    persist();
  }

  /** Save the streets for the walks still ahead too, one at a time, so the walk from the station exit has them even if
   * the page is reloaded underground (N6). A walk that can't be fetched now is asked for again when you get to it. */
  async function saveWalksAhead() {
    for (let i = index + 1; i < stages.length && !ended; i += 1) {
      const { kind, leg } = stages[i];
      const ends = kind === "walk" && !goodRoutes[i] && !leg.route?.geometry ? walkEnds(leg) : null;
      if (!ends) continue;
      try { remember(await fetchWalk(ends.from, ends.to), i); } catch (_) { /* later, then */ }
    }
  }

  /** Drop this stage's saved route: the server says there's no walking path there at all. */
  function forget(stage) {
    delete goodRoutes[stage];
    persist();
  }

  /** A routing answer we can't use: say why, from the device's point of view. */
  const problemOf = () => (typeof navigator !== "undefined" && navigator.onLine === false ? "offline" : "down");

  /** Ask again for this walk's route, from where you are if the GPS knows. */
  const retryWalk = () => loadRoute(fix && Date.now() - fix.at < FRESH_FIX_MS ? { lat: fix.lat, lon: fix.lon } : null);

  async function loadRoute(fromPoint) {
    const s = stage();
    if (s.kind !== "walk") return;
    const ends = walkEnds(s.leg);
    if (!ends) return;
    const start = fromPoint || ends.from;
    const forIndex = index;
    let landChecked = false; // the server's own estimate: it gives one only where the straight line stays on land (A2-19)
    try {
      // The way you picked (an "other way"), unless you've since left it.
      const walk = !fromPoint && s.leg.route?.geometry ? s.leg.route : await fetchWalk(start, ends.to);
      if (ended || forIndex !== index) return;
      landChecked = walk.estimated === true;
      if (walk.estimated || !(walk.geometry?.length > 1)) throw new Error("no street route");
      route = { ...walk, _cum: null, _at: null, _match: null, _near: 0, _wasAway: false };
      routeProblem = "";
      remember(walk);
    } catch (err) {
      if (ended || forIndex !== index) return;
      if (err?.status === NO_WALK_STATUS) forget(forIndex);
      // The last checked route for this walk if we have one (saved before a refresh or a lost connection). Otherwise
      // a straight-line guide, always labelled as such, but only on the server's word that it stays on land. With no
      // answer, or a refusal, there's no line at all: it could cross the river beside the bridge (N9).
      const kept = goodRoutes[forIndex];
      route = kept ? { ...kept, _cum: null, _at: null, _match: null, _near: 0, _wasAway: false } : landChecked ? straightRoute(start, ends.to) : null;
      routeProblem = problemOf();
    }
    routeFor = forIndex;
    spoken.clear();
    manualStep = 0;
    drawRoute();
    render();
    if (!fix) overview();
  }

  function go(i, { speak = true } = {}) {
    index = Math.max(0, Math.min(stages.length - 1, i));
    // A new stage (out of the subway, off a bus): don't let old fixes drag the dot back.
    if (stage().kind === "walk" && stages[index - 1]?.kind === "ride") {
      // The last position is from before the ride: with it, the walk from the exit opened on "Arrive" (N3).
      fix = null;
      lastFix = null;
      shown = null;
    }
    rerouteFailed = false;
    smoothed = null;
    walkFix = null;
    fixFilter.last = null;
    fixFilter.held = null;
    route = null;
    routeCum = null;
    progressAt = -Infinity;
    routeProblem = "";
    routeLayer?.remove();
    departures = null;
    persist();
    if (stage().kind === "walk") {
      // Start from where you are if we know it freshly and you're not at the walk's start already;
      // a fix from before a ride is stale (no GPS underground), so then start at the station exit.
      const start = walkEnds(stage().leg).from;
      const fresh = fix && Date.now() - fix.at < FRESH_FIX_MS && stages[index - 1]?.kind !== "ride";
      loadRoute(fresh && distanceM(fix, start) > 40 && distanceM(fix, start) < 1500 ? fix : null);
    }
    if (stage().kind === "board") loadDepartures();
    render();
    if (speak) say(stageSpeech());
    if (stage().kind === "arrived") {
      stopWatching();
      say(t("nav.arrivedAt", { place: placeName(lastTo()) }));
      countOnce("nav_arrived"); // once per journey (/ops/metrics/)
    }
  }

  const lastTo = () => option.legs[option.legs.length - 1]?.to;
  const placeName = (p) => p?.name || "";

  async function loadDepartures() {
    const s = stage();
    if (s.kind === "board" && s.leg.mode === "bus" && s.leg.from?.bus_stop) {
      try {
        const live = await getJSON(`/api/bus-arrivals/?stop=${encodeURIComponent(s.leg.from.bus_stop)}&route=${encodeURIComponent(s.leg.route)}`, { timeout: 8000, retries: 0 });
        if (live.live) { departures = live.minutes; departuresAt = Date.now() / 1000; render(); }
      } catch (_) { /* scheduled times only */ }
      return;
    }
    if (s.kind !== "board" || !s.leg.from?.id) return;
    if (isShuttle(s.leg)) return; // shuttle buses have no live times, and the station's trains aren't running
    try {
      departures = departuresFor(s.leg, await rideArrivals(s.leg));
      departuresAt = Date.now() / 1000;
      render();
    } catch (_) { /* no live times */ }
  }

  function stageSpeech() {
    const s = stage();
    switch (s.kind) {
      case "board":
        if (isShuttle(s.leg)) return t("shuttle.sayBoard", { line: s.leg.route, toward: s.leg.toward?.[0] || "" });
        if (s.leg.mode === "bus") {
          return t("bus.sayBoard", { line: s.leg.route, toward: s.leg.toward?.[0] || "" })
            + (s.leg.heading ? ` ${t("bus.stopSide", { place: s.leg.from?.name || "", side: t(`bus.side.${s.leg.heading}`) })}` : "");
        }
        return trainBoardSpeech(s.leg);
      case "ride": return t("nav.sayRide", { place: s.leg.to?.name || "" });
      case "change": return stageSpeechFor(s);
      default: return "";
    }
  }

  // ---------- GPS ----------
  function startWatching() {
    if (!("geolocation" in navigator)) { gpsProblem = t("nav.noGps"); render(); return; }
    watchId = navigator.geolocation.watchPosition(onFix, (err) => {
      gpsProblem = err.code === 1 ? t("nav.gpsDenied") : t("nav.gpsLost");
      render();
    }, { enableHighAccuracy: true, maximumAge: 2000, timeout: 20000 });
  }
  function stopWatching() { if (watchId !== null) navigator.geolocation.clearWatch(watchId); watchId = null; }

  function onFix(position) {
    const c = position.coords;
    gpsProblem = "";
    const delivered = Date.now();
    // at = when this callback ran; taken = when the phone took the fix (null if it gives no time we can trust).
    const raw = { lat: c.latitude, lon: c.longitude, accuracy: c.accuracy, at: delivered, taken: captureTime(position.timestamp, delivered) };
    lastRaw = raw; // what the phone said last, even if the jump filter holds it back
    const walking = stage().kind === "walk";
    // Walking between tall buildings, fixes jump: hold a jump until a second fix agrees, and blend
    // fixes by how accurate each one is. On a bus or train, take fixes as they come.
    const now = walking ? filterFix(fixFilter, raw) : raw;
    if (!now) return;
    smoothed = walking ? smooth(smoothed, now) : { ...now };
    const moving = Number.isFinite(c.speed) ? c.speed > STILL_MS : lastFix && distanceM(lastFix, smoothed) >= HEADING_MIN_MOVE_M;
    let gpsHeading = null;
    if (Number.isFinite(c.heading) && moving) gpsHeading = c.heading;
    else if (lastFix && distanceM(lastFix, smoothed) >= HEADING_MIN_MOVE_M) gpsHeading = bearing(lastFix, smoothed);
    if (!lastFix || distanceM(lastFix, smoothed) >= HEADING_MIN_MOVE_M) lastFix = smoothed;
    fix = smoothed;
    walkFix = walking ? now : null;
    shown = { lat: fix.lat, lon: fix.lon };
    if (walking && route && routeFor === index) {
      // On the route: draw the dot on it and point it along the street (steadier than GPS heading).
      const snap = snapToRoute(route.geometry, fix, fix.accuracy, routeCum || undefined, matchRoute(route, now, fix));
      if (snap.snapped) {
        shown = snap;
        if (moving) heading = blendHeading(heading, routeBearing(route.geometry, snap.along));
      } else if (gpsHeading !== null) heading = blendHeading(heading, gpsHeading);
    } else if (gpsHeading !== null) heading = blendHeading(heading, gpsHeading);
    dot.setLatLng([shown.lat, shown.lon]);
    accuracyCircle.setLatLng([fix.lat, fix.lon]).setRadius(Math.max(3, fix.accuracy || 0));
    markDot();
    if (!layer.hasLayer(dot)) { accuracyCircle.addTo(layer); dot.addTo(layer); }
    rotate();
    centre(true);
    const s = stage();
    if (s.kind === "walk" && route && routeFor === index) walkUpdate();
    else render();
  }

  /** The dot says how much to trust it: weak (wide circle) or stale (grey, "last known position"). */
  function gpsState() {
    const latest = lastRaw || fix;
    if (!latest) return "";
    if (Date.now() - latest.at > STALE_FIX_MS) return "stale";
    if (Number.isFinite(latest.accuracy) && latest.accuracy > WEAK_ACCURACY_M) return "weak";
    return "";
  }
  function markDot() {
    const state = gpsState();
    const box = dot.getElement()?.querySelector(".nav-dot");
    if (box) { box.classList.toggle("stale", state === "stale"); box.classList.toggle("weak", state === "weak"); }
    accuracyCircle.setStyle({ opacity: state === "stale" ? 0.15 : 0.4, fillOpacity: state === "stale" ? 0.05 : 0.12 });
  }

  function walkUpdate() {
    const p = matchRoute(route, walkFix || fix, fix);
    const g = guidance(route, p.along);
    showProgress(shown?.snapped ? shown.along : p.along);
    const end = route.geometry[route.geometry.length - 1];
    if (reachedEnd(route, fix, p)) {
      const s = stage();
      const next = stages[index + 1];
      if (next?.kind === "board" && s.leg.entrance) {
        const side = sideOf(heading ?? bearing(fix, end), fix, end); // "ahead" gets its own sentence ("on your ahead")
        say(side === "ahead" ? t("nav.entranceAhead") : t("nav.entranceSide", { side: t(`nav.side.${side}`) }));
      }
      go(index + 1, { speak: next?.kind !== "arrived" });
      return;
    }
    const off = offRouteCheck(offState, p.offset, fix.accuracy, Date.now());
    if (!off.off) rerouteFailed = false; // back on the route
    if (off.reroute && !rerouting && settings.reroute) {
      rerouting = true;
      track("nav_reroute"); // an attempt: sent when you leave the route, before the new walk is fetched (may fail or be offline)
      if (!rerouteFailed) say(t("nav.rerouting"), "info"); // never cuts off a turn
      render(g, true);
      const ends = walkEnds(stage().leg);
      const from = { lat: fix.lat, lon: fix.lon };
      const forIndex = index;
      let landChecked = false;
      (navigator.onLine === false ? Promise.reject(new Error("offline")) : fetchWalk(from, ends.to)).then((walk) => {
        if (ended || forIndex !== index) return;
        landChecked = walk.estimated === true;
        if (walk.estimated || !(walk.geometry?.length > 1)) throw new Error("no street route");
        route = { ...walk, _cum: null, _at: null, _match: null, _near: 0, _wasAway: false };
        routeProblem = "";
        remember(walk);
        rerouteFailed = false;
        spoken.clear(); // a new route: its cues are all new
      }).catch(() => {
        if (ended || forIndex !== index) return;
        // Never trade a checked street route for a straight line: keep it and say so. A straight-line guide is
        // refreshed from where you are now only if the server says that line stays on land too (N9).
        if (route?.estimated) route = landChecked ? straightRoute(from, ends.to) : null;
        routeProblem = problemOf();
        rerouteFailed = true;
      }).finally(() => {
        rerouting = false;
        if (ended) return;
        drawRoute();
        if (route && routeFor === index) walkUpdate();
        else render();
      });
      return;
    }
    // Judged by what the phone reported (the blended estimate claims more than it knows between buildings).
    const cue = g.step ? turnCue(spoken, g.next, g.toNext, (walkFix || fix).accuracy) : null;
    const what = cue ? stepText(g.step, placeName(stage().leg.to)) : "";
    if (cue === "soon") say(t("nav.inDistance", { dist: distanceText(g.toNext), what }));
    if (cue === "now") {
      say(what, "urgent"); // the turn is here: interrupts anything less urgent
      try { navigator.vibrate?.(180); } catch (_) {} // a tap on the wrist/pocket at the turn (Android; iPhone browsers ignore it)
    }
    // Weak GPS (CL-41): we can't tell which corner this is, so name the street, give no distance, and no tap.
    // At the end of the walk there's no street sign to check: look for the entrance or address (CL-42).
    const unsure = unsureCueKey(cue, g.step);
    if (unsure) say(t(unsure, { what }), cue === "nowUnsure" ? "urgent" : undefined);
    render(g, off.off);
  }

  // ---------- drawing the banner and sheet ----------
  function arrowFor(step) {
    if (!step) return "navigation";
    if (step.type === "arrive") return "map-pin";
    if (step.type === "depart" || step.type === "head") return "arrow-up";
    return ARROWS[step.modifier] || "arrow-up";
  }

  /**
   * The rest of the trip from now: {arrive, missed, wait}. missed = the next ride you'd get to too late;
   * wait = the train you're waiting for (see boarding()), only while you wait for one.
   */
  function forecast(g) {
    const s = stage();
    const now = Date.now() / 1000;
    if (s.kind === "arrived") return { arrive: now, missed: null, wait: null };
    const after = option.legs.slice(s.index + 1);
    const wait = s.kind === "board" ? boarding(s.leg, departures, departuresAt, now) : null;
    const options = { late: wait ? wait.late : shift, pace: paced };
    if (s.kind === "change") return { ...tripAhead([s.leg, ...after], now, options), wait };
    let at; // when this stage ends
    if (s.kind === "walk") at = now + paced(g ? g.remainingS : (route ? route.duration_s : s.leg.minutes * 60));
    else if (s.kind === "ride") {
      const arrive = Number.isFinite(s.leg.arrive) ? s.leg.arrive + shift : null;
      at = arrive && arrive > now ? arrive : now + 60;
    } else at = (wait.at ?? now) + rideSeconds(s.leg);
    return { ...tripAhead(after, at, options), wait };
  }

  function remainingWalkM(g) {
    let m = g ? g.remaining : 0;
    stages.slice(index + 1).forEach((x) => { if (x.kind === "walk") m += (x.leg.minutes || 0) * 80; });
    return m;
  }

  function render(g = null, off = false) {
    const s = stage();
    const head = el("div", "nav-instruction");
    const sub = el("div", "nav-then");
    const actions = el("div", "nav-actions");
    if (s.kind === "walk" && route && !g) {
      g = guidance(route, fix && routeFor === index ? matchRoute(route, walkFix || fix, fix).along : manualAlong());
    }
    const ahead = forecast(g);
    if (s.kind === "walk") {
      if (!route && !routeProblem) {
        head.append(el("p", "nav-dist", ""), el("p", "nav-text", t("walk.loading")));
      } else if (!route) {
        // No route we can stand behind (N9): say so, and keep where the walk goes and which entrance to use.
        const pin = el("span", "nav-arrow");
        pin.append(icon("map-pin"));
        const words = el("div");
        words.append(el("p", "nav-dist", ""), el("p", "nav-text", t("trip.walkTo", { place: placeName(s.leg.to) })));
        head.append(pin, words);
        sub.append(el("span", "nav-warn nav-no-route", t("walk.failed")));
        if (s.leg.entrance) sub.append(el("span", null, doorText(s.leg.entrance, true)));
        actions.append(button(t("home.retry"), () => { routeProblem = ""; render(); retryWalk(); }, "primary"),
          button(t("journey.next"), () => go(index + 1)));
      } else {
        const step = g.step;
        if (step?.at && step.type !== "arrive") {
          nextMarker = nextMarker || L.circleMarker(step.at, { radius: 9, color: "#fff", weight: 3, fillColor: ROUTE_CASING, fillOpacity: 1, interactive: false });
          nextMarker.setLatLng(step.at);
          if (!layer.hasLayer(nextMarker)) nextMarker.addTo(layer);
        } else nextMarker?.remove();
        const arrow = el("span", "nav-arrow");
        arrow.append(icon(arrowFor(step)));
        const words = el("div");
        words.append(el("p", "nav-dist", distanceText(g.toNext)), el("p", "nav-text", step ? stepText(step, placeName(s.leg.to)) : ""));
        head.append(arrow, words);
        const after = route.steps?.[g.next + 1];
        if (after && after.type !== "arrive") sub.append(el("span", null, t("nav.then", { what: stepText(after, placeName(s.leg.to)) })));
        if (route.estimated) sub.append(el("span", "nav-warn nav-estimated", t("nav.estimated")));
        else if (routeProblem) sub.append(el("span", "nav-warn nav-kept", t(`nav.kept.${routeProblem}`)));
        if (off) sub.append(el("span", "nav-warn", t(rerouting ? "nav.rerouting" : "nav.offRoute")));
        if (s.leg.entrance && stages[index + 1]?.kind === "board") sub.append(el("span", null, doorText(s.leg.entrance, true)));
        if (!fix) {
          // No GPS: step through the turns by hand.
          const prev = button(t("journey.prev"), () => { manualStep = Math.max(0, manualStep - 1); render(); });
          const next = button(t("journey.next"), () => {
            if (manualStep >= (route.steps?.length || 1) - 2) go(index + 1); else { manualStep += 1; render(); }
          }, "primary");
          actions.append(prev, next);
        }
      }
    } else if (s.kind === "board") {
      const line = el("p", "nav-text");
      line.append(document.createTextNode(`${t("nav.board")} `), bullet(s.leg.route), document.createTextNode(` ${t("trip.toward", { place: s.leg.toward?.join(" / ") || "" })}`));
      // Long past the planned time with nothing live: don't claim it's "arriving now".
      const { at, overdue: late } = ahead.wait;
      const isBus = busLike(s.leg);
      // Past the end of the bus schedule its times are borrowed from an earlier week: too rough to count down to, or to
      // say that the bus is near or has left.
      const borrowed = isBus && !!s.leg.schedule_outdated && nextLive(departures, departuresAt, Date.now() / 1000) === null && Number.isFinite(s.leg.depart);
      const overdue = late && !borrowed;
      const mins = at === null || borrowed ? null : Math.max(0, Math.round((at - Date.now() / 1000) / 60));
      const due = borrowed ? t("bus.atEstimated", { time: clockText(new Date(s.leg.depart * 1000)) })
        : mins === null ? "" : mins === 0 ? t(`nav.${vehicle(s.leg)}Now`) : t(`nav.${vehicle(s.leg)}In`, { min: mins });
      head.append(el("p", "nav-dist", due), line);
      if (mins !== null && mins <= 2) alertOnce(`near:${index}`, t(isBus ? "alert.busNear" : "alert.trainNear", { line: s.leg.route, min: mins }));
      // The planned departure went by a while ago and nothing live says it's still coming: offer a new plan.
      if (overdue) {
        sub.append(el("span", "nav-warn", t("alert.maybeMissed", { line: s.leg.route })));
        alertOnce(`missed:${index}`, t("alert.maybeMissed", { line: s.leg.route }));
      }
      sub.append(el("span", null, `${s.leg.from?.name || ""} · ${tn("trip.stops", Math.max(1, (s.leg.stops?.length || 2) - 1))}`));
      if (isShuttle(s.leg)) sub.append(el("span", "meta", t("shuttle.navNote", { min: s.leg.every_min || "" })));
      else if (s.leg.mode === "bus") {
        if (s.leg.heading) sub.append(el("span", null, t("bus.stopSide", { place: s.leg.from?.name || "", side: t(`bus.side.${s.leg.heading}`) })));
        sub.append(el("span", s.leg.schedule_outdated ? "nav-warn" : "meta", t(s.leg.schedule_outdated ? "bus.outdatedNote" : "bus.scheduleNote")));
      } else {
        const service = serviceText(s.leg); // express or local (CL-40)
        if (service) sub.append(el("span", `trip-service ${s.leg.service.type}`, service));
        sub.append(el("span", "meta", t("nav.undergroundNote")));
      }
      actions.append(button(t(busLike(s.leg) ? "bus.onBus" : s.leg.mode === "ferry" ? "ferry.onBoat" : "journey.onTrain"), () => {
        shift = boardedShift(s.leg, Date.now() / 1000);
        go(index + 1);
      }, "primary"), button(t("journey.missed"), replanHere));
    } else if (s.kind === "ride") {
      const { next, left } = rideProgress(s.leg, Date.now() / 1000 - shift);
      head.append(el("p", "nav-dist", tn("journey.stopsLeft", Math.max(1, left))), el("p", "nav-text", t("journey.getOff", { place: s.leg.to?.name || "" })));
      if (next) sub.append(el("span", null, t("nav.nextStopEstimated", { place: next.name })));
      // Collapse upcoming stops to next + exit so the map stays visible, with an optional expand.
      const coming = upcomingStops(s.leg, Date.now() / 1000 - shift);
      if (coming.length > 1) {
        const stopCount = coming.filter((r) => !r.gap).length;
        const more = el("details", "nav-coming-more");
        more.open = stopsOpen;
        more.addEventListener("toggle", () => { stopsOpen = more.open; });
        const yours = coming.find((r) => r.yours) || coming[coming.length - 1];
        const etaExit = Number.isFinite(yours?.time) ? ` · ~${clockText(new Date((yours.time + shift) * 1000))}` : "";
        const sum = el("summary", null, `${t("nav.showStops", { count: stopCount })} · ${t("nav.exitStop", { place: yours?.name || s.leg.to?.name || "" })}${etaExit}`);
        const list = el("ol", "nav-coming");
        list.setAttribute("aria-label", t("nav.comingStops"));
        coming.forEach((r) => {
          if (r.gap) list.append(el("li", "gap", "⋮"));
          const li = el("li", r.yours ? "yours" : "");
          li.append(el("span", null, r.name), el("span", "meta", Number.isFinite(r.time) ? `~${clockText(new Date((r.time + shift) * 1000))}` : ""));
          list.append(li);
        });
        more.append(sum, list);
        sub.append(more);
      }
      // Above ground the GPS can tell you've stayed on past your stop or are going the other way (CL-58).
      // Judged by when the phone took the fix: a late callback mustn't pass an old fix off as fresh.
      if (rideWatch.index !== index) rideWatch = { index };
      const rideFix = lastRaw && lastRaw.taken !== null ? { ...lastRaw, at: lastRaw.taken } : null;
      const offCourse = rideCheck(rideWatch, s.leg.shape, rideFix, Date.now());
      if (offCourse) {
        const key = offCourse.kind === "past" ? "alert.ridePast" : "alert.rideAway";
        const text = t(key, { place: (offCourse.kind === "past" ? s.leg.to : s.leg.from)?.name || "", dest: s.leg.to?.name || "" });
        sub.append(el("span", "nav-warn", text));
        alertOnce(`${offCourse.kind}:${index}`, text);
        actions.append(button(t("journey.reroute"), () => replanHere(offCourse.at)));
      } else if (left <= 1) {
        sub.append(el("span", "nav-warn", t("alert.yourStopNext", { place: s.leg.to?.name || "" })));
        alertOnce(`off:${index}`, t("alert.yourStopNext", { place: s.leg.to?.name || "" }));
      } else if (left === 2) alertOnce(`two:${index}`, t("alert.twoStops", { place: s.leg.to?.name || "" }));
      // Subway stops carry no coordinates in the leg: the ride's line ends at the platform.
      const exitPoint = Number.isFinite(s.leg.to?.lat) ? s.leg.to : s.leg.shape?.length ? s.leg.shape[s.leg.shape.length - 1] : null;
      const freshFix = rideFix && Date.now() - rideFix.at < FRESH_FIX_MS;
      if (!offCourse && freshFix && exitPoint && rideFix.accuracy < 60 && distanceM(rideFix, exitPoint) < NEAR_STATION_M) sub.append(el("span", "nav-warn", t("nav.atStation", { place: s.leg.to?.name || "" })));
      const exit = option.legs.slice(s.index + 1).find((l) => l.exit)?.exit;
      if (exit) sub.append(el("span", null, doorText(exit, false)));
      actions.append(button(t("nav.gotOff"), () => go(index + 1), "primary"));
    } else if (s.kind === "change") {
      head.append(el("p", "nav-dist", ""), el("p", "nav-text", stageSpeech()));
      const airtrain = airtrainStep(s.leg);
      if (airtrain) sub.append(el("span", null, t(...airtrain.how)));
      else if (s.leg.how) sub.append(el("span", null, t(...changeHow(s.leg))));
      actions.append(button(t("journey.next"), () => go(index + 1), "primary"));
    } else {
      const pin = el("span", "nav-arrow");
      pin.append(icon("map-pin"));
      const words = el("div");
      words.append(el("p", "nav-dist", t("nav.arrived")), el("p", "nav-text", placeName(lastTo())));
      head.append(pin, words);
    }
    // Running late: say so while there's still time to choose another way (not on the first walk).
    if (ahead.missed && (s.kind === "board" || stages.slice(0, index + 1).some((x) => x.kind === "ride"))) {
      const { route: line, from, depart } = ahead.missed;
      const warning = t("alert.connectionRisk", { line, place: from?.name || "", time: clockText(new Date(depart * 1000)) });
      sub.append(el("span", "nav-warn nav-connection", warning));
      alertOnce(`connection:${line}:${depart}`, warning);
      if (s.kind === "change") actions.append(button(t("journey.reroute"), replanHere));
    }
    if (gpsProblem) sub.append(el("span", "nav-warn", gpsProblem));
    else if (s.kind === "walk" || s.kind === "arrived") {
      const state = gpsState();
      if (state === "stale") sub.append(el("span", "nav-warn", t("nav.gpsStale")));
      else if (state === "weak") sub.append(el("span", "nav-warn", t("nav.gpsWeak", { m: Math.round((lastRaw || fix).accuracy) })));
    }
    if (!muted() && voice.availability() === "unavailable") {
      sub.append(el("span", "nav-warn nav-voice-warn", t("set.voiceNoLang")));
    }
    const stageKey = s.kind === "board"
      ? (busLike(s.leg) ? "bus" : s.leg?.mode === "ferry" ? "ferry" : "board")
      : s.kind;
    const pillText = off ? t(rerouting ? "nav.stage.rerouting" : "nav.stage.offRoute") : t(`nav.stage.${stageKey || "navigate"}`);
    const stageEyebrow = el("div", "nav-stage-row");
    stageEyebrow.append(
      el("span", "nav-stage-pill", pillText),
      el("span", "nav-stage-count", t("nav.stepCount", { n: index + 1, total: stages.length })),
    );
    banner.dataset.stage = s.kind;
    banner.classList.toggle("off-route", !!off);
    banner.replaceChildren(stageEyebrow, head, sub);

    // bottom sheet: progress bar (measured stages only; no fake % while waiting or without route geometry), time left, distance, arrival
    const progressLabel = t("nav.progressLabel", { n: index + 1, total: stages.length });
    let measuredPct = null;
    if (s.kind === "arrived") {
      measuredPct = 100;
    } else if (s.kind === "walk") {
      if (route?.geometry?.length > 1) {
        const totalWalk = routeCum?.[routeCum.length - 1] || route.distance_m || 0;
        if (totalWalk > 0) {
          const walkedM = Number.isFinite(progressAt) && progressAt > 0 ? progressAt : (!fix ? manualAlong() : 0);
          measuredPct = Math.min(100, Math.max(0, Math.round((walkedM / totalWalk) * 100)));
        }
      }
    } else if (s.kind === "ride") {
      measuredPct = rideProgressPercent(s.leg, Date.now() / 1000 - shift);
    }
    const progress = el("div", "nav-progress");
    progress.setAttribute("role", "progressbar");
    progress.setAttribute("aria-label", progressLabel);
    progress.setAttribute("aria-valuemin", "1");
    progress.setAttribute("aria-valuemax", String(stages.length));
    progress.setAttribute("aria-valuenow", String(index + 1));
    progress.setAttribute("aria-valuetext", measuredPct === null ? progressLabel : `${progressLabel} (${measuredPct}%)`);
    stages.forEach((_, i) => {
      if (i < index) progress.append(el("span", "nav-progress-seg done"));
      else if (i === index) {
        if (measuredPct !== null) {
          const seg = el("span", "nav-progress-seg current has-pct");
          const fill = el("span", "nav-progress-fill");
          fill.style.width = `${Math.max(8, measuredPct)}%`;
          seg.append(fill);
          progress.append(seg);
        } else {
          progress.append(el("span", "nav-progress-seg current"));
        }
      } else {
        progress.append(el("span", "nav-progress-seg"));
      }
    });

    const eta = ahead.arrive;
    const unknown = !!ahead.wait?.overdue; // no idea when the next one comes, so no arrival time either
    const minsLeft = Math.max(0, Math.round((eta - Date.now() / 1000) / 60));
    const summary = el("div", "nav-summary");
    const summaryTop = el("div", "nav-summary-top");
    if (s.kind === "arrived") summaryTop.append(el("strong", "nav-left", t("nav.arrived")));
    else {
      if (!unknown) summaryTop.append(el("strong", "nav-left", t("nav.minLeft", { min: minsLeft })));
      const facts = [];
      const walkLeft = remainingWalkM(g);
      if (walkLeft > 0) facts.push(t("nav.walkLeft", { dist: distanceText(walkLeft) }));
      if (!unknown) facts.push(t("trip.eta", { time: clockText(new Date(eta * 1000)) }));
      summaryTop.append(el("span", "meta", facts.join(" · ")));
    }
    summary.append(summaryTop);
    if (s.kind !== "arrived") {
      // The next ride, so you know what you're walking to.
      const nextBoard = stages.slice(index).find((x) => x.kind === "board");
      if (nextBoard && s.kind !== "ride") {
        const line = el("p", "nav-next-ride");
        const leaves = nextBoard === s ? ahead.wait.at : nextBoard.leg === ahead.missed ? null : nextBoard.leg.depart;
        const when = Number.isFinite(leaves) ? ` · ${clockText(new Date(leaves * 1000))}` : "";
        line.append(document.createTextNode(`${t("nav.nextRide")} `), bullet(nextBoard.leg.route),
          document.createTextNode(` ${t("trip.toward", { place: nextBoard.leg.toward?.[0] || "" })} · ${nextBoard.leg.from?.name || ""}${when}`));
        summary.append(line);
      }
    }
    const end = button(t("nav.end"), () => { stop(); opts.onEnd?.(); }, "danger");
    const steps = el("details", "nav-steps");
    steps.open = stepsOpen; // the sheet is redrawn every few seconds: keep the list open if it was
    steps.addEventListener("toggle", () => { stepsOpen = steps.open; });
    const summaryLine = el("summary", null, t("nav.allSteps"));
    steps.append(summaryLine, stepsList(g));
    sheet.dataset.stage = s.kind;
    sheet.replaceChildren(progress, summary, actions, steps, end);
    if (option.walk_only || stages.some((x) => x.kind === "walk")) {
      const credit = el("p", "meta nav-credit");
      credit.textContent = route?.attribution || "© OpenStreetMap contributors";
      sheet.append(credit);
    }
    requestAnimationFrame(() => {
      document.body.style.setProperty("--nav-sheet-h", `${Math.ceil(sheet.offsetHeight || 0)}px`);
      document.body.style.setProperty("--nav-banner-h", `${Math.ceil(banner.offsetHeight || 0)}px`);
    });
  }

  function manualAlong() {
    if (!route?.steps?.length) return 0;
    const g0 = guidance(route, 0);
    const at = route._at || [];
    return Math.min(g0.total, at[Math.min(manualStep, at.length - 1)] || 0);
  }

  /** Every turn of the walk you're on: passed ones struck through, the next one in bold. */
  function turnsList(g) {
    const rows = turnList(route, g ? g.total - g.remaining : manualAlong());
    const list = el("ol", "nav-turn-list");
    list.setAttribute("aria-label", t("nav.turns"));
    rows.filter((r) => r.index > 0).forEach((r) => {
      const li = el("li", r.state);
      if (r.state === "next") li.setAttribute("aria-current", "step");
      const arrow = el("span", "nav-turn-arrow");
      arrow.append(icon(arrowFor(r.step)));
      li.append(arrow, el("span", "nav-turn-text", stepText(r.step, placeName(stage().leg.to))),
        el("span", "nav-turn-dist", r.state === "done" ? "" : distanceText(r.state === "next" ? r.aheadM : r.walkM)));
      list.append(li);
    });
    return list;
  }

  function stepsList(g = null) {
    const list = el("ol", "nav-step-list");
    stages.forEach((x, i) => {
      const li = el("li", i === index ? "current" : i < index ? "done" : "");
      if (x.kind === "walk") {
        li.textContent = t("trip.walkTo", { place: x.leg.to?.name || "" });
        if (i === index && route?.steps?.length > 1 && routeFor === index) li.append(turnsList(g));
      }
      else if (x.kind === "board") { li.append(document.createTextNode(`${t("nav.board")} `), bullet(x.leg.route), document.createTextNode(` ${x.leg.from?.name || ""}`)); }
      else if (x.kind === "ride") li.textContent = t("journey.getOff", { place: x.leg.to?.name || "" });
      else if (x.kind === "change") li.textContent = stageSpeechFor(x);
      else li.textContent = t("nav.arrivedAt", { place: placeName(lastTo()) });
      list.append(li);
    });
    return list;
  }
  function stageSpeechFor(x) {
    const airtrain = airtrainStep(x.leg);
    if (airtrain) return t(...airtrain.title);
    if (x.leg.how === "shuttle_stop" || x.leg.how === "from_shuttle") return t(...changeHow(x.leg));
    return x.leg.kind === "transfer" ? t("nav.sayChange") : t("trip.walkTo", { place: x.leg.to?.name || "" });
  }

  function button(label, run, kind = "") {
    const b = el("button", `btn small ${kind}`.trim(), label);
    b.type = "button";
    b.addEventListener("click", run);
    return b;
  }

  function replanHere(seen = null) {
    // Off course on a ride (CL-58): from where the GPS last saw you, even if it's lost again since.
    if (seen && Number.isFinite(seen.lat)) {
      stop();
      opts.onReplan?.({ lat: seen.lat, lon: seen.lon, name: t("trip.myLocation"), here: true });
      return;
    }
    // Underground the last fix can be from the station you started at: then use the station you're in now.
    const { from, at } = stage().leg;
    const station = [from, at].find((place) => place?.id);
    const useFix = fix && (!station || Date.now() - fix.at < FRESH_FIX_MS);
    const here = useFix ? { lat: fix.lat, lon: fix.lon, name: t("trip.myLocation"), here: true }
      : station ? { id: station.id, name: station.name } : null;
    stop();
    opts.onReplan?.(here);
  }

  function stop() {
    ended = true;
    stopWatching();
    timers.forEach(clearInterval);
    voice.cancel();
    try { wakeLock?.release(); } catch (_) {}
    document.removeEventListener("visibilitychange", onVisible);
    window.removeEventListener("nyc:nav-settings", onSettings);
    window.speechSynthesis?.removeEventListener?.("voiceschanged", onVoicesChanged);
    window.removeEventListener("offline", onOffline);
    window.removeEventListener("online", onOnline);
    map.getContainer().classList.remove("nav-dark");
    map.off("dragstart", onDrag);
    if (headingUp) setHeadingUp(false);
    layer.remove();
    screen.remove();
    document.body.classList.remove("navigating");
    map.getContainer().classList.remove("map-style-street-nav");
    map.invalidateSize();
    clearNav();
  }

  // ---------- go ----------
  map.getContainer().classList.toggle("nav-dark", settings.look === "dark");
  drawStageMarkers();
  keepAwake();
  startWatching();
  timers.push(setInterval(() => { if (stage().kind !== "walk" || !fix) render(); }, TICK_MS));
  let lastState = "";
  timers.push(setInterval(() => { // GPS going quiet (indoors, underground): say so instead of pretending
    const now = gpsState();
    if (now !== lastState) { lastState = now; markDot(); render(); }
  }, 5000));
  timers.push(setInterval(loadDepartures, ARRIVALS_POLL_MS));
  go(index, { speak: false });
  saveWalksAhead();
  if (settings.orientation === "heading") setHeadingUp(true);
  say(stages[index].kind === "walk" ? t("nav.starting", { place: placeName(lastTo()) }) : stageSpeech());
  return { stop, stage: () => stage(), state: () => ({ index, fix, route, follow, headingUp, walked: progressAt, routeProblem, verified: !!route && !route.estimated, doneLength: doneLine?.getLatLngs().length || 0 }) };
}
