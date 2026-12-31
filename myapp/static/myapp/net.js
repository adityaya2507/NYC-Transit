// On every page: install the service worker (offline copy of the app and map data),
// show a clear offline banner while disconnected, notify when an update is ready,
// and offer a tasteful dismissible Add to Home Screen prompt when supported.

import { el, icon } from "./components.js";
import { canShowInstallBanner } from "./errors.js";
import { t } from "./i18n.js";

const WORKER_URL = "/sw.js";
const INSTALL_DISMISS_KEY = "nyc-transit-install-dismissed";
const INSTALL_DISMISS_MS = 14 * 24 * 60 * 60 * 1000; // 14 days

let deferredInstallPrompt = null;

if ("serviceWorker" in navigator) {
  // A page that already had a worker and gets a new one is running the old code: offer a reload
  // (never forced: it could be in the middle of navigation).
  const hadWorker = !!navigator.serviceWorker.controller;
  navigator.serviceWorker.addEventListener("controllerchange", () => { if (hadWorker) showUpdate(); });
  navigator.serviceWorker.register(WORKER_URL).catch(() => { /* the site still works without it */ });
}

function isStandalone() {
  return window.matchMedia?.("(display-mode: standalone)").matches || window.navigator.standalone === true;
}

function installDismissed() {
  try {
    const raw = Number(localStorage.getItem(INSTALL_DISMISS_KEY) || 0);
    return raw > 0 && Date.now() - raw < INSTALL_DISMISS_MS;
  } catch (_) {
    return false;
  }
}

function dismissInstall() {
  try { localStorage.setItem(INSTALL_DISMISS_KEY, String(Date.now())); } catch (_) {}
  document.getElementById("install-banner")?.remove();
}

function syncUpdateBanner(banner) {
  if (!banner) return;
  const copy = banner.querySelector(".pwa-copy");
  if (copy) copy.replaceChildren(el("strong", null, t("net.updated")), el("span", null, t("net.updatedHint")));
  const reload = banner.querySelector(".btn");
  if (reload) reload.textContent = t("net.reload");
  banner.querySelector(".pwa-dismiss")?.setAttribute("aria-label", t("net.later"));
}

function syncInstallBanner(banner) {
  if (!banner) return;
  banner.setAttribute("aria-label", t("net.installTitle"));
  const copy = banner.querySelector(".pwa-copy");
  if (copy) copy.replaceChildren(el("strong", null, t("net.installTitle")), el("span", null, t("net.installHint")));
  const installBtn = banner.querySelector(".btn");
  if (installBtn) installBtn.textContent = t("net.installAction");
  banner.querySelector(".pwa-dismiss")?.setAttribute("aria-label", t("net.installDismiss"));
}

/** "A new version is ready" floating card with Reload button; dismissible. */
export function showUpdate() {
  if (document.getElementById("update-banner")) return;
  document.getElementById("install-banner")?.remove();
  const banner = el("div", "update-banner");
  banner.id = "update-banner";
  banner.setAttribute("role", "status");
  banner.setAttribute("aria-live", "polite");

  const copy = el("div", "pwa-copy");
  const reload = el("button", "btn small primary");
  reload.type = "button";
  reload.addEventListener("click", () => window.location.reload());

  const later = el("button", "text-btn pwa-dismiss");
  later.type = "button";
  later.append(icon("x"));
  later.addEventListener("click", () => banner.remove());

  banner.append(icon("refresh-cw"), copy, reload, later);
  syncUpdateBanner(banner);
  document.body.append(banner);
}

/** Dismissible Add-to-Home-Screen banner triggered only when browser allows install. */
function showInstallBanner() {
  const allowed = canShowInstallBanner({
    hasPrompt: Boolean(deferredInstallPrompt),
    standalone: isStandalone(),
    dismissed: installDismissed(),
    updateVisible: Boolean(document.getElementById("update-banner")),
    installVisible: Boolean(document.getElementById("install-banner")),
    navigating: document.body.classList.contains("navigating"),
  });
  if (!allowed) return;

  const banner = el("div", "install-banner");
  banner.id = "install-banner";
  banner.setAttribute("role", "region");

  const copy = el("div", "pwa-copy");
  const installBtn = el("button", "btn small primary");
  installBtn.type = "button";
  installBtn.addEventListener("click", async () => {
    const prompt = deferredInstallPrompt;
    deferredInstallPrompt = null;
    if (!prompt) { banner.remove(); return; }
    try {
      await prompt.prompt();
      await prompt.userChoice;
    } catch (_) { /* cancelled or unavailable */ }
    dismissInstall();
  });

  const closeBtn = el("button", "pwa-dismiss");
  closeBtn.type = "button";
  closeBtn.append(icon("x"));
  closeBtn.addEventListener("click", dismissInstall);

  banner.append(icon("download"), copy, installBtn, closeBtn);
  syncInstallBanner(banner);
  document.body.append(banner);
}

export function renderBanner() {
  let banner = document.getElementById("offline-banner");
  if (navigator.onLine) { banner?.remove(); return; }
  if (!banner) {
    banner = el("div", "offline-banner");
    banner.id = "offline-banner";
    banner.setAttribute("role", "status");
    banner.setAttribute("aria-live", "polite");
    document.body.append(banner);
  }
  banner.replaceChildren(icon("cloud-off"), el("span", null, t("net.offline")));
}

export function refreshBanners() {
  renderBanner();
  syncUpdateBanner(document.getElementById("update-banner"));
  syncInstallBanner(document.getElementById("install-banner"));
}

window.addEventListener("beforeinstallprompt", (event) => {
  event.preventDefault();
  deferredInstallPrompt = event;
  showInstallBanner();
});
window.addEventListener("appinstalled", () => {
  deferredInstallPrompt = null;
  document.getElementById("install-banner")?.remove();
});
window.addEventListener("online", renderBanner);
window.addEventListener("offline", renderBanner);
document.getElementById("lang")?.addEventListener("change", () => queueMicrotask(refreshBanners));
renderBanner();
