// Extra map layers, each switched on/off by the rider and drawn only when zoomed in enough to
// be readable: live buses (MTA Bus Time, reported positions), bus stops (with live arrivals),
// and subway entrances/exits. Buses are grouped into clusters until zoomed in.

import { nycFerryPopup } from "./nycferry-text.js";
import { el } from "./components.js";
import { locale, t } from "./i18n.js";
import { nyClockText } from "./ny-time.js";
import { getJSON } from "./shell.js";
import "./i18n-nav.js";

const L = window.L;
const BUS_MIN_ZOOM = 13;
const BUS_SINGLE_ZOOM = 15; // below this, nearby buses are clustered
const CLUSTER_PX = 56;
const STOPS_MIN_ZOOM = 16;
const ENTRANCES_MIN_ZOOM = 16;
const BIKES_MIN_ZOOM = 15;
const BIKES_POLL_MS = 60000; // Citi Bike's status feed refreshes about every minute
const BIKES_MAX_RADIUS_M = 2000; // the server's limit
const BIKE_COLORS = { some: "#0b7a75", none: "#9aa0a6", unknown: "#ffffff" };
const BUS_POLL_MS = 20000;
const STALE_S = 90; // older reports are drawn faded and say how old they are
const GLIDE_MS = 1500; // a reported move is animated, not jumped
const PAD = 0.15;
const KEY = "nyc-transit-map-layers";

export function savedLayers() {
  try { return { buses: false, stops: false, entrances: false, nearby: true, walks: true, ferry: false, nycferry: false, citibike: false, ...JSON.parse(localStorage.getItem(KEY) || "{}") }; } catch (_) {
    return { buses: false, stops: false, entrances: false, nearby: true, walks: true, ferry: false, nycferry: false, citibike: false };
  }
}
export function saveLayers(state) { try { localStorage.setItem(KEY, JSON.stringify(state)); } catch (_) {} }

const bbox = (map, pad = PAD) => {
  const b = map.getBounds().pad(pad);
  return [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()].map((x) => x.toFixed(4)).join(",");
};
const ago = (s) => (s < 60 ? t("buses.secAgo", { n: Math.round(s) }) : t("buses.minAgo", { n: Math.round(s / 60) }));
const clock = (epoch) => nyClockText(new Date(epoch * 1000), locale());

