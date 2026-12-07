// Trains on the map: estimated positions from the MTA's live feeds (/api/trains/).
// The feeds give each train's next stop and times, not GPS, so every marker is an
// estimate. It glides along the track between its last stop and its next one, and is
// drawn hollow with a note when the feed has gone quiet (stale).

import { LINE_COLORS, DARK_TEXT_LINES, bullet, el, icon, shortName } from "./components.js";
import { t, tn } from "./i18n.js";
import { getJSON } from "./shell.js";
import { clockText, minutesUntil } from "./trip.js";

const L = window.L;
const POLL_MS = 20 * 1000;
const TICK_MS = 1000;
const MIN_ZOOM_LETTERS = 13; // below this, trains are plain dots
const NEXT_STOPS_SHOWN = 5;
const SMALL_DOT_ZOOM = 12; // zoomed further out than this, trains are tiny dots
const SECONDS_PER_MIN = 60;

/** [lat, lon] a share `f` (0..1) of the way along `path`, measured by distance. */
export function along(path, f) {
  if (!path?.length) return null;
  if (path.length === 1 || f <= 0) return path[0];
  if (f >= 1) return path[path.length - 1];
  const lengths = [];
  let total = 0;
  for (let i = 1; i < path.length; i += 1) {
    const d = Math.hypot(path[i][0] - path[i - 1][0], (path[i][1] - path[i - 1][1]) * 0.7566);
    lengths.push(d);
    total += d;
  }
  let target = f * total;
  for (let i = 0; i < lengths.length; i += 1) {
    if (target <= lengths[i] || i === lengths.length - 1) {
      const s = lengths[i] ? target / lengths[i] : 0;
      const a = path[i];
      const b = path[i + 1];
      return [a[0] + (b[0] - a[0]) * s, a[1] + (b[1] - a[1]) * s];
    }
    target -= lengths[i];
  }
  return path[path.length - 1];
}

/** How far along its current hop a train is (0..1) at `nowSeconds`. */
export function progress(train, nowSeconds) {
  if (train.status === "at_station" || train.reach <= train.leave) return 1;
  return Math.max(0, Math.min(1, (nowSeconds - train.leave) / (train.reach - train.leave)));
}

