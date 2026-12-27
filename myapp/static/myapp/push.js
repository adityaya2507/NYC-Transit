// Push alerts for saved lines, delivered even when the site is closed (see myapp/push.py).

import { getIdToken } from "./auth.js";

const KEY_URL = "/api/push/key/";
const SUBSCRIPTIONS_URL = "/api/push/subscriptions/";
const WORKER_URL = "/sw.js";

let serverKey; // undefined = not asked yet, null = push is off on the server

const hasWorkers = () => typeof navigator !== "undefined" && "serviceWorker" in navigator;

/** Register the service worker (needed for push and for installing the site as an app). */
export function registerServiceWorker() {
  if (!hasWorkers() || typeof window === "undefined" || !window.isSecureContext) return;
  navigator.serviceWorker.register(WORKER_URL).catch((err) => console.warn("Service worker not registered", err));
}

const isIOS = () => /iPad|iPhone|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
const isInstalled = () => window.matchMedia?.("(display-mode: standalone)").matches || navigator.standalone === true;

async function key() {
  if (serverKey !== undefined) return serverKey;
  try {
    const res = await fetch(KEY_URL);
    const data = res.ok ? await res.json() : {};
    serverKey = data.enabled ? data.key : null;
  } catch (_) {
    serverKey = null;
  }
  return serverKey;
}

/** "ok" when this device can get push alerts; otherwise why not: "ios-install" | "unsupported" | "off". */
export async function pushSupport() {
  if (!hasWorkers() || !("PushManager" in window) || !("Notification" in window)) {
    return isIOS() && !isInstalled() ? "ios-install" : "unsupported";
  }
  return (await key()) ? "ok" : "off";
}

function keyBytes(base64url) {
  const base64 = (base64url + "=".repeat((4 - (base64url.length % 4)) % 4)).replace(/-/g, "+").replace(/_/g, "/");
  return Uint8Array.from(atob(base64), (c) => c.charCodeAt(0));
}

async function send(method, body) {
  const token = await getIdToken();
  if (!token) throw new Error("Sign in first.");
  const res = await fetch(SUBSCRIPTIONS_URL, {
    method,
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
    body: JSON.stringify(body),
  });
  if (!res.ok && res.status !== 204) {
    const data = await res.json().catch(() => ({}));
    throw new Error(data.error || `server returned ${res.status}`);
  }
}

/** Ask permission, subscribe this device and tell the server. Throws if anything says no. */
export async function enablePush(lang) {
  const permission = await Notification.requestPermission();
  if (permission !== "granted") {
    const err = new Error("Notifications are blocked.");
    err.name = "NotAllowedError";
    throw err;
  }
  const registration = await navigator.serviceWorker.register(WORKER_URL);
  await navigator.serviceWorker.ready;
  const subscription = (await registration.pushManager.getSubscription())
    || (await registration.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: keyBytes(await key()) }));
  await send("POST", { subscription: subscription.toJSON(), lang });
}

/** Stop push alerts on this device. */
export async function disablePush() {
  if (!hasWorkers()) return;
  const registration = await navigator.serviceWorker.getRegistration(WORKER_URL);
  const subscription = registration && (await registration.pushManager.getSubscription());
  if (!subscription) return;
  await send("DELETE", { endpoint: subscription.endpoint }).catch(() => {});
  await subscription.unsubscribe();
}

/**
 * Remove this browser's alert subscription without telling the server.
 * For account deletion: the server rows are already gone, and an
 * authenticated call now would recreate the deleted account record.
 */
export async function unsubscribeLocalPush(registration) {
  const reg = registration || (hasWorkers() ? await navigator.serviceWorker.getRegistration(WORKER_URL) : null);
  const subscription = reg && (await reg.pushManager.getSubscription());
  if (subscription) await subscription.unsubscribe();
}

/** Re-send this device's subscription, e.g. after the language changes. Quiet on failure. */
export async function updatePushLanguage(lang) {
  try {
    if (!hasWorkers() || Notification.permission !== "granted") return;
    const registration = await navigator.serviceWorker.getRegistration(WORKER_URL);
    const subscription = registration && (await registration.pushManager.getSubscription());
    if (subscription) await send("POST", { subscription: subscription.toJSON(), lang });
  } catch (_) { /* the old language still works */ }
}
