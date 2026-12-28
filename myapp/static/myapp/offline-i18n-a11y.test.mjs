import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { parseHTML } from "linkedom";

import { DEFAULT_LANG, LANGUAGES, STRINGS, applyStaticText, getLang, resolveInitialLang, setLang, t } from "./i18n.js";
import "./i18n-nav.js";
import "./i18n-lines.js";
import { SAVED_PLAN_MAX_AGE_MS, savePlan, savedPlan, savedPlans } from "./trip.js";
import { getJSON } from "./shell.js";
import { applySettings, resetSettings, TEXT_SIZES, THEMES } from "./a11y.js";
import { navSettings, resetNavSettings, saveNavSettings } from "./nav-settings.js";

const DIR = path.resolve(import.meta.dirname);
const ALL_LANGS = ["en", "es", "zh", "bn", "ht", "ru"];

function memStorage() {
  const map = new Map();
  return {
    getItem: (k) => (map.has(k) ? map.get(k) : null),
    setItem: (k, v) => map.set(k, String(v)),
    removeItem: (k) => map.delete(k),
  };
}

test("offline itinerary recovery: nearby street GPS matching, savedPlans list, fast fail, and online auto-refresh", async () => {
  const store = memStorage();
  const now = 1_800_000_000_000;
  const streetStart = { lat: 40.75551, lon: -73.98761, name: "My location" };
  const stationEnd = { id: "338", name: "Atlantic Av-Barclays Ctr" };
  const livePlan = { options: [{ minutes: 22, legs: [{ kind: "ride", mode: "subway", route: "N" }] }] };

  savePlan(streetStart, stationEnd, livePlan, now, store);

  // Shifted GPS within 150m (~45m north) still recovers the cached plan offline.
  const shiftedStart = { lat: 40.75591, lon: -73.98761, name: "My location" };
  const recovered = savedPlan(shiftedStart, stationEnd, now + 60_000, store);
  assert.equal(recovered?.saved_at, now);
  assert.equal(recovered?.options?.[0]?.minutes, 22);

  // Further than 150m (~550m away) should not falsely match.
  const farStart = { lat: 40.7605, lon: -73.98761, name: "Far away" };
  assert.equal(savedPlan(farStart, stationEnd, now + 60_000, store), null);

  // savedPlans filters expired plans and preserves place metadata for picker recovery.
  savePlan({ id: "317", name: "Times Sq" }, { id: "164", name: "Grand Central" }, { options: [{ minutes: 6 }] }, now - SAVED_PLAN_MAX_AGE_MS - 10, store);
  const valid = savedPlans(now + 1000, store);
  assert.equal(valid.length, 1);
  assert.equal(valid[0].from?.name, "My location");
  assert.equal(valid[0].to?.name, "Atlantic Av-Barclays Ctr");

  // getJSON fails fast offline without burning retry delays.
  const prevNav = Object.getOwnPropertyDescriptor(globalThis, "navigator");
  const prevFetch = globalThis.fetch;
  Object.defineProperty(globalThis, "navigator", { value: { onLine: false }, configurable: true });
  let calls = 0;
  globalThis.fetch = async () => { calls += 1; throw new TypeError("Failed to fetch"); };
  try {
    await assert.rejects(() => getJSON("/api/trip/?from=317&to=338", { retries: 3 }), /offline|connection|network/i);
    assert.equal(calls, 1, "does not retry when navigator.onLine is false");
  } finally {
    globalThis.fetch = prevFetch;
    if (prevNav) Object.defineProperty(globalThis, "navigator", prevNav);
    else delete globalThis.navigator;
  }

  const mapSrc = fs.readFileSync(path.join(DIR, "map.js"), "utf8");
  assert.match(mapSrc, /function redraw\(\)\s*\{\s*if \(!map\) return;/);
  assert.match(mapSrc, /offline-backups/);
  assert.match(mapSrc, /offline\.savedList/);
  assert.match(mapSrc, /offline\.savedShort/);
  assert.match(mapSrc, /window\.addEventListener\("online"/);
});

test("all six supported languages have complete translation coverage and placeholder parity", () => {
  assert.deepEqual(Object.keys(LANGUAGES), ALL_LANGS);
  const enKeys = Object.keys(STRINGS[DEFAULT_LANG]);
  const varsOf = (text) => [...String(text).matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort();

  for (const lang of ALL_LANGS) {
    assert.ok(STRINGS[lang], `missing dictionary for ${lang}`);
    for (const key of enKeys) {
      const value = STRINGS[lang][key];
      assert.equal(typeof value, "string", `${lang}.${key} must be a string`);
      if (STRINGS[DEFAULT_LANG][key].trim().length > 0) {
        assert.ok(value.trim().length > 0, `${lang}.${key} must be non-empty`);
      }
      assert.deepEqual(varsOf(value), varsOf(STRINGS[DEFAULT_LANG][key]), `placeholder mismatch for ${lang}.${key}`);
    }
  }

  const { document } = parseHTML("<!doctype html><html><body><h1 data-i18n='plan.title'></h1><span data-i18n='offline.savedShort'></span></body></html>");
  const prevLang = getLang();
  try {
    for (const lang of ALL_LANGS) {
      setLang(lang);
      applyStaticText(document);
      assert.equal(document.documentElement.lang, lang === "zh" ? "zh-Hans" : lang);
      assert.equal(document.querySelector("h1").textContent, t("plan.title"));
      assert.equal(document.querySelector("span").textContent, t("offline.savedShort"));
      assert.equal(resolveInitialLang(`?lang=${lang}`, memStorage()), lang);
    }
  } finally {
    setLang(prevLang);
  }
});

test("accessibility display settings and navigation settings apply, persist, and reset cleanly", () => {
  const { document, window } = parseHTML('<!doctype html><html><head><meta name="theme-color" content=""></head><body><details id="a11y-menu"></details></body></html>');
  const store = memStorage();
  const prevDoc = globalThis.document;
  const prevWin = globalThis.window;
  const prevStore = globalThis.localStorage;
  const prevEvent = globalThis.Event;
  const prevCustomEvent = globalThis.CustomEvent;
  globalThis.document = document;
  globalThis.window = window;
  globalThis.localStorage = store;
  globalThis.Event = window.Event;
  globalThis.CustomEvent = window.CustomEvent;
  try {
    for (const size of TEXT_SIZES) {
      for (const theme of THEMES) {
        for (const contrast of [false, true]) {
          applySettings({ text: size, theme, contrast });
          assert.equal(document.documentElement.classList.contains("a11y-large"), size === "large");
          assert.equal(document.documentElement.classList.contains("a11y-larger"), size === "larger");
          assert.equal(document.documentElement.classList.contains("a11y-contrast"), contrast);
          if (theme === "auto") assert.equal(document.documentElement.dataset.theme, undefined);
          else assert.equal(document.documentElement.dataset.theme, theme);
        }
      }
    }
    resetSettings(null);
    assert.equal(document.documentElement.classList.contains("a11y-large"), false);
    assert.equal(document.documentElement.classList.contains("a11y-larger"), false);
    assert.equal(document.documentElement.classList.contains("a11y-contrast"), false);
    assert.equal(document.documentElement.dataset.theme, undefined);

    saveNavSettings({ units: "metric", speed: "slow", orientation: "heading", reroute: false, stepFree: true, look: "dark", voice: false });
    const updated = navSettings();
    assert.equal(updated.units, "metric");
    assert.equal(updated.speed, "slow");
    assert.equal(updated.orientation, "heading");
    assert.equal(updated.reroute, false);
    assert.equal(updated.stepFree, true);
    assert.equal(updated.look, "dark");
    assert.equal(updated.voice, false);

    const reset = resetNavSettings();
    assert.equal(reset.stepFree, false);
    assert.equal(reset.voice, true);
    assert.equal(reset.orientation, "north");
  } finally {
    globalThis.document = prevDoc;
    globalThis.window = prevWin;
    globalThis.localStorage = prevStore;
    globalThis.Event = prevEvent;
    globalThis.CustomEvent = prevCustomEvent;
  }
});
