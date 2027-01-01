// One search box for trip ends, used by the homepage and the planner: type an address, a
// business, a park, a university, a landmark, a station or "40.69, -73.99" and pick from the
// suggestions, or just press Enter for the top one. You never have to know which station is
// near a place: the planner works that out.
//   /api/geocode/?q=           suggestions while typing (NYC GeoSearch + Photon, typo-tolerant)
//   /api/geocode/?q=&full=1    a fuller search when nothing matched (Nominatim; on Enter only)

import { bullet, el, icon } from "./components.js";
import { t } from "./i18n.js";
import { getPlaces } from "./places.js";
import "./i18n-nav.js";

const RECENT_KEY = "nyc-transit-recent-searches";
const MAX_RECENT = 8;
const DELAY_MS = 220;
const MIN_CHARS = 3; // matches the server's MIN_QUERY_CHARS: shorter text never leaves the device
const MAX_PLACES = 6;
const MAX_STATIONS = 3;
const SEARCH_TIMEOUT_MS = 9000;
const NYC = { south: 40.48, north: 40.93, west: -74.27, east: -73.68 };
const STATION_WORDS = /\b(station|stn|subway|stop)\b/i;

let uid = 0;
const PHOTON_URL = "https://photon.komoot.io/api/";
const PHOTON_TIMEOUT_MS = 2500;
const SAME_PLACE_M = 80;
const NEAR_PLACE_M = 1500; // "a business at a place" must be this close to the place

// A place the rider could actually pick: a name and a point. Anything else a
// provider (or a broken server response) sends is dropped, never rendered.
export function isPlace(p) {
  return !!p && typeof p.name === "string" && p.name.trim() !== ""
    && Number.isFinite(p.lat) && Number.isFinite(p.lon);
}

/**
 * The server search, keeping why it failed: {results, status, problem}. problem is "offline"
 * (this device has no connection), "slow" (the search services timed out) or "down" (they
 * answered with an error) — never confused with "no places match".
 */
export async function searchServer(url, timeout = SEARCH_TIMEOUT_MS) {
  const ctrl = typeof AbortController === "function" ? new AbortController() : null;
  const timer = setTimeout(() => ctrl?.abort(), timeout);
  try {
    const res = await fetch(url, ctrl ? { signal: ctrl.signal } : undefined);
    let data = null;
    try { data = await res.json(); } catch (_) {}
    // A 200 whose body is not the shape our server sends (garbage, null, no
    // results list) is a broken search, not "no places match": say "down" so
    // the browser Photon fallback runs instead of silently showing nothing.
    if (res.ok && (!data || typeof data !== "object" || Array.isArray(data) || !Array.isArray(data.results))) {
      return { results: [], status: "outage", problem: "down" };
    }
    const results = Array.isArray(data?.results) ? data.results.filter(isPlace) : [];
    if (res.ok) return { ...data, results };
    if (res.status === 429) return { results, status: "limited", problem: "limited" };
    return { results, status: data?.status || "outage", problem: data?.status === "timeout" ? "slow" : "down" };
  } catch (err) {
    if (typeof navigator !== "undefined" && navigator.onLine === false) return { results: [], status: "offline", problem: "offline" };
    return { results: [], status: "timeout", problem: err?.name === "AbortError" ? "slow" : "offline" };
  } finally { clearTimeout(timer); }
}

/**
 * Should the browser ask Photon itself? Only as a fallback: the server search failed, or it
 * reported Photon degraded (paused/timeout/error). A healthy server answer already includes
 * Photon's results, so a parallel browser request would be a duplicate (MU-03/BUG-08).
 * "limited" (our own 429) and "offline" are honoured, not routed around: a rate limit is a
 * signal to stop asking, and a device with no connection cannot reach Photon either.
 */
