// Service worker: shows alerts about saved lines, even when the site isn't open.
// Served from /sw.js (see views.service_worker) so it covers the whole site.

const DEFAULT_URL = "/lines/"; // alerts are about lines, so they open the status page
const ICON = "/static/myapp/icons/icon-192.png";
const BADGE = "/static/myapp/icons/badge-96.png";

// ---------- offline: keep the app and the map data so they open without a connection ----------
// Street-map tiles the rider has already looked at are kept too (see TILE_CACHE): never fetched ahead.
// Live things (train times, alerts, trips) always come from the network; if it's down we show
// the last copy we have and the page says how old it is. Nothing cached is shown as live.

const CACHE = "nyc-transit-v22"; // bump to drop old copies after a big change
// sw.test.mjs checks that every module these pages import is in this list.
const PRECACHE = [
  "/", "/plan/", "/map/", "/lines/", "/stops/", "/stations/", "/profile/",
  "/api/map/", "/api/stations/",
  "/static/myapp/site.css", "/static/myapp/active-nav.css", "/static/myapp/home.css", "/static/myapp/profile.css", "/static/myapp/pwa.css", "/static/myapp/errors.js", "/static/myapp/map.js", "/static/myapp/sheet-logic.js", "/static/myapp/trip.js", "/static/myapp/components.js",
  "/static/myapp/i18n.js", "/static/myapp/shell.js", "/static/myapp/geo.js", "/static/myapp/stations.js",
  "/static/myapp/a11y.js", "/static/myapp/net.js", "/static/myapp/live-trains.js",
  "/static/myapp/map-layers.js", "/static/myapp/journey.js",
  "/static/myapp/home.js", "/static/myapp/profile.js", "/static/myapp/places.js", "/static/myapp/brand/logo-mark.svg",
  "/static/myapp/stations.css", "/static/myapp/stations-page.js",
  "/static/myapp/lines.css", "/static/myapp/lines.js", "/static/myapp/lines-common.js", "/static/myapp/i18n-lines.js",
  "/static/myapp/charts.js", "/static/myapp/favorites.js", "/static/myapp/auth.js", "/static/myapp/push.js", "/lines/planned/",
  "/static/myapp/vendor/leaflet/leaflet.js", "/static/myapp/vendor/leaflet/leaflet.css",
  "/static/myapp/walk.js", "/static/myapp/i18n-nav.js", "/static/myapp/nav.css",
  "/static/myapp/nav-core.js", "/static/myapp/nav-live.js", "/static/myapp/voice.js", "/static/myapp/nearby.js", "/static/myapp/place-search.js",
  "/static/myapp/nav-settings.js", "/static/myapp/stops.js", "/static/myapp/planned.js", "/static/myapp/assistant.js", "/static/myapp/feedback.js",
];
// Data that changes rarely: show the cached copy at once, refresh it in the background.
const STALE_OK = [/^\/api\/map\/$/, /^\/api\/line\//, /^\/api\/exits\//];
// Network first, the last copy only when offline. Code is here too: the JS files import each
// other, so serving an old copy of one next to a new copy of another could break the page.
const FRESH_FIRST = [/^\/static\//, /^\/api\/status\/$/, /^\/api\/alerts\//, /^\/api\/elevators\//, /^\/api\/stations\/$/,
  /^\/api\/reliability\//, /^\/api\/planned\//, /^\/api\/lines\//];
// On a very slow connection, give the network this long before showing the saved copy.
const SLOW_NETWORK_MS = 8000;
const SERVER_ERROR = 500;

// Street-map tiles (IN-14 offline stage 1). OpenStreetMap's tile policy forbids downloading tiles ahead
// for offline use, so only tiles the map has just shown are kept, from the same download (no extra
// request). Online the map always uses the network (and the browser's own cache, by OSM's headers);
// a kept tile is shown only when the network fails, and only for TILE_MAX_AGE_MS.
const TILE_CACHE = "nyc-tiles-v1";
const TILE_HOSTS = ["tile.openstreetmap.org"];
const TILE_PATH = /^\/\d{1,2}\/\d+\/\d+\.png$/;
const TILE_LIMIT = 600; // about 10-15 MB: a few neighbourhoods at street zoom
const TILE_TRIM_EVERY = 20; // check the limit every this many kept tiles
const TILE_MAX_AGE_MS = 7 * 24 * 60 * 60 * 1000;
const KEPT_AT = "X-Kept-At";
let tilesKeptSinceTrim = 0;

const isTile = (url) => TILE_HOSTS.includes(url.hostname) && TILE_PATH.test(url.pathname);

/** Can this answer be kept? Only complete same-site 200s that didn't come through a redirect:
 * Safari refuses to show a page the worker answers with a redirected response. */
function keepable(response) {
  return !!response && response.ok && response.status === 200 && !response.redirected && response.type !== "opaque";
}

/** Pages are kept under their path alone: /plan/?from=…&to=… would otherwise add a copy per trip. */
function cacheKey(request) {
  if (request.mode !== "navigate") return request;
  const url = new URL(request.url);
  return url.origin + url.pathname;
}

/** Fill the offline copy one URL at a time. cache.addAll gives up on the first failure (a cold
 * start timing out, one missing file), which used to leave nothing cached at all. */
async function precache() {
  const cache = await caches.open(CACHE);
  const results = await Promise.allSettled(PRECACHE.map(async (url) => {
    const response = await fetch(url, { cache: "no-cache" });
    if (!keepable(response)) throw new Error(`${url}: ${response.status}`);
    await cache.put(url, response);
  }));
  return results.filter((r) => r.status === "rejected").length; // missed now, picked up when visited
}

self.addEventListener("install", (event) => {
  event.waitUntil(precache().catch(() => 0).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil((async () => {
    const keep = [CACHE, TILE_CACHE];
    for (const key of await caches.keys()) if (!keep.includes(key)) await caches.delete(key);
    // Drop page copies kept with their query string by earlier versions (one per planned trip).
    const cache = await caches.open(CACHE);
    for (const request of await cache.keys()) {
      const url = new URL(request.url);
      if (url.search && !url.pathname.startsWith("/api/") && !url.pathname.startsWith("/static/")) await cache.delete(request);
    }
    await self.clients.claim();
  })());
});

async function staleWhileRevalidate(request) {
  const cache = await caches.open(CACHE);
  const cached = await cache.match(request);
  const network = fetch(request).then((response) => {
    if (keepable(response)) cache.put(request, response.clone());
    return response;
  }).catch(() => cached || Response.error());
  return cached || network;
}

/** A saved copy, marked so the page can say it isn't live (shell.getJSON reads the header). */
function fromCache(response) {
  const headers = new Headers(response.headers);
  headers.set("X-From-Cache", "1");
  return new Response(response.body, { status: response.status, statusText: response.statusText, headers });
}

async function networkFirst(request) {
  const cache = await caches.open(CACHE);
  const key = cacheKey(request);
  const cached = await cache.match(key, { ignoreSearch: request.mode === "navigate" });
  const network = fetch(request).then((response) => {
    if (keepable(response)) cache.put(key, response.clone());
    // A server error (a deploy or a cold start on the free plan answers 502/503) with a copy in
    // hand: show the copy, marked as not live, rather than an error page.
    if (response.status >= SERVER_ERROR && cached) return fromCache(cached.clone());
    return response;
  });
  try {
    network.catch(() => {}); // a late failure after we've answered from the cache is fine
    if (!cached) return await network;
    // With a copy in hand, don't leave the rider waiting on a crawling connection.
    let timer;
    const slow = new Promise((resolve) => { timer = setTimeout(() => resolve(null), SLOW_NETWORK_MS); });
    const response = await Promise.race([network, slow]);
    clearTimeout(timer);
    return response || fromCache(cached);
  } catch (err) {
    if (cached) return fromCache(cached);
    if (request.mode === "navigate") return (await cache.match("/")) || (await cache.match("/map/")) || Response.error();
    throw err;
  }
}

/** Drop the oldest kept tiles beyond TILE_LIMIT (Cache Storage lists keys oldest first). */
async function trimTiles(cache) {
  const keys = await cache.keys();
  for (const key of keys.slice(0, Math.max(0, keys.length - TILE_LIMIT))) await cache.delete(key);
}

async function keepTile(cache, url, response) {
  // Only readable (CORS) answers: an opaque one can't be checked, and Chrome counts each as ~7 MB of quota.
  if (!response.ok || response.type === "opaque") return;
  const headers = new Headers(response.headers);
  headers.set(KEPT_AT, String(Date.now()));
  await cache.delete(url); // so a tile seen again counts as the newest
  await cache.put(url, new Response(await response.blob(), { status: response.status, headers }));
  tilesKeptSinceTrim += 1;
  if (tilesKeptSinceTrim >= TILE_TRIM_EVERY) {
    tilesKeptSinceTrim = 0;
    await trimTiles(cache);
  }
}

async function keptTile(cache, url) {
  const kept = await cache.match(url);
  if (!kept) return null;
  if (Date.now() - Number(kept.headers.get(KEPT_AT) || 0) > TILE_MAX_AGE_MS) {
    await cache.delete(url);
    return null;
  }
  return kept;
}

async function tile(request) {
  const cache = await caches.open(TILE_CACHE);
  let response = null;
  try {
    // Asked for with CORS so the copy is readable; OSM's tile servers allow it.
    response = await fetch(request.url, { mode: "cors", credentials: "omit" });
  } catch (_) {
    try { response = await fetch(request); } catch (_) { response = null; } // the map's own request
  }
  if (response && response.ok) {
    if (response.type !== "opaque") keepTile(cache, request.url, response.clone()).catch(() => {}); // full disk: not kept
    return response;
  }
  return (await keptTile(cache, request.url)) || response || Response.error();
}

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (isTile(url)) { event.respondWith(tile(request)); return; }
  if (url.origin !== self.location.origin) return;
  if (request.mode === "navigate") { event.respondWith(networkFirst(request)); return; }
  if (STALE_OK.some((re) => re.test(url.pathname))) { event.respondWith(staleWhileRevalidate(request)); return; }
  if (FRESH_FIRST.some((re) => re.test(url.pathname))) { event.respondWith(networkFirst(request)); }
  // Everything else (trips, train times, sign-in) goes straight to the network.
});

self.addEventListener("push", (event) => {
  let message = {};
  try { message = event.data ? event.data.json() : {}; } catch (_) { message = { body: event.data && event.data.text() }; }
  event.waitUntil(self.registration.showNotification(message.title || "NYC Transit Hub", {
    body: message.body || "",
    icon: ICON,
    badge: BADGE,
    tag: message.tag || "nyc-transit",
    renotify: true,
    data: { url: message.url || DEFAULT_URL },
  }));
});

// Tapping the alert opens (or focuses) the site on that line.
self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const url = new URL(event.notification.data?.url || DEFAULT_URL, self.location.origin).href;
  event.waitUntil((async () => {
    const tabs = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
    const open = tabs.find((tab) => new URL(tab.url).origin === self.location.origin);
    if (open) { await open.navigate(url); return open.focus(); }
    return self.clients.openWindow(url);
  })());
});
