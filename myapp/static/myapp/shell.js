// The parts every page shares: the language picker, sign-in in the header and the toast.
// (Every page calls initShell(): Lines, map, stations, stops, profile, home.)

import { signIn, signOut, startAuth } from "./auth.js";
import { applyStaticText, getLang, setLang, t } from "./i18n.js";
import { registerServiceWorker } from "./push.js";
import { nyDateTimeText } from "./ny-time.js";

const TOAST_MS = 5000;
let toastTimer = null;

export function toast(text, ms = TOAST_MS) {
  const node = document.getElementById("toast");
  node.textContent = text;
  node.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (node.hidden = true), ms);
}

function selectOption(select, value) {
  select.querySelectorAll("option").forEach((o) => { o.selected = o.value === value; });
}

/** Wire up the header. onLanguage() runs after the language changes, onUser(user|null) on sign-in changes. */
export function initShell({ onLanguage = () => {}, onUser = () => {} } = {}) {
  const $ = (id) => document.getElementById(id);
  const picker = $("lang");
  const apply = () => { applyStaticText(); if (picker) selectOption(picker, getLang()); onLanguage(); };
  picker?.addEventListener("change", (event) => { setLang(event.target.value); apply(); });
  if (getLang() !== "en") apply();

  $("sign-in")?.addEventListener("click", () => signIn().catch((err) => toast(err.message)));
  $("sign-out")?.addEventListener("click", () => signOut());
  startAuth((user) => {
    $("account").hidden = false;
    $("sign-in").hidden = Boolean(user);
    $("me").hidden = !user;
    if (user) {
      $("me-name").textContent = user.name;
      $("me-avatar").textContent = user.name.charAt(0).toUpperCase();
      $("me-avatar").style.backgroundImage = user.photo ? `url("${encodeURI(user.photo)}")` : "";
    }
    onUser(user);
  });
  registerServiceWorker();
}

export const DEFAULT_TIMEOUT_MS = 15000;
const RETRY_DELAY_MS = 900;
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

/**
 * GET some JSON, never hanging: gives up after `timeout` ms and retries once (after a short
 * pause) on a timeout, a dropped connection or a 5xx. Errors carry a rider-friendly message.
 * A copy served by the service worker while offline comes back with `stale: true`.
 */
export async function getJSON(url, { timeout = DEFAULT_TIMEOUT_MS, retries = 1 } = {}) {
  for (let attempt = 0; ; attempt += 1) {
    const controller = typeof AbortController === "function" ? new AbortController() : null;
    const timer = controller ? setTimeout(() => controller.abort(), timeout) : null;
    try {
      const res = await fetch(url, controller ? { signal: controller.signal } : undefined);
      if (!res.ok) {
        const error = new Error(t("net.serverError", { status: res.status }));
        error.status = res.status;
        throw error;
      }
      const data = await res.json();
      if (data && typeof data === "object" && res.headers?.get?.("X-From-Cache")) data.stale = true;
      return data;
    } catch (err) {
      const timedOut = err?.name === "AbortError";
      const retriable = timedOut || err instanceof TypeError || (err?.status >= 500);
      if (attempt < retries && retriable && (typeof navigator === "undefined" || navigator.onLine !== false)) { await sleep(RETRY_DELAY_MS * (attempt + 1)); continue; }
      if (timedOut) { const e = new Error(t("net.timeout")); e.timeout = true; throw e; }
      if (err instanceof TypeError && !navigator.onLine) throw new Error(t("net.offline"));
      throw err;
    } finally {
      if (timer) clearTimeout(timer);
    }
  }
}

/** Mark the page as ready (used by the browser tests, and to drop the loading shimmer). */
export function markReady() {
  if (!document.body.dataset.ready) document.body.dataset.ready = "1";
}

export function when(iso, locale, withWeekday = true) {
  if (!iso) return null;
  return nyDateTimeText(iso, locale, {
    ...(withWeekday ? { weekday: "short" } : {}), month: "short", day: "numeric", hour: "numeric", minute: "2-digit",
  });
}