export function needsBrowserPhoton(data, full = false) {
  if (full) return false; // Enter/full search is Nominatim's, server-side only
  if (!data) return true;
  if (data.problem === "limited" || data.problem === "offline"
    || data.status === "limited" || data.status === "offline") return false;
  if (data.problem) return true; // down/slow: the server search failed, the browser may still reach Photon
  return Array.isArray(data.degraded) && data.degraded.includes("photon");
}

/**
 * Everything the search box does for one query: the server search (GeoSearch + Photon), with
 * Photon from the browser only as a fallback when the server's Photon is degraded; for
 * "business + place" text the business is also looked for near the place the server
 * found; then the two merged, best first. Returns {places, data} (data = the server's answer).
 * The search regression suite (e2e/search_suite.py) calls this too, so it measures the real thing.
 */
export async function searchPlaces(query, { area = null, full = false } = {}) {
  const text = String(query || "").trim().replace(/\s+/g, " ");
  // Shorter than the server's minimum: no request leaves the device at all, on Enter as
  // well as while typing. Local station matches are the caller's and still apply.
  if (text.length < MIN_CHARS) return { places: [], data: { results: [], status: "too_short" } };
  const url = `/api/geocode/?q=${encodeURIComponent(text)}${full ? "&full=1" : ""}${area ? `&near=${area.lat},${area.lon}` : ""}`;
  let data = await searchServer(url);
  // The server already asks Photon (MU-03/BUG-08): asking again from the browser on every
  // keystroke doubled the load on a fair-use service. The browser asks only when the server
  // says its Photon was degraded, or the server search itself failed — the cases where the
  // browser's own request can still find the place (cloud hosts are sometimes refused).
  let places = [];
  if (data.split && !(typeof data.split.name === "string" && Number.isFinite(data.split.lat) && Number.isFinite(data.split.lon))) {
    data = { ...data, split: null }; // malformed split hint: ignore it, keep the normal fallback rules
  }
  if (data.split) {
    // "Shake Shack Madison Square Park": the server found the place; look for the business
    // near it. That targeted lookup is the one browser Photon call — the general fallback
    // above would only duplicate it and its results would be discarded anyway.
    const spot = { lat: data.split.lat, lon: data.split.lon };
    const near = (await photonSearch(data.split.name, spot).catch(() => []))
      .filter((p) => metres(spot, p) <= NEAR_PLACE_M && squash(p.name).includes(squash(data.split.name).slice(0, 6)))
      .sort((a, b) => metres(spot, a) - metres(spot, b))
      .map((p) => ({ ...p, near: data.split.place }));
    data = { ...data, results: [...near, ...(data.results || [])] };
  } else if (needsBrowserPhoton(data, full)) {
    const browser = await photonSearchResult(text, area).catch(() => ({ places: [], ok: false }));
    places = browser.places;
    if (browser.ok && Array.isArray(data.degraded)) {
      // Photon has answered after all, from the browser: the remaining
      // degraded providers (if any) are the only partial coverage left.
      data = { ...data, degraded: data.degraded.filter((d) => d !== "photon") };
    }
  }
  const serverKnows = !!data.corrected || (data.results || []).some((p) => p.near || p.matched);
  const merged = mergePlaces(data.results, places || [], text, serverKnows);
  if (area && !serverKnows) merged.sort((a, b) => rankFor(a, text) - rankFor(b, text) || metres(area, a) - metres(area, b));
  return { places: merged, data };
}

/** 0 the name starts with what was typed, 1 has every word, 2 otherwise. */
function rankFor(place, query) {
  const name = squash(place.name), q = squash(query);
  if (/^\d/.test(query)) return 0; // addresses: keep the server's order
  if (name.startsWith(q)) return 0;
  const words = (query.toLowerCase().match(/[a-z0-9]+/g) || []);
  return words.every((w) => name.includes(w)) ? 1 : 2;
}

/** Photon (OpenStreetMap) suggestions, straight from the browser; [] on any trouble. */
export async function photonSearch(query, near = null) {
  return (await photonSearchResult(query, near)).places;
}

