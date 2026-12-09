// "Nearby": subway entrances, cafés, food, groceries, pharmacies, parks… within a short walk
// of a point, from OpenStreetMap (see places_api.py). Picking one starts walking directions.
//   /api/nearby/?lat=&lon=&kind=   places of one kind, nearest first
//   /api/reverse/?lat=&lon=        the address at a point

import { el, icon } from "./components.js";
import { t } from "./i18n.js";
import { getJSON } from "./shell.js";
import { distanceText } from "./walk.js";
import "./i18n-nav.js";

export const NEARBY_KINDS = ["subway", "cafe", "restaurant", "grocery", "pharmacy", "park", "atm", "restroom"];
const KIND_ICONS = { subway: "train-front", cafe: "coffee", restaurant: "utensils", grocery: "shopping-basket", pharmacy: "pill", park: "trees", atm: "landmark", restroom: "info" };
const WALK_M_PER_MIN = 80;
const SHOWN = 8;

export const walkText = (place) => `${t("near.walk", { min: Math.max(1, Math.round(place.distance_m / WALK_M_PER_MIN)) })} · ${distanceText(place.distance_m)}`;
export const kindIcon = (kind) => KIND_ICONS[kind] || "map-pin";

// OpenStreetMap places straight from the browser: the public Overpass servers refuse requests from
// cloud hosts like ours, but serve browsers. Same small query the server would send, cached here.
const OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter",
  "https://maps.mail.ru/osm/tools/overpass/api/interpreter"];
const RADIUS_M = 700;
const OVERPASS_TIMEOUT_MS = 30000; // public Overpass can be slow at busy times
const HEDGE_AFTER_MS = 6000; // no answer yet: also ask the other public servers, first answer wins
const FILTERS = {
  subway: ['node["railway"="subway_entrance"]'],
  cafe: ['nwr["amenity"="cafe"]'],
  restaurant: ['nwr["amenity"~"^(restaurant|fast_food)$"]'],
  grocery: ['nwr["shop"~"^(supermarket|convenience|greengrocer|grocery)$"]'],
  pharmacy: ['nwr["amenity"="pharmacy"]', 'nwr["shop"="chemist"]'],
  park: ['nwr["leisure"~"^(park|playground|garden)$"]["name"]'],
  atm: ['nwr["amenity"~"^(atm|bank)$"]'],
  restroom: ['nwr["amenity"="toilets"]'],
};
const memo = new Map();

function metres(a, b) {
  const k = Math.PI / 180;
  return 6371000 * Math.hypot((b.lat - a.lat) * k, (b.lon - a.lon) * k * Math.cos(a.lat * k));
}

/** Overpass elements -> [{name, label, lat, lon, distance_m, hours?}], named only, nearest first. */
export function simplifyOverpass(payload, kind, here) {
  const seen = new Set();
  const out = [];
  for (const e of payload?.elements || []) {
    const lat = e.lat ?? e.center?.lat;
    const lon = e.lon ?? e.center?.lon;
    if (!Number.isFinite(lat) || !Number.isFinite(lon)) continue;
    const tags = e.tags || {};
    let name = tags.name || (kind !== "subway" ? tags.brand : null);
    if (kind === "subway") name = name || tags.ref || t("near.kind.subway");
    if (!name) continue;
    const key = `${name.toLowerCase()}|${lat.toFixed(4)}|${lon.toFixed(4)}`;
    if (seen.has(key)) continue;
    seen.add(key);
    const label = [tags["addr:housenumber"], tags["addr:street"]].filter(Boolean).join(" ");
    out.push({ name, label, lat, lon, kind, distance_m: Math.round(metres(here, { lat, lon })), ...(tags.opening_hours ? { hours: tags.opening_hours } : {}) });
  }
  return out.sort((a, b) => a.distance_m - b.distance_m).slice(0, 25);
}

