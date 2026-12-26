// Navigation settings, kept on this device: units, voice, walking speed, map orientation,
// automatic rerouting, step-free by default, the map's look while navigating, and what the
// browser says about location permission. Opened from the planner and from navigation.

import { el, icon } from "./components.js";
import { getLang, t } from "./i18n.js";
import { chooseVoice, normalizeSpeech, VOICE_KEY } from "./voice.js";
import "./i18n-nav.js";

const KEY = "nyc-transit-nav-settings";
const MUTE_KEY = "nyc-transit-nav-muted"; // shared with nav-live.js
export const WALK_SPEEDS = { slow: 0.8, normal: 1, fast: 1.2 }; // x the router's walking pace

const defaults = () => ({
  units: /^en-US|^es-US/.test(navigator.language || "en-US") || !navigator.language ? "imperial" : "metric",
  speed: "normal",
  orientation: "north", // or "heading"
  reroute: true,
  stepFree: false,
  look: "street", // or "dark"
});

export function navSettings() {
  let saved = {};
  try { saved = JSON.parse(localStorage.getItem(KEY) || "{}"); } catch (_) {}
  const out = { ...defaults(), ...saved };
  try { out.voice = localStorage.getItem(MUTE_KEY) !== "1"; } catch (_) { out.voice = true; }
  return out;
}

export function saveNavSettings(changes) {
  const next = { ...navSettings(), ...changes };
  try {
    const { voice, ...rest } = next;
    localStorage.setItem(KEY, JSON.stringify(rest));
    localStorage.setItem(MUTE_KEY, voice ? "0" : "1");
  } catch (_) {}
  window.dispatchEvent(new CustomEvent("nyc:nav-settings", { detail: next }));
  return next;
}

/** Seconds on foot, adjusted for the rider's own pace. */
export const paced = (seconds) => seconds / (WALK_SPEEDS[navSettings().speed] || 1);

async function permissionText() {
  if (!("geolocation" in navigator)) return t("set.locNone");
  try {
    const status = await navigator.permissions.query({ name: "geolocation" });
    return t(`set.loc.${status.state}`); // granted | denied | prompt
  } catch (_) { return t("set.loc.unknown"); } // Safari before 16 can't say
}

/** The settings dialog. */
export function openNavSettings() {
  document.querySelector(".nav-settings")?.remove();
  const s = navSettings();
  const dialog = el("dialog", "nav-settings");
  dialog.setAttribute("aria-labelledby", "nav-settings-title");
  const head = el("div", "nav-settings-head");
  const title = el("h2", null, t("set.title"));
  title.id = "nav-settings-title";
  const close = el("button", "icon-btn");
  close.type = "button";
  close.setAttribute("aria-label", t("set.close"));
  close.append(icon("x"));
  close.addEventListener("click", () => dialog.close());
  head.append(title, close);
  const form = el("form", "nav-settings-form");
  form.method = "dialog";

  const choice = (name, label, options) => {
    const field = el("fieldset");
    field.append(el("legend", null, label));
    const row = el("div", "seg");
    for (const [value, text] of options) {
      const id = `set-${name}-${value}`;
      const input = el("input");
      Object.assign(input, { type: "radio", name, value, id, checked: String(s[name]) === String(value) });
      input.addEventListener("change", () => saveNavSettings({ [name]: value === "true" ? true : value === "false" ? false : value }));
      const lab = el("label", null, text);
      lab.htmlFor = id;
      row.append(input, lab);
    }
    field.append(row);
    return field;
  };
  const toggle = (name, label, hint) => {
    const wrap = el("label", "set-toggle");
    const input = el("input");
    Object.assign(input, { type: "checkbox", checked: !!s[name] });
    input.addEventListener("change", () => saveNavSettings({ [name]: input.checked }));
    const words = el("span");
    words.append(el("strong", null, label));
    if (hint) words.append(el("span", "meta", hint));
    wrap.append(input, words);
    return wrap;
  };

  const voiceField = el("fieldset");
  voiceField.append(el("legend", null, t("set.voice")));
  if ("speechSynthesis" in window) {
    const lang = getLang();
    const langCode = { en: "en-US", es: "es-US", zh: "zh-CN", bn: "bn-IN", ht: "fr-HT", ru: "ru-RU" }[lang] || "en-US";
    let savedVoice = null;
    try { savedVoice = localStorage.getItem(VOICE_KEY) || null; } catch (_) {}
    const select = el("select", "set-voice-select");
    select.append(el("option", null, "Automatic"));
    const voices = (window.speechSynthesis.getVoices?.() || []).filter((v) =>
      (v.lang || "").toLowerCase().split(/[-_]/)[0] === langCode.split("-")[0]);
    for (const voice of voices) {
      const option = el("option", null, voice.name);
      option.value = voice.voiceURI;
      option.selected = !!savedVoice && voice.voiceURI === savedVoice;
      select.append(option);
    }
    select.addEventListener("change", () => {
      try { localStorage.setItem(VOICE_KEY, select.value === "Automatic" ? "" : select.value); } catch (_) {}
    });
    const preview = el("button", "btn small");
    preview.type = "button";
    preview.textContent = "Preview";
    preview.addEventListener("click", () => {
      const chosen = voices.find((v) => v.voiceURI === select.value) || chooseVoice(voices, langCode);
      const utterance = new SpeechSynthesisUtterance(normalizeSpeech(t("nav.starting", { place: "Times Square" })));
      utterance.lang = langCode;
      utterance.rate = 0.92;
      utterance.pitch = 1;
      if (chosen) utterance.voice = chosen;
      window.speechSynthesis.cancel();
      window.speechSynthesis.speak(utterance);
    });
    const row = el("div", "set-voice-row");
    row.append(select, preview);
    voiceField.append(row);
  } else {
    voiceField.append(el("p", "meta", t("set.voiceNone")));
  }

  form.append(
    voiceField,
    choice("units", t("set.units"), [["imperial", t("set.imperial")], ["metric", t("set.metric")]]),
    choice("speed", t("set.speed"), [["slow", t("set.slow")], ["normal", t("set.normal")], ["fast", t("set.fast")]]),
    choice("orientation", t("set.orientation"), [["north", t("set.north")], ["heading", t("set.heading")]]),
    toggle("reroute", t("set.reroute"), t("set.rerouteHint")),
    toggle("stepFree", t("set.stepFree"), t("set.stepFreeHint")),
    choice("look", t("set.look"), [["street", t("set.lookStreet")], ["dark", t("set.lookDark")]]),
  );
  const loc = el("div", "set-location");
  loc.append(el("strong", null, t("set.location")));
  const state = el("p", "meta", "…");
  loc.append(state, el("p", "meta", t("set.locHow")));
  permissionText().then((text) => { state.textContent = text; });
  form.append(loc, el("p", "meta set-limits", t("set.limits")));
  dialog.append(head, form);
  dialog.addEventListener("close", () => dialog.remove());
  document.body.append(dialog);
  dialog.showModal();
  return dialog;
}