/**
 * As photonSearch, but says whether Photon actually answered. An answered
 * request (even with no matches) means the provider the server reported
 * degraded has now been heard from, so the search is no longer partial
 * (Account 3 QA, 31 Dec: a correct server result plus a working browser
 * Photon must not block Enter or claim "No match").
 */
export async function photonSearchResult(query, near = null) {
  const params = new URLSearchParams({ q: query, limit: "8", bbox: `${NYC.west},${NYC.south},${NYC.east},${NYC.north}`,
    lat: String(near?.lat ?? 40.73), lon: String(near?.lon ?? -73.95), ...(near ? { location_bias_scale: "0.3" } : {}) });
  const ctrl = typeof AbortController === "function" ? new AbortController() : null;
  const timer = setTimeout(() => ctrl?.abort(), PHOTON_TIMEOUT_MS);
  try {
    const res = await fetch(`${PHOTON_URL}?${params}`, { signal: ctrl?.signal, credentials: "omit", referrerPolicy: "no-referrer" });
    if (!res.ok) return { places: [], ok: false };
    const payload = await res.json();
    // A 200 whose body is not a Photon answer (features missing/not an array, or
    // every feature malformed) has not heard from Photon: it must not clear the
    // degraded warning. A valid empty array, and valid features that geography
    // then filters out, are real answers and do clear it (Codex delta review,
    // 1 Jan, on the Account 3 browser-Photon fix).
    if (!isPhotonAnswer(payload)) return { places: [], ok: false };
    return { places: simplifyPhoton(payload), ok: true };
  } catch (_) { return { places: [], ok: false }; } finally { clearTimeout(timer); }
}

function isPhotonAnswer(payload) {
  if (!payload || typeof payload !== "object" || !Array.isArray(payload.features)) return false;
  return payload.features.length === 0 || payload.features.some(isPhotonFeature);
}

function isPhotonFeature(f) {
  if (!f || typeof f !== "object") return false;
  const coords = f.geometry?.coordinates;
  return Array.isArray(coords) && Number.isFinite(coords[0]) && Number.isFinite(coords[1])
    && !!f.properties && typeof f.properties === "object";
}

export function simplifyPhoton(payload) {
  const out = [];
  const features = Array.isArray(payload?.features) ? payload.features : [];
  for (const f of features) {
    if (!f || typeof f !== "object") continue;
    const [lon, lat] = Array.isArray(f.geometry?.coordinates) ? f.geometry.coordinates : [];
    if (!(lat >= NYC.south && lat <= NYC.north && lon >= NYC.west && lon <= NYC.east)) continue;
    const p = (f.properties && typeof f.properties === "object") ? f.properties : {};
    if (p.state && p.state !== "New York") continue; // the box around NYC takes in parts of New Jersey
    const street = [p.housenumber, p.street].filter((v) => typeof v === "string" && v).join(" ");
    const name = (typeof p.name === "string" && p.name) || street;
    if (!name) continue;
    const area = p.district || p.locality || p.city || "";
    out.push({ name, label: [street !== name ? street : "", area].filter(Boolean).join(", "), lat, lon, kind: p.osm_value || "place",
      category: categoryOf(p.osm_key, p.osm_value, p.type) });
  }
  return out;
}