/** Live buses: reported positions, gliding between reports, clustered when zoomed out. */
export function createBusLayer(map, { onStatus, route = null } = {}) {
  const layer = L.layerGroup();
  const markers = new Map(); // id -> {marker, bus}
  let clusters = L.layerGroup().addTo(layer);
  let timer = null;
  let on = false;
  let only = route;
  let last = [];
  let seq = 0;

  function icon(bus) {
    const stale = bus.age_s != null && bus.age_s > STALE_S;
    const arrow = Number.isFinite(bus.bearing) ? `<span class="bus-dir" style="transform:rotate(${bus.bearing}deg)"></span>` : "";
    return L.divIcon({ className: "", html: `<div class="bus-marker${stale ? " stale" : ""}${only ? " focus" : ""}">${arrow}<b>${bus.route}</b></div>`, iconSize: [44, 22], iconAnchor: [22, 11] });
  }

  function glide(marker, to) {
    const from = marker.getLatLng();
    const start = performance.now();
    const step = (now) => {
      const f = Math.min(1, (now - start) / GLIDE_MS);
      marker.setLatLng([from.lat + (to[0] - from.lat) * f, from.lng + (to[1] - from.lng) * f]);
      if (f < 1) requestAnimationFrame(step);
    };
    if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) marker.setLatLng(to); else requestAnimationFrame(step);
  }

  async function details(bus, marker) {
    const box = el("div", "bus-popup");
    box.append(el("strong", null, t("buses.title", { route: bus.route })),
      el("p", "meta", `${bus.age_s != null ? t("buses.reported", { ago: ago(bus.age_s) }) : ""}${bus.next_stop ? ` · ${t("buses.nextStop", { place: bus.next_stop })}` : ""}`));
    marker.bindPopup(box, { maxWidth: 280 }).openPopup();
    try {
      const info = await getJSON(`/api/bus/${encodeURIComponent(bus.id)}/`, { timeout: 8000, retries: 0 });
      if (!info.found) return;
      box.replaceChildren(el("strong", null, `${t("buses.title", { route: info.route || bus.route })} → ${info.toward}`));
      const list = el("ol", "bus-next");
      for (const s of info.next_stops) list.append(el("li", null, `${s.name}${s.at ? ` · ${clock(s.at)}` : ""}${s.away ? ` (${s.away})` : ""}`));
      box.append(list, el("p", "meta", `${t("buses.reported", { ago: ago(bus.age_s || 0) })} · MTA Bus Time`));
      marker.getPopup()?.update();
    } catch (_) { /* keep the short version */ }
  }

  function draw() {
    clusters.clearLayers();
    const z = map.getZoom();
    const seen = new Set();
    if (z < BUS_SINGLE_ZOOM && !only) {
      // Group buses that would overlap on screen into one bubble with a count.
      markers.forEach(({ marker }) => layer.removeLayer(marker));
      markers.clear();
      const cells = new Map();
      for (const bus of last) {
        const p = map.latLngToLayerPoint([bus.lat, bus.lon]);
        const k = `${Math.floor(p.x / CLUSTER_PX)}:${Math.floor(p.y / CLUSTER_PX)}`;
        if (!cells.has(k)) cells.set(k, []);
        cells.get(k).push(bus);
      }
      cells.forEach((group) => {
        const lat = group.reduce((a, b) => a + b.lat, 0) / group.length;
        const lon = group.reduce((a, b) => a + b.lon, 0) / group.length;
        const routes = [...new Set(group.map((b) => b.route))].slice(0, 3).join(" ");
        const m = L.marker([lat, lon], { icon: L.divIcon({ className: "", html: `<div class="bus-cluster"><b>${group.length}</b><span>${routes}</span></div>`, iconSize: [52, 30], iconAnchor: [26, 15] }), keyboard: false });
        m.on("click", () => map.setView([lat, lon], BUS_SINGLE_ZOOM));
        m.bindTooltip(t("buses.cluster", { n: group.length }), { direction: "top" });
        clusters.addLayer(m);
      });
      return;
    }
    for (const bus of last) {
      seen.add(bus.id);
      const known = markers.get(bus.id);
      if (known) {
        if (known.bus.lat !== bus.lat || known.bus.lon !== bus.lon) glide(known.marker, [bus.lat, bus.lon]);
        known.marker.setIcon(icon(bus));
        known.bus = bus;
      } else {
        const marker = L.marker([bus.lat, bus.lon], { icon: icon(bus), keyboard: true, title: t("buses.title", { route: bus.route }) });
        marker.on("click", () => details(markers.get(bus.id)?.bus || bus, marker));
        layer.addLayer(marker);
        markers.set(bus.id, { marker, bus });
      }
    }
    markers.forEach((entry, id) => { if (!seen.has(id)) { layer.removeLayer(entry.marker); markers.delete(id); } }); // stale or out of view
  }

  async function refresh() {
    if (!on) return;
    if (map.getZoom() < BUS_MIN_ZOOM && !only) { last = []; draw(); onStatus?.(t("buses.zoomIn")); return; }
    const mine = ++seq;
    try {
      const data = await getJSON(`/api/buses/?bbox=${bbox(map)}${only ? `&route=${encodeURIComponent(only)}` : ""}`, { timeout: 10000, retries: 0 });
      if (mine !== seq || !on) return;
      if (!data.live) { onStatus?.(t("buses.noKey")); return; }
      last = data.buses;
      draw();
      onStatus?.(t("buses.count", { n: last.length }));
    } catch (_) { onStatus?.(t("buses.failed")); }
  }

  const onMove = () => { clearTimeout(timer); timer = setTimeout(() => { refresh(); schedule(); }, 400); };
  function schedule() { clearTimeout(timer); timer = setTimeout(() => { if (document.visibilityState === "visible") refresh(); schedule(); }, BUS_POLL_MS); }

  return {
    set(value) {
      if (value === on) return; // a second set(true) must not add another moveend handler
      on = value;
      if (on) { layer.addTo(map); map.on("moveend", onMove); refresh(); schedule(); } else {
        map.off("moveend", onMove); clearTimeout(timer); layer.remove(); onStatus?.("");
      }
    },
    focusRoute(r) { only = r || null; markers.forEach(({ marker }) => layer.removeLayer(marker)); markers.clear(); if (on) refresh(); },
    get on() { return on; },
  };
}

