// The parts every page shares: the language picker, sign-in in the header and the toast.
// (The status page wires these up itself in dashboard.js; the map and station pages use this.)

import { signIn, signOut, startAuth } from "./auth.js";
import { applyStaticText, getLang, setLang } from "./i18n.js";
import { registerServiceWorker } from "./push.js";

const TOAST_MS = 5000;
let toastTimer = null;

export function toast(text) {
  const node = document.getElementById("toast");
  node.textContent = text;
  node.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (node.hidden = true), TOAST_MS);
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

export async function getJSON(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`server returned ${res.status}`);
  return res.json();
}

export function when(iso, locale, withWeekday = true) {
  if (!iso) return null;
  return new Date(iso).toLocaleString(locale, {
    ...(withWeekday ? { weekday: "short" } : {}), month: "short", day: "numeric", hour: "numeric", minute: "2-digit",
  });
}