// OpenStreetMap tags -> the categories shown under a suggestion (same table as the server's).
const CATEGORY_BY_VALUE = {
  restaurant: "restaurant", fast_food: "restaurant", food_court: "restaurant", cafe: "cafe", bar: "bar", pub: "bar",
  university: "university", college: "university", school: "school", hospital: "hospital", clinic: "hospital",
  pharmacy: "pharmacy", museum: "museum", gallery: "museum", arts_centre: "museum", theatre: "theatre", cinema: "cinema",
  park: "park", garden: "park", playground: "park", nature_reserve: "park", zoo: "attraction", attraction: "attraction",
  viewpoint: "attraction", monument: "attraction", memorial: "attraction", hotel: "hotel", hostel: "hotel",
  library: "library", place_of_worship: "worship", stadium: "stadium", sports_centre: "stadium",
  supermarket: "shop", convenience: "shop", mall: "shop", department_store: "shop", clothes: "shop", bakery: "shop",
  bank: "bank", station: "station", subway_entrance: "station", bus_station: "station", ferry_terminal: "station",
  aerodrome: "airport", terminal: "airport", townhall: "government", courthouse: "government", post_office: "government",
};
export function categoryOf(key, value, type) {
  if (CATEGORY_BY_VALUE[value]) return CATEGORY_BY_VALUE[value];
  if (key === "shop") return "shop";
  if (key === "place" || key === "boundary" || ["city", "district", "locality"].includes(type)) return "area";
  if (key === "highway" || type === "street") return "street";
  if (type === "house") return "address";
  return "place";
}

/** "Restaurant · 1 Bedford Avenue, Williamsburg · 0.3 km" (only the parts we know). */
export function placeDetail(place, near = null) {
  const parts = [];
  const category = place.category && !["place", "address"].includes(place.category) ? t(`search.kind.${place.category}`) : "";
  if (category && !category.startsWith("search.kind.")) parts.push(category);
  if (place.near) parts.push(t("search.near", { place: place.near }));
  if (place.label) parts.push(place.label);
  const km = Number.isFinite(place.km) ? place.km : near ? metres(near, place) / 1000 : null;
  if (km != null) parts.push(km < 1 ? `${Math.max(50, Math.round(km * 20) * 50)} m` : `${km.toFixed(km < 10 ? 1 : 0)} km`);
  if (place.station?.name) parts.push(t("search.station.near", { name: place.station.name, dist: place.station.m < 1000 ? `${Math.max(50, Math.round(place.station.m / 50) * 50)} m` : `${(place.station.m / 1000).toFixed(1)} km` }));
  return parts.join(" · ");
}

const metres = (a, b) => {
  const k = Math.PI / 180;
  return 6371000 * Math.hypot((b.lat - a.lat) * k, (b.lon - a.lon) * k * Math.cos(a.lat * k));
};
const squash = (s) => (s || "").toLowerCase().replace(/[^a-z0-9]/g, "");

/** City answers first for addresses; OpenStreetMap places added unless they're the same place again. */
export function mergePlaces(nyc, osm, query = "", serverFirst = false) {
  const keep = serverFirst || /^\d/.test(query); // an address, or the server matched a known name/alias
  const cleanNyc = (nyc || []).filter(isPlace), cleanOsm = (osm || []).filter(isPlace);
  const first = keep ? cleanNyc : [...cleanNyc.filter((p) => squash(p.name).startsWith(squash(query))), ...cleanOsm];
  const rest = keep ? cleanOsm : cleanNyc.filter((p) => !squash(p.name).startsWith(squash(query)));
  const merged = [];
  for (const p of [...first, ...rest].filter(isPlace)) {
    const k = squash(p.name);
    if (merged.some((m) => metres(m, p) < SAME_PLACE_M && (squash(m.name).includes(k.slice(0, 6)) || k.includes(squash(m.name).slice(0, 6))))) continue;
    merged.push(p);
  }
  return merged;
}

// ---------- recent searches (this device only) ----------

export function recentSearches() {
  try { return JSON.parse(localStorage.getItem(RECENT_KEY) || "[]").filter((p) => p && p.name); } catch (_) { return []; }
}

export function rememberSearch(place) {
  if (!place || place.here) return;
  const clean = place.id ? { id: place.id, name: place.name } : { name: place.name, label: place.label || "", lat: place.lat, lon: place.lon };
  const same = (p) => (clean.id ? p.id === clean.id : !p.id && Math.abs(p.lat - clean.lat) < 1e-5 && Math.abs(p.lon - clean.lon) < 1e-5);
  const list = [clean, ...recentSearches().filter((p) => !same(p))].slice(0, MAX_RECENT);
  try { localStorage.setItem(RECENT_KEY, JSON.stringify(list)); } catch (_) {}
}

