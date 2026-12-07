// On every page: install the service worker (offline copy of the app and map data) and
// show a banner while the connection is down, so cached numbers are never mistaken for live ones.

import { el } from "./components.js";
import { t } from "./i18n.js";

const WORKER_URL = "/sw.js";

if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register(WORKER_URL).catch(() => { /* the site still works without it */ });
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
