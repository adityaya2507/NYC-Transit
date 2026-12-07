// Service worker: shows alerts about saved lines, even when the site isn't open.
// Served from /sw.js (see views.service_worker) so it covers the whole site.

const DEFAULT_URL = "/lines/";
const ICON = "/static/myapp/icons/icon-192.png";
const BADGE = "/static/myapp/icons/badge-96.png";

// ---------- offline: keep the app and the map data so they open without a connection ----------
// (Street-map tiles aren't kept: they come from OpenStreetMap, so offline you see the lines on a plain map.)
// Live things (train times, alerts, trips) always come from the network; if it's down we show
// the last copy we have and the page says how old it is. Nothing cached is shown as live.

const CACHE = "nyc-transit-v4"; // bump to drop old copies after a big change
const PRECACHE = [
  "/map/", "/lines/", "/stops/", "/stations/",
  "/api/map/",
  "/static/myapp/site.css", "/static/myapp/map.js", "/static/myapp/trip.js", "/static/myapp/components.js",
  "/static/myapp/i18n.js", "/static/myapp/shell.js", "/static/myapp/geo.js", "/static/myapp/stations.js",
  "/static/myapp/a11y.js", "/static/myapp/net.js", "/static/myapp/live-trains.js", "/static/myapp/journey.js",
  "/static/myapp/vendor/leaflet/leaflet.js", "/static/myapp/vendor/leaflet/leaflet.css",
];
// Data that changes rarely: show the cached copy at once, refresh it in the background.
const STALE_OK = [/^\/api\/map\/$/, /^\/api\/line\//, /^\/api\/exits\//];
// Network first, the last copy only when offline. Code is here too: the JS files import each
// other, so serving an old copy of one next to a new copy of another could break the page.
const FRESH_FIRST = [/^\/static\//, /^\/api\/status\/$/, /^\/api\/alerts\//, /^\/api\/elevators\//];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(PRECACHE)).catch(() => {}).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil((async () => {
    const keep = [CACHE];
    for (const key of await caches.keys()) if (!keep.includes(key)) await caches.delete(key);
    await self.clients.claim();
  })());
});

async function staleWhileRevalidate(request) {
  const cache = await caches.open(CACHE);
  const cached = await cache.match(request);
  const network = fetch(request).then((response) => {
    if (response.ok) cache.put(request, response.clone());
    return response;
  }).catch(() => cached);
  return cached || network;
}

async function networkFirst(request) {
  const cache = await caches.open(CACHE);
  try {
    const response = await fetch(request);
    if (response.ok) cache.put(request, response.clone());
    return response;
  } catch (err) {
    const cached = await cache.match(request, { ignoreSearch: request.mode === "navigate" });
    if (cached) return cached;
    if (request.mode === "navigate") return (await cache.match("/map/")) || Response.error();
    throw err;
  }
}

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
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