export function clearRecentSearches() { try { localStorage.removeItem(RECENT_KEY); } catch (_) {} }

/** "40.6979, -73.9933" (or with a space instead of the comma) -> a point inside NYC, else null. */
export function parseCoordinates(text) {
  const m = /^\s*(-?\d{1,2}\.\d+)\s*[, ]\s*(-?\d{1,3}\.\d+)\s*$/.exec(text || "");
  if (!m) return null;
  const lat = Number(m[1]), lon = Number(m[2]);
  if (lat < NYC.south || lat > NYC.north || lon < NYC.west || lon > NYC.east) return null;
  return { lat, lon, name: `${lat.toFixed(5)}, ${lon.toFixed(5)}` };
}

const normal = (s) => s.toLocaleLowerCase().replace(/[^\p{L}\p{N}]+/gu, " ").trim();

/** Stations whose name matches every word typed (so "clark st station" finds Clark St). */
export function matchStations(stations, query) {
  const words = normal(query.replace(STATION_WORDS, " ")).split(" ").filter(Boolean)
    .map((w) => ({ street: "st", avenue: "av", ave: "av", square: "sq", saint: "st" }[w] || w));
  if (!words.length) return [];
  return stations
    .map((s) => ({ s, name: normal(s.name) }))
    .filter(({ name }) => words.every((w) => name.split(" ").some((part) => part.startsWith(w))))
    .sort((a, b) => Number(!a.name.startsWith(words[0])) - Number(!b.name.startsWith(words[0])) || a.name.length - b.name.length)
    .map(({ s }) => s);
}

/**
 * A one-line box can't show "NYU Tandon School of Engineering" on a phone. While the box isn't
 * being edited, a wrapped copy of the text is shown in its place (the field grows to two lines);
 * while typing, it's the normal input. Works however the value is set (typed, picked, or set by
 * other code), since the value setter is watched.
 */
export function showFullText(input) {
  if (!input?.parentNode || typeof document === "undefined" || input.closest?.(".field-wrap")) return () => {};
  const wrap = el("span", "field-wrap");
  const full = el("span", "field-full");
  full.setAttribute("aria-hidden", "true");
  input.parentNode.insertBefore(wrap, input);
  wrap.append(input, full);
  const sync = () => {
    full.textContent = input.value;
    const style = getComputedStyle(input);
    full.style.padding = style.padding;
    full.style.font = style.font;
    wrap.classList.remove("is-long");
    wrap.classList.toggle("is-long", input.value.length > 0 && input.scrollWidth > input.clientWidth + 1);
  };
  const proto = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value");
  try {
    Object.defineProperty(input, "value", {
      configurable: true,
      get() { return proto.get.call(this); },
      set(v) { proto.set.call(this, v); queueMicrotask(sync); },
    });
  } catch (_) {}
  input.addEventListener("input", sync);
  input.addEventListener("blur", sync);
  if (typeof ResizeObserver === "function") new ResizeObserver(() => { if (document.activeElement !== input) sync(); }).observe(wrap);
  sync();
  return sync;
}

/**
 * Turn an input into a place search box.
 * opts: {input, results, stations: () => [...], allowHere, onPick(place), onHere(), onClear()}
 * Returns {pickTop(): Promise<boolean>, close(), refresh()}.
 */
