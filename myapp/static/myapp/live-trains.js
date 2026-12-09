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
const VIEW_PADDING = 0.5; // ask for trains half a screen beyond each edge, so panning finds them already there
const MOVE_REFETCH_MS = 400;
const MIN_ZOOM_LETTERS = 13; // below this, trains are plain dots
const NEXT_STOPS_SHOWN = 5;
const SMALL_DOT_ZOOM = 12; // zoomed further out than this, trains are tiny dots
const HIDE_BELOW_ZOOM = 11; // city-wide view: no train dots at all (the lines and their status say enough)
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
    const cls = `train-marker${train.stale ? " stale" : ""}${train.status === "at_station" ? " stopped" : ""}${letter ? "" : " dot"}${train.express ? " express" : ""}`;
    const size = letter ? 20 : map.getZoom() >= SMALL_DOT_ZOOM ? 9 : 5;
    // An arrow shows which way the train is heading (turned to follow the track on every tick).
    const arrow = letter && train.status !== "at_station" ? '<i class="train-dir" aria-hidden="true"></i>' : "";
    return L.divIcon({
      className: cls,
      html: `${arrow}<span style="--c:${color};--fg:${dark ? "#111" : "#fff"}"><b>${letter}</b></span>`,
      iconSize: [size, size],
      iconAnchor: [size / 2, size / 2],
    });
  }

  /** Screen angle (degrees, 0 = up) the train is moving in along its path. */
  function heading(train, f) {
    const a = along(train.path, Math.max(0, f - 0.05));
    const b = along(train.path, Math.min(1, f + 0.05));
    if (!a || !b || (a[0] === b[0] && a[1] === b[1])) return null;
    const pa = map.latLngToLayerPoint(a);
    const pb = map.latLngToLayerPoint(b);
    return (Math.atan2(pb.x - pa.x, -(pb.y - pa.y)) * 180) / Math.PI;
  }

  function turn(marker, train, f) {
    const arrow = marker.getElement?.()?.querySelector(".train-dir");
    if (!arrow) return;
    const angle = heading(train, f);
    arrow.style.display = angle === null ? "none" : "";
    if (angle !== null) arrow.style.transform = `rotate(${Math.round(angle)}deg)`;
  }

  function titleFor(train) {
    const base = t("trains.title", { line: shortName(train.route), place: train.toward });
    const minutes = minutesUntil(train.next.at);
    const next = train.status === "at_station" ? t("trains.atStation", { place: train.next.name })
      : t("trains.nextStop", { place: train.next.name, when: minutes ? t("trip.min", { min: minutes }) : t("arrivals.now") });
    return `${base}${train.express ? ` (${t("trains.express")})` : ""}. ${next}`;
  }

  function popupFor(train) {
    const box = el("div", "popup train-popup");
    const head = el("h3");
    head.append(bullet(train.route), document.createTextNode(` ${t("trains.title", { line: shortName(train.route), place: train.toward })}`));
    box.append(head);
    if (train.express) box.append(el("p", "train-express", t("trains.expressNote")));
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
    if (train.reported) {
      const ago = Math.max(0, Math.round(Date.now() / 1000 - train.reported));
      note.append(document.createTextNode(` ${t("trains.reported", { time: clockText(new Date(train.reported * 1000)), sec: ago })}`));
    }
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
      const f = progress(train, nowSeconds);
      const at = along(train.path, f);
      if (!at) continue;
      seen.add(train.id);
      let marker = markers.get(train.id);
      if (!marker) {
        marker = L.marker(at, { icon: iconFor(train), keyboard: false, title: titleFor(train), zIndexOffset: 500 });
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
        const el = marker.getElement?.();
        if (el && el.title !== titleFor(train)) el.title = titleFor(train);
      }
      turn(marker, train, f);
    }
    for (const [id, marker] of markers) {
      if (!seen.has(id)) { layer.removeLayer(marker); markers.delete(id); }
    }
  }

  /** Ask only for trains around what's on screen, with track detail to match the zoom. */
  function viewQuery() {
    const b = map.getBounds().pad(VIEW_PADDING);
    const zoom = map.getZoom();
    const tol = zoom >= 15 ? 0 : zoom >= 13 ? 0.00005 : zoom >= 11 ? 0.0002 : 0.0006;
    const r = (x) => x.toFixed(4);
    return `bbox=${r(b.getSouth())},${r(b.getWest())},${r(b.getNorth())},${r(b.getEast())}&tol=${tol}`;
  }

  async function poll() {
    if (!enabled || document.hidden) return;
    try {
      const data = await getJSON(`/api/trains/?${viewQuery()}`);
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
  const farOut = () => map.getContainer().classList.toggle("trains-far", map.getZoom() < HIDE_BELOW_ZOOM);
  farOut();
  map.on("zoomend", () => {
    farOut();
    markers.forEach((m) => { m.trainKey = ""; });
    place();
    setTimeout(() => map.getContainer().classList.remove("trains-still"), 50);
  });
  document.addEventListener("visibilitychange", () => { if (!document.hidden && enabled) poll(); });
  // The view changed: fetch the trains there (once the map settles).
  let moveTimer = null;
  map.on("moveend", () => {
    if (!enabled) return;
    clearTimeout(moveTimer);
    moveTimer = setTimeout(poll, MOVE_REFETCH_MS);
  });

  return {
    start, stop,
    refresh: () => place(),
    isOn: () => enabled,
    onUpdate: (fn) => listeners.add(fn),
    trains: () => trains,
  };
}

export const trainCountText = (n) => tn("trains.count", n);
