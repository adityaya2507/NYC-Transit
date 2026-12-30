// Personal data kept on this device: saved places (Home, Work, others), recent trips and
// which lines the rider uses most. Nothing here is sent to the server; signing in saves
// lines and stations to the account (favorites.js), and everything else stays local.
//
// A place is {id, name} for a station or {lat, lon, name} for an address/landmark.

const PLACES_KEY = "nyc-transit-places";
const RECENT_KEY = "nyc-transit-recent";
const LINES_KEY = "nyc-transit-line-use";
const PREFS_KEY = "nyc-transit-prefs";
export const MAX_RECENT = 12;
const MAX_OTHER_PLACES = 8;
export const PLACE_KINDS = ["home", "work", "college"];

function read(key, fallback) {
  try { return JSON.parse(localStorage.getItem(key)) ?? fallback; } catch (_) { return fallback; }
}
function write(key, value) {
  try { localStorage.setItem(key, JSON.stringify(value)); } catch (_) { /* private mode: just don't keep it */ }
  try { window.dispatchEvent(new CustomEvent("places-change", { detail: key })); } catch (_) {}
}

/** Keep only what a place needs (and nothing that identifies "my location"). */
export function cleanPlace(place) {
  if (!place || place.here || place.was_here_at) return null; // where the rider is, or was, isn't kept
  if (place.id) return { id: String(place.id), name: String(place.name || "") };
  const lat = Number(place.lat), lon = Number(place.lon);
  if (!Number.isFinite(lat) || !Number.isFinite(lon)) return null;
  return { lat: Math.round(lat * 1e5) / 1e5, lon: Math.round(lon * 1e5) / 1e5, name: String(place.name || "") };
}

export const samePlace = (a, b) => Boolean(a && b && (a.id ? a.id === b.id : !b.id && a.lat === b.lat && a.lon === b.lon));

// ---------- saved places ----------

export function getPlaces() {
  const data = read(PLACES_KEY, {});
  return { home: data.home || null, work: data.work || null, college: data.college || null, other: Array.isArray(data.other) ? data.other : [] };
}

export function setPlace(kind, place, label = "") {
  const data = getPlaces();
  const clean = cleanPlace(place);
  if (!clean) return data;
  if (PLACE_KINDS.includes(kind)) data[kind] = clean;
  else {
    data.other = [{ ...clean, label: String(label || clean.name).slice(0, 40) }, ...data.other.filter((p) => !samePlace(p, clean))]
      .slice(0, MAX_OTHER_PLACES);
  }
  write(PLACES_KEY, data);
  return data;
}

export function removePlace(kind, index = -1) {
  const data = getPlaces();
  if (PLACE_KINDS.includes(kind)) data[kind] = null;
  else if (index >= 0) data.other.splice(index, 1);
  write(PLACES_KEY, data);
  return data;
}

// ---------- recent trips ----------

export function recentTrips() {
  const list = read(RECENT_KEY, []);
  return Array.isArray(list) ? list.filter((r) => r && r.to) : [];
}

/** Remember a trip that was planned (most recent first, no duplicates). */
export function addRecentTrip(from, to, now = Date.now()) {
  const cleanTo = cleanPlace(to);
  if (!cleanTo) return recentTrips();
  const cleanFrom = cleanPlace(from); // null = "from my location"
  const list = recentTrips().filter((r) => !(samePlace(r.to, cleanTo) && (r.from ? samePlace(r.from, cleanFrom) : !cleanFrom)));
  const previous = recentTrips().find((r) => samePlace(r.to, cleanTo) && (r.from ? samePlace(r.from, cleanFrom) : !cleanFrom));
  list.unshift({ from: cleanFrom, to: cleanTo, at: now, count: (previous?.count || 0) + 1 });
  write(RECENT_KEY, list.slice(0, MAX_RECENT));
  return list;
}

export function clearHistory() {
  write(RECENT_KEY, []);
  write(LINES_KEY, {});
  try { localStorage.removeItem("nyc-transit-saved-plans"); } catch (_) {} // plans kept for offline use (trip.js)
}

// ---------- lines you use ----------

export function recordLines(routes, now = Date.now()) {
  const use = read(LINES_KEY, {});
  for (const route of new Set(routes)) {
    const entry = use[route] || { n: 0, last: 0 };
    use[route] = { n: entry.n + 1, last: now };
  }
  write(LINES_KEY, use);
}

/** The lines this rider rides most (most uses first, then most recent). */
export function frequentLines(count = 6) {
  const use = read(LINES_KEY, {});
  return Object.entries(use)
    .sort((a, b) => b[1].n - a[1].n || b[1].last - a[1].last)
    .slice(0, count)
    .map(([route, v]) => ({ route, uses: v.n, last: v.last }));
}

// ---------- preferences ----------

const DEFAULT_PREFS = { stepFree: false, tourist: false, quietStart: "", quietEnd: "" };
export function getPrefs() { return { ...DEFAULT_PREFS, ...read(PREFS_KEY, {}) }; }
export function setPrefs(changes) {
  const prefs = { ...getPrefs(), ...changes };
  write(PREFS_KEY, prefs);
  return prefs;
}

// ---------- links ----------

/** /plan/?... for a trip (from = null means "my location"). */
export function planUrl(from, to, extra = {}) {
  const params = new URLSearchParams();
  for (const [end, place] of [["from", from], ["to", to]]) {
    if (!place) continue;
    if (place.here) params.set(end, "here");
    else if (place.id) params.set(end, place.id);
    else if (Number.isFinite(Number(place.lat))) {
      params.set(`${end}_lat`, place.lat);
      params.set(`${end}_lon`, place.lon);
      params.set(`${end}_name`, place.name || "");
    }
  }
  if (!from) params.set("from", "here");
  for (const [k, v] of Object.entries(extra)) if (v) params.set(k, v);
  return `/plan/?${params}`;
}