async function overpassNearby(kind, here) {
  const spot = { lat: Math.round(here.lat * 1000) / 1000, lon: Math.round(here.lon * 1000) / 1000 };
  const key = `${kind}|${spot.lat}|${spot.lon}`;
  if (memo.has(key)) return memo.get(key).map((p) => ({ ...p, distance_m: Math.round(metres(here, p)) })).sort((a, b) => a.distance_m - b.distance_m);
  const around = `(around:${RADIUS_M},${spot.lat},${spot.lon})`;
  const query = `[out:json][timeout:10];(${FILTERS[kind].map((f) => `${f}${around};`).join("")});out center 75;`;
  const controllers = [];
  const ask = (url) => {
    const ctrl = new AbortController();
    controllers.push(ctrl);
    return fetch(url, { method: "POST", body: new URLSearchParams({ data: query }), signal: ctrl.signal, credentials: "omit", referrerPolicy: "no-referrer" })
      .then((res) => { if (!res.ok) throw new Error(String(res.status)); return res.json(); });
  };
  const deadline = setTimeout(() => controllers.forEach((c) => c.abort()), OVERPASS_TIMEOUT_MS);
  try {
    // Ask the main server; if it's slow (or says no), ask the other public servers too.
    const first = ask(OVERPASS[0]);
    const hedge = new Promise((resolve) => {
      const timer = setTimeout(resolve, HEDGE_AFTER_MS);
      first.catch(() => { clearTimeout(timer); resolve(); });
    }).then(() => Promise.any(OVERPASS.slice(1).map(ask)));
    const payload = await Promise.any([first, hedge]);
    const places = simplifyOverpass(payload, kind, spot);
    memo.set(key, places);
    return places.map((p) => ({ ...p, distance_m: Math.round(metres(here, p)) })).sort((a, b) => a.distance_m - b.distance_m);
  } finally {
    clearTimeout(deadline);
    controllers.forEach((c) => c.abort());
  }
}

const at = (p) => `lat=${p.lat.toFixed(5)}&lon=${p.lon.toFixed(5)}`;

/** The address at a point ({name, label, lat, lon}) or null. Never throws. */
export async function reverseGeocode(point) {
  try { return (await getJSON(`/api/reverse/?${at(point)}`, { timeout: 8000 })).place || null; } catch (_) { return null; }
}

/**
 * The nearby picker: kind chips, then a list. getCenter() resolves to {lat, lon} (or null when
 * we can't know where you are); onPick(place) is called with the chosen place.
 */
export function nearbyPicker({ getCenter, onPick, onResults }) {
  const box = el("div", "nearby");
  const chips = el("div", "nearby-chips");
  chips.setAttribute("role", "group");
  chips.setAttribute("aria-label", t("near.title"));
  const list = el("div", "nearby-list");
  list.setAttribute("aria-live", "polite");
  let kind = null;
  let seq = 0;

  NEARBY_KINDS.forEach((k) => {
    const chip = el("button", "quick-chip nearby-chip");
    chip.type = "button";
    chip.dataset.kind = k;
    chip.setAttribute("aria-pressed", "false");
    chip.append(icon(KIND_ICONS[k] || "map-pin"), el("span", null, t(`near.kind.${k}`)));
    chip.addEventListener("click", () => show(kind === k ? null : k));
    chips.append(chip);
  });

  async function show(k, center = null) {
    kind = k;
    chips.querySelectorAll(".nearby-chip").forEach((c) => c.setAttribute("aria-pressed", String(c.dataset.kind === k)));
    if (!k) { list.replaceChildren(); onResults?.([], null); return; }
    const mine = ++seq;
    list.replaceChildren(el("p", "meta", t("near.searching")), el("div", "skeleton skeleton-row"), el("div", "skeleton skeleton-row"));
    const here = center || await getCenter();
    if (mine !== seq) return;
    if (!here) { list.replaceChildren(el("p", "meta", t("near.needLocation"))); return; }
    let places;
    try {
      places = await overpassNearby(k, here);
    } catch (_) {
      try { places = (await getJSON(`/api/nearby/?${at(here)}&kind=${k}`, { timeout: 15000 })).places || []; } catch (__) { places = null; }
    }
    if (places === null) {
      if (mine === seq) list.replaceChildren(el("p", "meta", t("near.failed")));
      return;
    }
    if (mine !== seq) return;
    onResults?.(places.slice(0, SHOWN), k, here);
    if (!places.length) { list.replaceChildren(el("p", "meta", t("near.none"))); return; }
    const ul = el("ul", "nearby-results");
    places.slice(0, SHOWN).forEach((place) => {
      const li = el("li");
      const b = el("button", "nearby-item");
      b.type = "button";
      const words = el("span");
      words.append(el("strong", null, place.name), el("span", "meta", [place.label, walkText(place)].filter(Boolean).join(" · ")));
      // Only what OpenStreetMap lists: its own opening-hours text, never a guess or a rating.
      if (place.hours) words.append(el("span", "meta nearby-hours", t("near.hours", { hours: place.hours })));
      b.append(icon(KIND_ICONS[k] || "map-pin"), words, icon("footprints"));
      b.addEventListener("click", () => onPick({ lat: place.lat, lon: place.lon, name: place.name, label: place.label }));
      li.append(b);
      ul.append(li);
    });
    list.replaceChildren(ul, el("p", "meta nearby-source", t("near.source")));
  }

  box.append(chips, list);
  return { element: box, show };
}