export function attachPlaceSearch({ input, results, stations = () => [], allowHere = false, near = () => null, onPick, onHere, onClear, onEnter }) {
  const listId = `place-list-${(uid += 1)}`;
  input.setAttribute("role", "combobox");
  input.setAttribute("aria-autocomplete", "list");
  input.setAttribute("aria-expanded", "false");
  input.setAttribute("aria-controls", listId);
  input.setAttribute("autocomplete", "off");
  input.setAttribute("autocapitalize", "off");
  input.setAttribute("spellcheck", "false");
  results.id = results.id || listId;
  const syncFull = showFullText(input);
  let items = []; // [{place, kind}] in display order
  let active = -1;
  let timer = null;
  let pending = null; // the newest geocode request: {query, promise}
  let seq = 0;
  let lastCorrected = "";
  let lastProblem = ""; // "", "offline", "down", "partial", "slow"
  let lastQuery = ""; // query the current items were rendered for
  let picking = false; // a pickTop() is already in flight

  const setOpen = (open) => input.setAttribute("aria-expanded", String(open));

  function option(label, sub, iconName, lines, place, kind) {
    const b = el("button", `station-result place-option ${kind}`);
    b.type = "button";
    b.id = `${listId}-${items.length}`;
    b.setAttribute("role", "option");
    b.tabIndex = -1;
    b.append(icon(iconName));
    const text = el("span");
    text.append(el("strong", null, label));
    if (sub) text.append(el("span", "meta", sub));
    b.append(text);
    if (lines?.length) {
      const box = el("span", "station-lines");
      lines.forEach((r) => box.append(bullet(r)));
      b.append(box);
    }
    b.addEventListener("mousedown", (e) => e.preventDefault()); // keep focus in the input
    b.addEventListener("click", () => choose(items.findIndex((i) => i.button === b)));
    items.push({ place, kind, button: b });
    return b;
  }

  function choose(index) {
    const item = items[index];
    if (!item) return false;
    close();
    if (item.kind === "here") { onHere?.(); return true; }
    if (item.kind === "clear") { clearRecentSearches(); render(); input.focus(); return true; }
    setValue(item.place);
    rememberSearch(item.place);
    onPick(item.place);
    return true;
  }

  /** A long name shows from its start (not its end), with the whole name and address on hover. */
  function setValue(place) {
    input.value = place.name;
    input.title = [place.name, place.label].filter(Boolean).join(", ");
    try { input.setSelectionRange(0, 0); } catch (_) {}
    input.scrollLeft = 0;
    syncFull();
  }

  function highlight(i) {
    items.forEach((item, n) => item.button.setAttribute("aria-selected", String(n === i)));
    active = i;
    if (i >= 0 && items[i]) {
      input.setAttribute("aria-activedescendant", items[i].button.id);
      items[i].button.scrollIntoView({ block: "nearest" });
    } else input.removeAttribute("aria-activedescendant");
  }

  function close() {
    clearTimeout(timer); // Escape/blur must not be undone by a pending debounce
    seq += 1; // and an in-flight answer must not reopen the list
    results.replaceChildren();
    items = [];
    active = -1;
    setOpen(false);
    input.removeAttribute("aria-activedescendant");
  }

  function show(nodes) {
    results.setAttribute("role", "listbox");
    results.replaceChildren(...nodes);
    setOpen(nodes.length > 0);
    highlight(-1);
  }

  // Empty box: your location, home/work, recent searches.
  function renderStart() {
    items = [];
    const nodes = [];
    if (allowHere) nodes.push(option(t("trip.myLocation"), t("nav.hereHint"), "navigation", null, null, "here"));
    const saved = getPlaces();
    if (saved.home) nodes.push(option(t("places.home"), saved.home.name, "house", null, saved.home, "saved"));
    if (saved.work) nodes.push(option(t("places.work"), saved.work.name, "briefcase", null, saved.work, "saved"));
    const recent = recentSearches();
    if (recent.length) {
      nodes.push(el("p", "result-group", t("search.recent")));
      recent.forEach((p) => nodes.push(option(p.name, p.label || (p.id ? t("search.station") : ""), "history", null, p, "recent")));
      nodes.push(option(t("search.clearRecent"), "", "x", null, null, "clear"));
    }
    show(document.activeElement === input ? nodes : []);
  }

  function stationOptions(query) {
    return matchStations(stations(), query).slice(0, MAX_STATIONS)
      .map((s) => option(s.name, t("search.station"), "train-front", s.lines, { id: s.id, name: s.name }, "station"));
  }

  function renderResults(query, places, loading) {
    // Keep the rider's highlight across the async re-render of the same query:
    // resetting it would make Enter pick a different place than the one lit up.
    // Match by kind plus stable identity (id when present, else name within the
    // same kind), never by name alone: a same-named geocoder place displayed
    // before a lit station (e.g. "Clark St") must not steal its highlight.
    const lit = query === lastQuery && active >= 0 ? items[active] : null;
    const keep = lit ? { kind: lit.kind, id: lit.place?.id ?? null, name: lit.place?.name ?? null } : null;
    lastQuery = query;
    items = [];
    const nodes = [];
    const point = parseCoordinates(query);
    if (point) nodes.push(option(point.name, t("search.coordinates"), "locate-fixed", null, point, "place"));
    if (allowHere && /^(my|cur|here)/i.test(query)) nodes.push(option(t("trip.myLocation"), t("nav.hereHint"), "navigation", null, null, "here"));
    const stationFirst = STATION_WORDS.test(query);
    const stationNodes = stationOptions(query);
    const area = nearPoint();
    const placeNodes = (places || []).filter(isPlace).slice(0, MAX_PLACES).map((p) => option(p.name, placeDetail(p, area), "map-pin", null,
      { name: p.name, label: p.label, lat: p.lat, lon: p.lon }, "place"));
    if (stationFirst) nodes.push(...stationNodes);
    if (placeNodes.length && lastCorrected && !loading) nodes.push(el("p", "result-group search-corrected", t("search.corrected", { text: lastCorrected })));
    nodes.push(...placeNodes);
    if (loading) nodes.push(el("p", "meta place-loading", t("search.searching")));
    if (!stationFirst) nodes.push(...stationNodes);
    if (!loading && lastProblem) {
      const key = lastProblem === "partial" && placeNodes.length
        ? "search.problem.partialResults" : `search.problem.${lastProblem}`;
      const note = el("p", `meta place-problem is-${lastProblem}`, t(key));
      note.setAttribute("role", "status");
      nodes.push(note);
    } else if (!loading && !nodes.length) nodes.push(el("p", "meta", t("trip.noPlaces")));
    // Arrow-key order must follow what is on screen. Options are created
    // station-first but may be displayed after the places (or before them).
    const order = new Map(nodes.map((n, i) => [n, i]));
    items.sort((a, b) => order.get(a.button) - order.get(b.button));
    items.forEach((item, i) => { item.button.id = `${listId}-${i}`; });
    show(nodes);
    if (nodes.length && !loading) {
      const kept = keep ? items.findIndex((i) => i.kind === keep.kind
        && (keep.id != null ? i.place?.id === keep.id : keep.name != null && i.place?.name === keep.name)) : -1;
      // Degraded answers (a provider down/slow, or only some providers answering)
      // may be missing the right place, so the top hit is not lit up for Enter:
      // the rider chooses explicitly with the arrow keys or a tap. A highlight
      // the rider already set themselves is kept.
      const degraded = ["partial", "down", "slow"].includes(lastProblem);
      highlight(kept >= 0 ? kept : degraded ? -1 : items.findIndex((i) => i.kind !== "here" && i.kind !== "clear"));
    }
  }

  /** The area to rank a chain's branches by, rounded to about 100 m: never the rider’s exact spot. */
  function nearPoint() {
    const p = near?.();
    if (!p || !Number.isFinite(p.lat) || !Number.isFinite(p.lon)) return null;
    if (p.lat < NYC.south || p.lat > NYC.north || p.lon < NYC.west || p.lon > NYC.east) return null;
    return { lat: Math.round(p.lat * 1000) / 1000, lon: Math.round(p.lon * 1000) / 1000 };
  }

  function geocode(query, full = false) {
    const area = nearPoint();
    const promise = searchPlaces(query, { area, full }).then(({ places, data }) => {
      if (!full) lastCorrected = data.corrected || "";
      // Report the problem even when fallback places exist: the list may be
      // incomplete, so the note shows and Enter must not auto-pick the top hit.
      lastProblem = data.problem || ((Array.isArray(data.degraded) && data.degraded.length)
        || (data.status === "no_match_partial" && !places.length) ? "partial" : "");
      return places;
    });
    if (!full) pending = { query, promise };
    return promise;
  }

  function render() {
    const query = input.value.trim();
    lastProblem = ""; // the previous query's outage must not label this one
    clearTimeout(timer);
    if (!query) { pending = null; renderStart(); return; }
    renderResults(query, [], query.length >= MIN_CHARS && !parseCoordinates(query));
    if (query.length < MIN_CHARS || parseCoordinates(query)) return;
    const mine = ++seq;
    timer = setTimeout(async () => {
      const places = await geocode(query);
      if (mine === seq && input.value.trim() === query && document.activeElement === input) renderResults(query, places, false);
    }, DELAY_MS);
  }

  /** Enter: the highlighted suggestion, else the best match (waiting for it), else a fuller search. */
  async function pickTop() {
    if (picking) return false; // double Enter must not pick (or search) twice
    picking = true;
    try { return await pickTopOnce(); } finally { picking = false; }
  }

  async function pickTopOnce() {
    if (active >= 0 && items[active] && items[active].kind !== "clear") return choose(active);
    const query = input.value.trim();
    if (!query) return false;
    const point = parseCoordinates(query);
    if (point) { input.value = point.name; onPick(point); return true; }
    clearTimeout(timer);
    // Under MIN_CHARS nothing is sent anywhere (typing guard or not); a local station
    // match can still be picked below.
    let places = query.length < MIN_CHARS ? []
      : pending?.query === query ? await pending.promise : await geocode(query);
    const stationFirst = STATION_WORDS.test(query);
    const stationsFound = matchStations(stations(), query);
    if (stationFirst && stationsFound.length) places = [];
    if (!places.length && !stationsFound.length && query.length >= MIN_CHARS) places = await geocode(query, true);
    places = (places || []).filter(isPlace);
    if (places.length && ["partial", "down", "slow"].includes(lastProblem)) {
      // Degraded search: show what was found with its warning, but Enter alone
      // does not pick the top hit — it may not be the place that was meant.
      // Arrow keys / tap still choose explicitly (choose() above).
      if (input.value.trim() === query) renderResults(query, places, false);
      return false;
    }
    const pick = places[0] ? { name: places[0].name, label: places[0].label, lat: places[0].lat, lon: places[0].lon }
      : stationsFound[0] ? { id: stationsFound[0].id, name: stationsFound[0].name } : null;
    if (input.value.trim() !== query) return false;
    if (!pick) { renderResults(query, [], false); return false; }
    close();
    setValue(pick);
    rememberSearch(pick);
    onPick(pick);
    return true;
  }

  input.addEventListener("input", (e) => { if (e.isComposing) return; onClear?.(); render(); });
  input.addEventListener("compositionend", () => { onClear?.(); render(); });
  input.addEventListener("focus", () => { if (!input.value.trim()) renderStart(); else render(); });
  input.addEventListener("blur", () => setTimeout(() => { if (document.activeElement !== input) { close(); input.scrollLeft = 0; } }, 150));
  input.addEventListener("keydown", (e) => {
    if (e.isComposing || e.keyCode === 229) return; // Enter/arrows confirm composed text, not a suggestion (229: WebKit IME, isComposing unset)
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      if (!items.length) render();
      e.preventDefault();
      const step = e.key === "ArrowDown" ? 1 : -1;
      highlight(items.length ? (active + step + items.length) % items.length : -1);
    } else if (e.key === "Enter") {
      e.preventDefault();
      if (active < 0 && onEnter?.(input.value.trim())) return; // the page took the text (e.g. a request in words)
      pickTop();
    } else if (e.key === "Escape") close();
  });
  return { pickTop, close, refresh: render };
}