/** Bus stops (zoomed in): tap for the next buses there. */
export function createStopLayer(map, { onDirections } = {}) {
  const layer = L.layerGroup();
  let on = false;
  let seq = 0;
  async function refresh() {
    layer.clearLayers();
    if (!on || map.getZoom() < STOPS_MIN_ZOOM) return;
    const mine = ++seq;
    let data;
    try { data = await getJSON(`/api/bus-stops/?bbox=${bbox(map, 0.05)}`, { timeout: 25000, retries: 0 }); } catch (_) { return; }
    if (mine !== seq) return;
    for (const stop of data.stops || []) {
      const m = L.circleMarker([stop.lat, stop.lon], { radius: 5, color: "#fff", weight: 2, fillColor: "#0039a6", fillOpacity: 1, bubblingMouseEvents: false });
      m.bindTooltip(`${stop.name} · ${stop.routes.join(" ")}`, { direction: "top" });
      m.on("click", async () => {
        const box = el("div", "bus-popup");
        box.append(el("strong", null, stop.name), el("p", "meta", stop.routes.join(", ")));
        const go = el("button", "btn small", t("map.ctx.to"));
        go.type = "button";
        go.addEventListener("click", () => { map.closePopup(); onDirections?.({ lat: stop.lat, lon: stop.lon, name: stop.name }); });
        box.append(go);
        m.bindPopup(box).openPopup();
        try {
          const live = await getJSON(`/api/bus-arrivals/?stop=${encodeURIComponent(stop.id)}`, { timeout: 8000, retries: 0 });
          if (live.live && live.minutes.length) box.insertBefore(el("p", "trip-live live", t("bus.live", { list: live.minutes.join(", ") })), go);
        } catch (_) { /* schedule only */ }
      });
      layer.addLayer(m);
    }
  }
  const onMove = () => refresh();
  return {
    set(value) { on = value; if (on) { layer.addTo(map); map.on("moveend", onMove); refresh(); } else { map.off("moveend", onMove); layer.remove(); } },
    get on() { return on; },
  };
}

/** Subway entrances and exits (zoomed in), from MTA data. */
export function createEntranceLayer(map) {
  const layer = L.layerGroup();
  let on = false;
  let seq = 0;
  async function refresh() {
    layer.clearLayers();
    if (!on || map.getZoom() < ENTRANCES_MIN_ZOOM) return;
    const mine = ++seq;
    let data;
    try { data = await getJSON(`/api/entrances/?bbox=${bbox(map, 0.05)}`, { timeout: 10000, retries: 0 }); } catch (_) { return; }
    if (mine !== seq) return;
    for (const x of data.entrances || []) {
      const icon = L.divIcon({ className: "", html: `<span class="entrance-pin ${x.kind}${x.entry ? "" : " exit-only"}">M</span>`, iconSize: [16, 16] });
      const m = L.marker([x.lat, x.lon], { icon, keyboard: false });
      const where = x.streets ? t("exit.corner", { corner: x.corner, streets: x.streets }) : t("exit.side", { corner: x.corner });
      m.bindTooltip(`${x.name}: ${where} · ${t(`exit.kind.${x.kind}`)}${x.entry ? "" : ` · ${t("map.exitOnly")}`}`, { direction: "top" });
      layer.addLayer(m);
    }
  }
  const onMove = () => refresh();
  return {
    set(value) { on = value; if (on) { layer.addTo(map); map.on("moveend", onMove); refresh(); } else { map.off("moveend", onMove); layer.remove(); } },
    get on() { return on; },
  };
}

export const FERRY_COLOR = "#f47b20"; // the boats' orange (as in planned ferry rides)

/** The Staten Island Ferry: its two terminals and the crossing, drawn as a dashed straight line (the
 * boat's real course isn't in our data, and the tooltip says so). `ends` = [{name, lat, lon}, {…}], or a
 * function giving them (called on each draw). */
