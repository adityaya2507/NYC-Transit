// Service worker: shows alerts about saved lines, even when the site isn't open.
// Served from /sw.js (see views.service_worker) so it covers the whole site.

const DEFAULT_URL = "/lines/";
const ICON = "/static/myapp/icons/icon-192.png";
const BADGE = "/static/myapp/icons/badge-96.png";

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()));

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
