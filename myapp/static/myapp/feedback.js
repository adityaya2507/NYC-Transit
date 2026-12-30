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
  const body = { kind, message: String(message || "").trim().slice(0, 2000), page: String(page).split(/[?#]/)[0], lang };
  if (consent === true && journey) { body.consent = true; body.journey = journey; }
  return body;
}

export const FEEDBACK_HELP_TOPICS = [
  { id: "gps", titleKey: "fb.help.gpsTitle", bodyKey: "fb.help.gpsBody" },
  { id: "estimates", titleKey: "fb.help.estimatesTitle", bodyKey: "fb.help.estimatesBody" },
  { id: "buses", titleKey: "fb.help.busesTitle", bodyKey: "fb.help.busesBody" },
  { id: "route", titleKey: "fb.help.routeTitle", bodyKey: "fb.help.routeBody" },
];

function buildHelpPanel(open = false) {
  const details = el("details", "fb-help");
  details.open = Boolean(open);
  const summary = el("summary", "fb-help-toggle");
  summary.append(icon("info"), el("span", null, t("fb.helpTitle")), icon("chevron-right"));
  const list = el("dl", "fb-help-list");
  for (const topic of FEEDBACK_HELP_TOPICS) {
    list.append(el("dt", "fb-help-term", t(topic.titleKey)), el("dd", "fb-help-desc", t(topic.bodyKey)));
  }
  details.append(summary, list);
  return details;
}

/** The dialog. `journey` = {from, to, legs, basis} of the trip on screen, or null. */
export function openFeedback({ journey = null, kind = "", helpOpen = false, opener = null } = {}) {
  document.querySelector(".feedback-dialog")?.remove();
  const openerEl = opener ?? document.activeElement ?? null;
  const dialog = el("dialog", "feedback-dialog nav-settings");
  dialog.setAttribute("aria-labelledby", "feedback-title");
  dialog.setAttribute("aria-modal", "true");
  const head = el("div", "nav-settings-head");
  const title = el("h2", null, t("fb.title"));
  title.id = "feedback-title";
  const close = el("button", "icon-btn");
  close.id = "fb-close";
  close.type = "button";
  close.setAttribute("aria-label", t("set.close"));
  close.append(icon("x"));
  let closeTimer = null;
  const closeDialog = () => {
    if (closeTimer) { clearTimeout(closeTimer); closeTimer = null; }
    if (typeof dialog.close === "function" && dialog.open) dialog.close();
    else {
      dialog.open = false;
      dialog.remove();
      if (openerEl?.isConnected && typeof openerEl.focus === "function") openerEl.focus();
    }
  };
  close.addEventListener("click", closeDialog);
  dialog.addEventListener("keydown", (event) => {
    if (event.key === "Escape") { event.preventDefault(); closeDialog(); }
  });
  head.append(title, close);

  const form = el("form", "nav-settings-form feedback-form");
  form.noValidate = true;
  const help = buildHelpPanel(helpOpen);
  const kindLabel = el("label", "trip-prefer");
  const select = el("select", "field");
  select.id = "fb-kind";
  select.required = true;
  const selectedKind = FEEDBACK_KINDS.includes(kind) ? kind : "";
  const pick = el("option", null, t("fb.pick"));
  pick.value = "";
  if (!selectedKind) pick.selected = true;
  select.append(pick, ...FEEDBACK_KINDS.map((k) => {
    const o = el("option", null, t(`fb.kind.${k}`));
    o.value = k;
    if (k === selectedKind) o.selected = true;
    return o;
  }));
  kindLabel.append(el("span", null, t("fb.kind")), select);
  const textLabel = el("label", "feedback-text");
  const text = el("textarea", "field");
  text.id = "fb-message";
  text.rows = 4;
  text.maxLength = 2000;
  text.required = true;
  text.value = "";
  textLabel.append(el("span", null, t("fb.message")), text);
  form.append(help, kindLabel, textLabel);
  let consent = null;
  if (journey) {
    const wrap = el("label", "set-toggle");
    consent = el("input");
    consent.type = "checkbox";
    consent.id = "fb-consent";
    consent.checked = false;
    const words = el("span");
    words.append(el("strong", null, t("fb.consent")), el("span", "meta", t("fb.consentHint")));
    wrap.append(consent, words);
    form.append(wrap);
  }
  const status = el("p", "meta fb-status");
  status.id = "fb-status";
  status.setAttribute("role", "status");
  const send = el("button", "btn primary fb-send", t("fb.send"));
  send.id = "fb-send";
  send.type = "submit";
  form.append(el("p", "meta", t("fb.privacy")), send, status);

  let sending = false;
  let sent = false;
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (sending || sent) return;
    if (!select.value || !text.value.trim()) {
      status.textContent = t("fb.incomplete");
      (!select.value ? select : text).focus?.();
      return;
    }
    sending = true;
    send.disabled = true;
    send.setAttribute("aria-busy", "true");
    send.textContent = t("fb.sending");
    status.textContent = "";
    const body = feedbackBody({
      kind: select.value,
      message: text.value,
      journey,
      consent: !!consent?.checked,
      page: window.location?.pathname || "",
      lang: document.documentElement?.lang || "",
    });
    try {
      const res = await fetch("/api/feedback/", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      if (!res.ok) throw new Error(String(res.status));
      sent = true;
      sending = false;
      form.replaceChildren(el("p", "feedback-thanks", t("fb.sent")));
      closeTimer = setTimeout(closeDialog, 2500);
    } catch (_) {
      sending = false;
      status.textContent = t("fb.failed");
      send.disabled = false;
      send.removeAttribute("aria-busy");
      send.textContent = t("fb.retry");
    }
  });
  dialog.append(head, form);
  dialog.addEventListener("close", () => {
    if (closeTimer) { clearTimeout(closeTimer); closeTimer = null; }
    dialog.remove();
    if (openerEl?.isConnected && typeof openerEl.focus === "function") openerEl.focus();
  });
  document.body.append(dialog);
  if (typeof dialog.showModal === "function") dialog.showModal();
  else dialog.open = true;
  close.focus?.();
  return dialog;
}