export function createFerryLayer(map, ends) {
  const layer = L.layerGroup();
  let on = false;
  const draw = () => {
    layer.clearLayers();
    const at = typeof ends === "function" ? ends() : ends; // the stations may still be loading
    if (!at || at.length !== 2 || at.some((e) => !Number.isFinite(e?.lat))) return;
    const line = L.polyline(at.map((e) => [e.lat, e.lon]), { color: FERRY_COLOR, weight: 4, dashArray: "8 8", opacity: 0.9, className: "ferry-line" });
    line.bindTooltip(`${t("ferry.name")} · ${t("ferry.layerNote")}`, { sticky: true });
    layer.addLayer(line);
    for (const e of at) {
      const icon = L.divIcon({ className: "", html: '<span class="ferry-pin" aria-hidden="true">F</span>', iconSize: [18, 18] });
      layer.addLayer(L.marker([e.lat, e.lon], { icon, keyboard: false, title: e.name }).bindTooltip(`${e.name} · ${t("ferry.layerNote")}`, { direction: "top" }));
    }
  };
  return {
    set(value) { on = value; if (on) { draw(); layer.addTo(map); } else layer.remove(); },
    get on() { return on; },
    get count() { return layer.getLayers().length; },
    redraw() { if (on) draw(); },
  };
}

/** What a Citi Bike dock says, in words: live counts only when the server trusts them. */
export function bikeText(dock) {
  if (!dock.known) return t("bike.unknown");
  const parts = [t("bike.bikes", { n: dock.bikes })];
  if (Number.isFinite(dock.ebikes) && dock.ebikes > 0) parts.push(t("bike.ebikes", { n: dock.ebikes }));
  parts.push(t("bike.docks", { n: dock.docks }));
  if (!dock.renting) parts.push(t("bike.notRenting"));
  if (!dock.returning) parts.push(t("bike.notReturning"));
  return parts.join(" · ");
}

export const bikeColor = (dock) => (!dock.known ? BIKE_COLORS.unknown : dock.renting && dock.bikes > 0 ? BIKE_COLORS.some : BIKE_COLORS.none);

/** Citi Bike docks (zoomed in), with bikes, e-bikes and free docks from Citi Bike's live feed. */
const BIKES_MAP_LIMIT = 250; // every dock in the view (citibike.MAP_MAX_RESULTS), not just the nearest 10
export function createBikeLayer(map, { onStatus } = {}) {
  const layer = L.layerGroup();
  let on = false;
  let seq = 0;
  let timer = null;
  async function refresh() {
    if (!on) return;
    if (map.getZoom() < BIKES_MIN_ZOOM) { layer.clearLayers(); onStatus?.(t("bike.zoomIn")); return; }
    const mine = ++seq;
    const c = map.getCenter();
    const radius = Math.min(BIKES_MAX_RADIUS_M, Math.round(c.distanceTo(map.getBounds().getNorthEast())));
    let data;
    try { data = await getJSON(`/api/citibike/?lat=${c.lat.toFixed(5)}&lon=${c.lng.toFixed(5)}&radius=${radius}&limit=${BIKES_MAP_LIMIT}`, { timeout: 10000, retries: 0 }); } catch (_) {
      if (mine === seq) onStatus?.(t("bike.unavailable"));
      return;
    }
    if (mine !== seq || !on) return;
    layer.clearLayers();
    for (const dock of data.stations || []) {
      const m = L.circleMarker([dock.lat, dock.lon], { radius: 6, color: "#0b7a75", weight: 2, fillColor: bikeColor(dock), fillOpacity: 1, bubblingMouseEvents: false });
      m.bindTooltip(`${dock.name} · ${bikeText(dock)}`, { direction: "top" });
      layer.addLayer(m);
    }
    onStatus?.(data.ok ? t("bike.source") : `${t("bike.unavailable")} · ${t("bike.source")}`);
  }
  const onMove = () => refresh();
  const schedule = () => { clearTimeout(timer); timer = setTimeout(() => { refresh(); schedule(); }, BIKES_POLL_MS); };
  return {
    set(value) {
      if (value === on) return; // a second set(true) must not add another moveend handler
      on = value;
      if (on) { layer.addTo(map); map.on("moveend", onMove); refresh(); schedule(); } else {
        map.off("moveend", onMove); clearTimeout(timer); layer.clearLayers(); layer.remove(); onStatus?.("");
      }
    },
    get on() { return on; },
  };
}

