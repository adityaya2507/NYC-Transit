// Navigation settings, kept on this device: units, voice, walking speed, map orientation,
// automatic rerouting, step-free by default, the map's look while navigating, and what the
// browser says about location permission. Opened from the planner and from navigation.

import { el, icon } from "./components.js";
import { getLang, t } from "./i18n.js";
import { CLEAR_VOICE, createVoice, VOICE_KEY, VOICE_LANGS, voicesForLang } from "./voice.js";
import "./i18n-nav.js";

const KEY = "nyc-transit-nav-settings";
const MUTE_KEY = "nyc-transit-nav-muted"; // shared with nav-live.js
export const WALK_SPEEDS = { slow: 0.8, normal: 1, fast: 1.2 }; // x the router's walking pace

const PREFS_KEY = "nyc-transit-prefs";

const defaults = () => {
  const lang = typeof navigator !== "undefined" ? (navigator.language || "en-US") : "en-US";
  return {
    units: /^en-US|^es-US/.test(lang) ? "imperial" : "metric",
    speed: "normal",
    orientation: "north", // or "heading"
    reroute: true,
    stepFree: false,
    look: "street", // or "dark"
  };
};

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
    if ("stepFree" in changes) {
      const prefs = JSON.parse(localStorage.getItem(PREFS_KEY) || "{}");
      prefs.stepFree = Boolean(next.stepFree);
      localStorage.setItem(PREFS_KEY, JSON.stringify(prefs));
    }
  } catch (_) {}
  if (typeof window !== "undefined") window.dispatchEvent(new CustomEvent("nyc:nav-settings", { detail: next }));
  return next;
}

/** Reset navigation settings (units, speed, orientation, reroute, stepFree, look, voice) to defaults. */
export function resetNavSettings() {
  try {
    localStorage.removeItem(KEY);
    localStorage.removeItem(VOICE_KEY);
    localStorage.setItem(MUTE_KEY, "0");
    const prefs = JSON.parse(localStorage.getItem(PREFS_KEY) || "{}");
    prefs.stepFree = false;
    localStorage.setItem(PREFS_KEY, JSON.stringify(prefs));
  } catch (_) {}
  const next = navSettings();
  if (typeof window !== "undefined") window.dispatchEvent(new CustomEvent("nyc:nav-settings", { detail: next }));
  return next;
}

/** Resolve initial planner/map step-free state: explicit URL override wins over unified legacy/current prefs. */
export function resolveInitialStepFree(params, prefsStepFree, navStepFree) {
  const raw = params?.get?.("step_free");
  if (raw === "1") return true;
  if (raw === "0") return false;
  return Boolean(prefsStepFree || navStepFree);
}

/** Share URL keeps step_free=1 but drops step_free=0 so a link never lowers a recipient's saved need. */
export function buildShareUrl(href) {
  const url = new URL(href);
  if (url.searchParams.get("step_free") === "0") url.searchParams.delete("step_free");
  return url.toString();
}

/** True when an address-bar link's step_free=0 is overriding a rider's saved step-free default. */
export function isStepFreeLinkOverride(params, checked, defaultStepFree) {
  return params?.get?.("step_free") === "0" && !checked && Boolean(defaultStepFree);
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

/** The settings dialog. opts: { preview?(sample) } routes Preview through active navigation speech when open in a trip. */
export function openNavSettings(opts = {}) {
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

  let stopVoiceWatch = null;
  let previewQueue = null;
  const voiceControls = [];
  const hasSpeech = typeof window !== "undefined" && "speechSynthesis" in window;
  voiceControls.push(toggle("voice", t("set.voice"), hasSpeech ? t("set.voiceHint") : t("set.voiceNone")));
  if (hasSpeech) {
    const langCode = VOICE_LANGS[getLang()] || "en-US";
    const field = el("div", "set-voice-group");
    const label = el("label", "set-voice-label", t("set.voicePick"));
    label.setAttribute("for", "set-voice-select");
    field.append(label);
    const select = el("select", "set-voice-select");
    select.id = "set-voice-select";
    const preview = el("button", "btn small", t("set.voicePreview"));
    preview.type = "button";
    const note = el("p", "meta set-voice-status");
    note.hidden = true;
    let voices = [];
    const fillVoices = () => {
      let savedVoice = "";
      try { savedVoice = localStorage.getItem(VOICE_KEY) || ""; } catch (_) {}
      const allVoices = window.speechSynthesis.getVoices?.() || [];
      voices = voicesForLang(allVoices, langCode);
      const active = savedVoice && (savedVoice === CLEAR_VOICE || voices.some((v) => (v.voiceURI || v.name) === savedVoice)) ? savedVoice : "";
      const auto = el("option", null, t("set.voiceAuto"));
      auto.value = "";
      auto.selected = !active;
      const clear = el("option", null, t("set.voiceClear"));
      clear.value = CLEAR_VOICE;
      clear.selected = active === CLEAR_VOICE;
      const options = [auto, clear];
      for (const voice of voices) {
        const option = el("option", null, voice.name);
        option.value = voice.voiceURI || voice.name;
        option.selected = option.value === active;
        options.push(option);
      }
      select.replaceChildren(...options);
      const missingForLang = allVoices.length > 0 && voices.length === 0;
      select.disabled = missingForLang;
      preview.disabled = missingForLang;
      note.textContent = missingForLang ? t("set.voiceNoLang") : "";
      note.hidden = !missingForLang;
    };
    fillVoices();
    window.speechSynthesis.addEventListener?.("voiceschanged", fillVoices);
    stopVoiceWatch = () => window.speechSynthesis.removeEventListener?.("voiceschanged", fillVoices);
    select.addEventListener("change", () => {
      try {
        if (select.value) localStorage.setItem(VOICE_KEY, select.value);
        else localStorage.removeItem(VOICE_KEY);
      } catch (_) {}
      window.dispatchEvent(new CustomEvent("nyc:nav-settings", { detail: navSettings() }));
    });
    if (!opts?.preview) {
      previewQueue = createVoice({
        synth: window.speechSynthesis,
        Utterance: window.SpeechSynthesisUtterance,
        lang: () => langCode,
        muted: () => false,
        preferredVoice: () => select.value || null,
      });
    }
    preview.addEventListener("click", () => {
      const sample = t("set.voiceSample");
      if (opts?.preview) {
        opts.preview(sample);
        return;
      }
      previewQueue?.say(sample, { priority: "info", repeat: true });
    });
    const row = el("div", "set-voice-row");
    row.append(select, preview);
    field.append(row, note);
    voiceControls.push(field);
  }

  form.append(
    ...voiceControls,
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
  const reset = el("button", "text-btn nav-settings-reset", t("a11y.reset"));
  reset.type = "button";
  reset.addEventListener("click", () => {
    resetNavSettings();
    dialog.close();
    const reopened = openNavSettings(opts);
    reopened?.querySelector?.(".nav-settings-reset")?.focus();
  });
  form.append(loc, el("p", "meta set-limits", t("set.limits")), reset);
  dialog.append(head, form);
  dialog.addEventListener("close", () => {
    stopVoiceWatch?.();
    previewQueue?.cancel();
    dialog.remove();
  });
  document.body.append(dialog);
  dialog.showModal();
  return dialog;
}
