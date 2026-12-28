// Display and accessibility: light/dark theme, read aloud, bigger text, high contrast. Settings are kept in this
// browser; _head.html applies them before the page draws so nothing jumps.

import { el, icon } from "./components.js";
import { locale, t } from "./i18n.js";

const SETTINGS_KEY = "nyc-transit-a11y";
export const TEXT_SIZES = ["normal", "large", "larger"];
export const THEMES = ["auto", "light", "dark"];
const darkQuery = typeof window !== "undefined" && typeof window.matchMedia === "function" ? window.matchMedia("(prefers-color-scheme: dark)") : null;
const MAX_SPOKEN_CHARS = 4000; // long pages: read the start, not everything

function load() {
  try { return JSON.parse(localStorage.getItem(SETTINGS_KEY)) || {}; } catch (_) { return {}; }
}

function save(settings) {
  try { localStorage.setItem(SETTINGS_KEY, JSON.stringify(settings)); } catch (_) {}
}

export function applySettings(settings = load()) {
  const root = document.documentElement;
  TEXT_SIZES.forEach((size) => root.classList.toggle(`a11y-${size}`, settings.text === size && size !== "normal"));
  root.classList.toggle("a11y-contrast", Boolean(settings.contrast));
  if (settings.theme === "light" || settings.theme === "dark") root.dataset.theme = settings.theme;
  else delete root.dataset.theme;
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.content = isDark() ? "#070B14" : "#0B1220";
}

/** Is the page drawn dark right now (the rider's choice, else the device's)? */
export function isDark() {
  const theme = document.documentElement.dataset.theme;
  if (theme) return theme === "dark";
  return Boolean(darkQuery?.matches);
}

/** Run fn whenever the page switches between light and dark. */
export function onThemeChange(fn) {
  darkQuery?.addEventListener?.("change", fn);
  document.addEventListener("themechange", fn);
}

// ---------- read aloud ----------

export const canSpeak = () => "speechSynthesis" in window;
let speakingButton = null;

function resetButton(button) {
  if (!button) return;
  button.setAttribute("aria-pressed", "false");
  button.replaceChildren(icon("volume-2"), document.createTextNode(t("a11y.readAloud")));
}

/** Read text out loud in the page's language. Calling it again while reading stops. */
export function speak(text, button = null) {
  if (!canSpeak()) return false;
  const wasThis = speakingButton && speakingButton === button && window.speechSynthesis.speaking;
  window.speechSynthesis.cancel();
  resetButton(speakingButton);
  speakingButton = null;
  if (wasThis || !text) return true;
  const utterance = new SpeechSynthesisUtterance(text.replace(/\s+/g, " ").trim().slice(0, MAX_SPOKEN_CHARS));
  utterance.lang = locale();
  utterance.onend = utterance.onerror = () => { if (speakingButton === button) { resetButton(button); speakingButton = null; } };
  if (button) {
    speakingButton = button;
    button.setAttribute("aria-pressed", "true");
    button.replaceChildren(icon("square"), document.createTextNode(t("a11y.stop")));
  }
  window.speechSynthesis.speak(utterance);
  return true;
}

/** A "Read aloud" button that reads whatever getText() returns when pressed. */
export function readAloudButton(getText, className = "btn small") {
  const button = el("button", `${className} read-aloud`);
  button.type = "button";
  resetButton(button);
  button.hidden = !canSpeak();
  button.addEventListener("click", () => speak(getText(), button));
  return button;
}

/** The text a screen reader would say for a part of the page (line bullets read as their names). */
export function spokenText(node) {
  if (!node) return "";
  const copy = node.cloneNode(true);
  copy.querySelectorAll("[role=img][aria-label]").forEach((n) => n.replaceWith(` ${n.getAttribute("aria-label")} `));
  copy.querySelectorAll("[hidden], button, select, .visually-hidden").forEach((n) => n.remove());
  return copy.textContent;
}

// ---------- the menu in the header ----------

function syncMenuControls(menu, settings) {
  if (!menu) return;
  menu.querySelectorAll("input[name=a11y-text]").forEach((input) => {
    input.checked = (settings.text || "normal") === input.value;
  });
  menu.querySelectorAll("input[name=theme]").forEach((input) => {
    input.checked = (settings.theme || "auto") === input.value;
  });
  const contrast = menu.querySelector("#a11y-contrast") || document.getElementById("a11y-contrast");
  if (contrast) contrast.checked = Boolean(settings.contrast);
}

/** Reset display & accessibility settings (text size, theme, contrast) to defaults. */
export function resetSettings(menu = typeof document !== "undefined" ? document.getElementById("a11y-menu") : null) {
  try { localStorage.removeItem(SETTINGS_KEY); } catch (_) {}
  const fresh = {};
  applySettings(fresh);
  syncMenuControls(menu, fresh);
  if (typeof document !== "undefined") document.dispatchEvent(new Event("themechange"));
  return fresh;
}

function initMenu() {
  const menu = document.getElementById("a11y-menu");
  if (!menu) return;
  let settings = load();
  syncMenuControls(menu, settings);
  menu.querySelectorAll("input[name=a11y-text]").forEach((input) => {
    input.addEventListener("change", () => { settings.text = input.value; save(settings); applySettings(settings); });
  });
  menu.querySelectorAll("input[name=theme]").forEach((input) => {
    input.addEventListener("change", () => {
      settings.theme = input.value; save(settings); applySettings(settings);
      document.dispatchEvent(new Event("themechange"));
    });
  });
  const contrast = document.getElementById("a11y-contrast");
  contrast.addEventListener("change", () => { settings.contrast = contrast.checked; save(settings); applySettings(settings); });
  const reset = document.getElementById("a11y-reset");
  if (reset) reset.addEventListener("click", () => { settings = resetSettings(menu); });
  const read = document.getElementById("a11y-read-page");
  read.hidden = !canSpeak();
  read.addEventListener("click", () => speak(spokenText(document.getElementById("main"))));
  // Close the menu when you click elsewhere or press Escape.
  document.addEventListener("click", (event) => { if (!menu.contains(event.target)) menu.open = false; });
  document.addEventListener("keydown", (event) => { if (event.key === "Escape") menu.open = false; });
}

if (typeof document !== "undefined") {
  applySettings();
  initMenu();
  if (typeof window !== "undefined") window.addEventListener("pagehide", () => { if (canSpeak()) window.speechSynthesis.cancel(); });
}