/** NYC Ferry (IN-06 stage 3): route lines and landings, each with its next boats from the published
 *  timetable (popup text in nycferry-text.js). While on, it refetches every minute and re-renders an
 *  open popup every 30 s, so a boat that has left drops off; a failed refetch keeps the lines and
 *  landings but no times. Only the newest request counts: starting one (or switching the layer off)
 *  aborts the one before and discards its result, each is aborted after NYC_FERRY_FETCH_TIMEOUT ms,
 *  and boat times are dated from when their request started. `now` (epoch seconds) and the timers
 *  can be swapped in tests. */
export const NYC_FERRY_FETCH_TIMEOUT = 30000;
export function createNycFerryLayer(map, clock, { now = () => Date.now() / 1000, every = setInterval, stop = clearInterval,
  later = setTimeout, unlater = clearTimeout } = {}) {
  const layer = L.layerGroup();
  const markers = [];
  let on = false;
  let data = null;  // the last good response, plus fetched_at / failed
  let drawn = "";
  let timers = [];
  let seq = 0;          // the newest request; an older one's result is discarded
  let pending = null;   // { controller, timer } of the request in flight
  const cancel = () => {
    if (!pending) return;
    unlater(pending.timer);
    pending.controller?.abort();
    pending = null;
  };
  const popupBox = (landing) => {
    const box = document.createElement("div");
    nycFerryPopup(landing, data, clock, now()).forEach((text, i) => {
      const p = document.createElement(i === 0 ? "h3" : "p");
      if (i) p.className = "meta";
      p.textContent = text;
      box.append(p);
    });
    return box;
  };
  const landingById = (id) => (data?.landings || []).find((l) => l.id === id);
  const draw = () => {
    // Geography only changes with a new timetable, so redraw only then (a redraw would close an open popup).
    const key = JSON.stringify([Object.keys(data.lines || {}), (data.landings || []).map((l) => l.id)]);
    if (key === drawn) return;
    drawn = key;
    layer.clearLayers();
    markers.length = 0;
    for (const [route, shapes] of Object.entries(data.lines || {})) {
      const color = data.routes[route]?.color || "#0B4F8A";
      for (const shape of shapes) {
        if (shape.length < 2) continue;
        layer.addLayer(L.polyline(shape, { color, weight: 3, dashArray: "6 6", opacity: 0.85, className: "nycferry-line" })
          .bindTooltip(`NYC Ferry ${data.routes[route]?.name || route}`, { sticky: true }));
      }
    }
    for (const landing of data.landings || []) {
      const marker = L.circleMarker([landing.lat, landing.lon], { radius: 6, color: "#0B4F8A", weight: 2, fillColor: "#ffffff", fillOpacity: 1 });
      marker.bindTooltip(landing.name, { direction: "top" });
      marker.bindPopup(() => popupBox(landingById(landing.id) || landing));
      marker.landingId = landing.id;
      markers.push(marker);
      layer.addLayer(marker);
    }
  };
  const refreshOpen = () => {
    if (!data) return;
    for (const marker of markers) {
      if (marker.isPopupOpen?.()) marker.setPopupContent(popupBox(landingById(marker.landingId) || { name: "", next: [] }));
    }
  };
  const load = async () => {
    cancel();
    const mine = ++seq;
    const started = now();
    const controller = typeof AbortController === "function" ? new AbortController() : null;
    const request = { controller, timer: later(() => controller?.abort(), NYC_FERRY_FETCH_TIMEOUT) };
    pending = request;
    let fresh = null;
    try {
      const response = await fetch("/api/nycferry/", controller ? { signal: controller.signal } : {});
      fresh = response.ok ? await response.json() : null;
    } catch { fresh = null; }
    if (pending === request) { unlater(request.timer); pending = null; }
    if (mine !== seq) return;  // superseded by a newer request, or the layer was switched off meanwhile
    if (fresh?.ok) data = { ...fresh, fetched_at: started, failed: false };
    else if (data) data = { ...data, failed: true };  // keep the geography, drop the times
    if (on && data) { draw(); refreshOpen(); }
  };
  return {
    set(value) {
      on = value;
      timers.forEach(stop);
      timers = [];
      cancel();
      seq += 1;  // a result still on its way from before this switch is discarded
      if (on) {
        layer.addTo(map);
        load();
        timers = [every(load, 60000), every(refreshOpen, 30000)];
      } else layer.remove();
    },
    get on() { return on; },
    get count() { return layer.getLayers().length; },
    refresh: load,
    tick: refreshOpen,
  };
}
