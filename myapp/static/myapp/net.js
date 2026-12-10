// On every page: install the service worker (offline copy of the app and map data) and
// show a banner while the connection is down, so cached numbers are never mistaken for live ones.

import { el } from "./components.js";
import { t } from "./i18n.js";

const WORKER_URL = "/sw.js";

if ("serviceWorker" in navigator) {
  // A page that already had a worker and gets a new one is running the old code: offer a reload
  // (never forced: it could be in the middle of navigation).
  const hadWorker = !!navigator.serviceWorker.controller;
  navigator.serviceWorker.addEventListener("controllerchange", () => { if (hadWorker) showUpdate(); });
  navigator.serviceWorker.register(WORKER_URL).catch(() => { /* the site still works without it */ });
}

/** "A new version is ready" with a Reload button; dismissible. */
export function showUpdate() {
  if (document.getElementById("update-banner")) return;
  const banner = el("div", "update-banner");
  banner.id = "update-banner";
  banner.setAttribute("role", "status");
  const reload = el("button", "btn small primary", t("net.reload"));
  reload.type = "button";
  reload.addEventListener("click", () => window.location.reload());
  const later = el("button", "text-btn", t("net.later"));
  later.type = "button";
  later.addEventListener("click", () => banner.remove());
  banner.append(el("span", null, t("net.updated")), reload, later);
  document.body.append(banner);
}

function renderBanner() {
  let banner = document.getElementById("offline-banner");
  if (navigator.onLine) { banner?.remove(); return; }
  if (!banner) {
    banner = el("div", "offline-banner");
    banner.id = "offline-banner";
    banner.setAttribute("role", "status");
    document.body.append(banner);
  }
  banner.textContent = t("net.offline");
}

window.addEventListener("online", renderBanner);
window.addEventListener("offline", renderBanner);
document.getElementById("lang")?.addEventListener("change", renderBanner);
renderBanner();
