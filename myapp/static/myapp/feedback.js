// "Report a problem": a short form sent to /api/feedback/. The trip you're looking at is attached only
// if you tick the box (and even then only its ends, rounded, and its rides). Also `track()`: one
// anonymous daily counter per event (no location, no search text), for the reliability overview.

import { el, icon } from "./components.js";
import { t } from "./i18n.js";
import "./i18n-nav.js";

export const FEEDBACK_KINDS = ["route", "business", "entrance", "exit", "bus_stop", "arrival", "navigation", "accessibility", "bug"];

/** Count an event (a fixed name like "trip_ok"); fire and forget. */
export function track(name) {
  try {
    const body = JSON.stringify({ name });
    if (navigator.sendBeacon) navigator.sendBeacon("/api/event/", new Blob([body], { type: "application/json" }));
    else fetch("/api/event/", { method: "POST", body, headers: { "Content-Type": "application/json" }, keepalive: true }).catch(() => {});
  } catch (_) { /* counting must never get in the way */ }
}

/** What is sent for a report (pure, for tests). The journey only with consent. */
export function feedbackBody({ kind, message, journey = null, consent = false, page = "", lang = "" }) {
  const body = { kind, message: String(message || "").trim().slice(0, 2000), page: String(page).split("?")[0], lang };
  if (consent && journey) { body.consent = true; body.journey = journey; }
  return body;
}

/** The dialog. `journey` = {from, to, legs, basis} of the trip on screen, or null. */
export function openFeedback({ journey = null, kind = "" } = {}) {
  document.querySelector(".feedback-dialog")?.remove();
  const dialog = el("dialog", "feedback-dialog nav-settings");
  dialog.setAttribute("aria-labelledby", "feedback-title");
  const head = el("div", "nav-settings-head");
  const title = el("h2", null, t("fb.title"));
  title.id = "feedback-title";
  const close = el("button", "icon-btn");
  close.type = "button";
  close.setAttribute("aria-label", t("set.close"));
  close.append(icon("x"));
  close.addEventListener("click", () => dialog.close());
  head.append(title, close);

  const form = el("form", "nav-settings-form feedback-form");
  const kindLabel = el("label", "trip-prefer");
  const select = el("select", "field");
  select.id = "fb-kind";
  select.required = true;
  const pick = el("option", null, t("fb.pick"));
  pick.value = "";
  select.append(pick, ...FEEDBACK_KINDS.map((k) => { const o = el("option", null, t(`fb.kind.${k}`)); o.value = k; return o; }));
  select.value = kind;
  kindLabel.append(el("span", null, t("fb.kind")), select);
  const textLabel = el("label", "feedback-text");
  const text = el("textarea", "field");
  text.id = "fb-message";
  text.rows = 4;
  text.maxLength = 2000;
  text.required = true;
  textLabel.append(el("span", null, t("fb.message")), text);
  form.append(kindLabel, textLabel);
  let consent = null;
  if (journey) {
    const wrap = el("label", "set-toggle");
    consent = el("input");
    consent.type = "checkbox";
    consent.id = "fb-consent";
    const words = el("span");
    words.append(el("strong", null, t("fb.consent")), el("span", "meta", t("fb.consentHint")));
    wrap.append(consent, words);
    form.append(wrap);
  }
  const status = el("p", "meta");
  status.setAttribute("role", "status");
  const send = el("button", "btn primary", t("fb.send"));
  send.type = "submit";
  form.append(el("p", "meta", t("fb.privacy")), send, status);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!select.value || !text.value.trim()) { status.textContent = t("fb.incomplete"); return; }
    send.disabled = true;
    const body = feedbackBody({ kind: select.value, message: text.value, journey, consent: !!consent?.checked,
      page: window.location.pathname, lang: document.documentElement.lang || "" });
    try {
      const res = await fetch("/api/feedback/", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      if (!res.ok) throw new Error(String(res.status));
      form.replaceChildren(el("p", "feedback-thanks", t("fb.sent")));
      setTimeout(() => dialog.close(), 2500);
    } catch (_) {
      status.textContent = t("fb.failed");
      send.disabled = false;
    }
  });
  dialog.append(head, form);
  dialog.addEventListener("close", () => dialog.remove());
  document.body.append(dialog);
  dialog.showModal();
  return dialog;
}