export function createTrainLayer(map, { visibleRoutes = () => true, onStation = () => {} } = {}) {
  const layer = L.layerGroup();
  const markers = new Map(); // train id -> marker
  let trains = [];
  let feeds = {};
  let pollTimer = null;
  let tickTimer = null;
  let enabled = false;
  let openId = null;
  const listeners = new Set();

  const zoomedIn = () => map.getZoom() >= MIN_ZOOM_LETTERS;

  function iconFor(train) {
    const color = LINE_COLORS[train.route] || "#808183";
    const dark = DARK_TEXT_LINES.includes(train.route);
    const letter = zoomedIn() ? shortName(train.route) : "";
    const cls = `train-marker${train.stale ? " stale" : ""}${train.status === "at_station" ? " stopped" : ""}${letter ? "" : " dot"}`;
    const size = letter ? 20 : map.getZoom() >= SMALL_DOT_ZOOM ? 9 : 6;
    return L.divIcon({
      className: cls,
      html: `<span style="--c:${color};--fg:${dark ? "#111" : "#fff"}">${letter}</span>`,
      iconSize: [size, size],
      iconAnchor: [size / 2, size / 2],
    });
  }

  function popupFor(train) {
    const box = el("div", "popup train-popup");
    const head = el("h3");
    head.append(bullet(train.route), document.createTextNode(` ${t("trains.title", { line: shortName(train.route), place: train.toward })}`));
    box.append(head);
    const where = train.status === "at_station" || !train.prev
      ? t("trains.atStation", { place: train.next.name })
      : t("trains.between", { a: train.prev.name, b: train.next.name });
    box.append(el("p", "meta", where));
    box.append(el("h4", null, t("trains.next")));
    const list = el("ol", "train-next");
    train.upcoming.slice(0, NEXT_STOPS_SHOWN).forEach((stop) => {
      const li = el("li");
      const link = el("button", "text-btn", stop.name);
      link.type = "button";
      link.addEventListener("click", () => onStation(stop.id));
      const minutes = minutesUntil(stop.at);
      li.append(link, el("span", "meta", `${clockText(new Date(stop.at * 1000))} · ${minutes ? t("trip.min", { min: minutes }) : t("arrivals.now")}`));
      list.append(li);
    });
    box.append(list);
    const note = el("p", "meta estimate-note");
    note.append(icon("info"), document.createTextNode(` ${t("trains.estimated")}`));
    box.append(note);
    if (train.stale) {
      const age = Math.max(...Object.values(feeds).map((f) => f.age || 0));
      box.append(el("p", "planned", t("trains.stale", { min: Math.round(age / SECONDS_PER_MIN) })));
    }
    return box;
  }

  function place(nowSeconds = Date.now() / 1000) {
    const seen = new Set();
    for (const train of trains) {
      if (!visibleRoutes(train.route)) continue;
      const at = along(train.path, progress(train, nowSeconds));
      if (!at) continue;
      seen.add(train.id);
      let marker = markers.get(train.id);
      if (!marker) {
        marker = L.marker(at, { icon: iconFor(train), keyboard: false, title: t("trains.title", { line: shortName(train.route), place: train.toward }), zIndexOffset: 500 });
        marker.bindPopup(() => popupFor(trains.find((x) => x.id === train.id) || train), { maxWidth: 280 });
        marker.on("popupopen", () => { openId = train.id; });
        marker.on("popupclose", () => { if (openId === train.id) openId = null; });
        marker.addTo(layer);
        marker.trainKey = `${train.stale}|${train.status}|${map.getZoom()}`;
        markers.set(train.id, marker);
      } else {
        marker.setLatLng(at);
        const key = `${train.stale}|${train.status}|${map.getZoom()}`;
        if (key !== marker.trainKey) { marker.setIcon(iconFor(train)); marker.trainKey = key; }
      }
    }
    for (const [id, marker] of markers) {
      if (!seen.has(id)) { layer.removeLayer(marker); markers.delete(id); }
    }
  }

  async function poll() {
    if (!enabled || document.hidden) return;
    try {
      const data = await getJSON("/api/trains/");
      trains = data.trains || [];
      feeds = data.feeds || {};
      place();
      if (openId) markers.get(openId)?.setPopupContent(popupFor(trains.find((x) => x.id === openId)));
      listeners.forEach((fn) => fn({ count: trains.length, ok: Object.values(feeds).some((f) => f.ok), stale: trains.some((x) => x.stale) }));
    } catch (_) {
      listeners.forEach((fn) => fn({ count: 0, ok: false }));
    }
  }

  function start() {
    if (enabled) return;
    enabled = true;
    layer.addTo(map);
    poll();
    pollTimer = setInterval(poll, POLL_MS);
    tickTimer = setInterval(() => { if (!document.hidden) place(); }, TICK_MS);
  }

  function stop() {
    enabled = false;
    clearInterval(pollTimer);
    clearInterval(tickTimer);
    layer.remove();
    layer.clearLayers();
    markers.clear();
  }

  // Positions are recomputed in screen space after a zoom; don't animate that jump.
  map.on("zoomstart", () => map.getContainer().classList.add("trains-still"));
  map.on("zoomend", () => {
    markers.forEach((m) => { m.trainKey = ""; });
    place();
    setTimeout(() => map.getContainer().classList.remove("trains-still"), 50);
  });
  document.addEventListener("visibilitychange", () => { if (!document.hidden && enabled) poll(); });

  return {
    start, stop,
    refresh: () => place(),
    isOn: () => enabled,
    onUpdate: (fn) => listeners.add(fn),
    trains: () => trains,
  };
}

export const trainCountText = (n) => tn("trains.count", n);
