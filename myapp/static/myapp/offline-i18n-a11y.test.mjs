import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { parseHTML } from "linkedom";

import { DEFAULT_LANG, LANGUAGES, STRINGS, applyStaticText, getLang, resolveInitialLang, setLang, t } from "./i18n.js";
import "./i18n-nav.js";
import "./i18n-lines.js";
import { SAVED_PLAN_MAX_AGE_MS, savePlan, savedPlan, savedPlans, savedPlanSuits } from "./trip.js";
import { cleanPlace } from "./places.js";
import { ROUTING_RULES_VERSION } from "./walk.js";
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

test("offline itinerary recovery: exact endpoint key for auto-recovery, savedPlans rules/endpoint list, fast fail, and online auto-refresh", async () => {
  const store = memStorage();
  const now = 1_800_000_000_000;
  const t1 = { lat: 40.6444, lon: -73.7894, name: "JFK Point A" };
  const t8 = { lat: 40.6455, lon: -73.7894, name: "JFK Point B" }; // 122.3 m away across classifier boundary
  const station317 = { id: "317", name: "Times Sq-42 St" };
  const stepFreePlan = { options: [{ minutes: 45, legs: [{ kind: "ride", mode: "subway", route: "A" }] }], step_free_request: true };

  savePlan(t1, station317, stepFreePlan, now, store);
  savePlan(station317, t1, stepFreePlan, now + 100, store);

  // Exact endpoints recover automatically under the same ROUTING_RULES_VERSION and stepFree flag.
  const exactOrigin = savedPlan({ lat: 40.6444, lon: -73.7894 }, station317, now + 60_000, store, { stepFree: true });
  assert.equal(exactOrigin?.saved_at, now);
  assert.equal(exactOrigin?.options?.[0]?.minutes, 45);
  const exactDest = savedPlan(station317, { lat: 40.6444, lon: -73.7894 }, now + 60_000, store, { stepFree: true });
  assert.equal(exactDest?.saved_at, now + 100);

  // Even 122.3 m proximity must NOT silently auto-restore for a different origin or destination endpoint.
  assert.equal(savedPlan(t8, station317, now + 60_000, store, { stepFree: true }), null, "origin mismatch must not auto-recover");
  assert.equal(savedPlan(station317, t8, now + 60_000, store, { stepFree: true }), null, "destination mismatch must not auto-recover");

  // Nearby plans remain explicitly selectable in savedPlans with their saved endpoints and current rules version.
  const listBeforeOld = savedPlans(now + 1000, store, { stepFree: true });
  assert.equal(listBeforeOld.length, 2);
  assert.equal(listBeforeOld[0].to?.lat, 40.6444);
  assert.equal(listBeforeOld[1].from?.lat, 40.6444);

  // savedPlans rejects expired entries, missing rules, and stale ROUTING_RULES_VERSION entries.
  savePlan({ id: "317", name: "Times Sq" }, { id: "164", name: "Grand Central" }, { options: [{ minutes: 6 }], step_free_request: true }, now - SAVED_PLAN_MAX_AGE_MS - 10, store);
  const raw = JSON.parse(store.getItem("nyc-transit-saved-plans"));
  raw.push({ key: JSON.stringify(["317", "119"]), at: now, from: station317, to: { id: "119", name: "1 Av" }, result: { options: [{ minutes: 12 }], step_free_request: true }, rules: ROUTING_RULES_VERSION - 1 });
  raw.push({ key: JSON.stringify(["119", "164"]), at: now, from: { id: "119", name: "1 Av" }, to: { id: "164", name: "Grand Central" }, result: { options: [{ minutes: 10 }], step_free_request: true } });
  store.setItem("nyc-transit-saved-plans", JSON.stringify(raw));

  const valid = savedPlans(now + 1000, store, { stepFree: true });
  assert.equal(valid.length, 2, "expired, older-rules, and rules-less saves are all excluded from savedPlans");
  assert.equal(savedPlan(station317, { id: "119" }, now + 1000, store), null, "older-rules save rejected by savedPlan");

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

test("step-free offline gate: ordinary and legacy saves are never offered or restored in step-free mode", () => {
  const store = memStorage();
  const now = 1_800_000_000_000;
  const timesSq = { id: "317", name: "Times Sq" };
  const firstAv = { id: "119", name: "1 Av" };
  const barclays = { id: "338", name: "Atlantic Av-Barclays Ctr" };

  // Case 1 & 2: ordinary plan saved, then step-free enabled (same trip or reopened with step_free=1).
  savePlan(timesSq, firstAv, { options: [{ minutes: 14 }], step_free_request: false }, now, store);
  assert.equal(savedPlan(timesSq, firstAv, now + 1000, store, { stepFree: true }), null);
  assert.equal(savedPlanSuits(savedPlan(timesSq, firstAv, now + 1000, store), { stepFree: true }), false);
  assert.equal(savedPlanSuits(savedPlan(timesSq, firstAv, now + 1000, store), { stepFree: false }), true);

  // Case 3 & 4: unverified legacy save (missing step_free_request) is also rejected in step-free mode and omitted from savedPlans backup list.
  const legacyKey = JSON.stringify(["317", "164"]);
  const existing = JSON.parse(store.getItem("nyc-transit-saved-plans"));
  existing.push({ key: legacyKey, at: now, from: timesSq, to: { id: "164", name: "Grand Central" }, result: { options: [{ minutes: 5 }] }, rules: ROUTING_RULES_VERSION });
  store.setItem("nyc-transit-saved-plans", JSON.stringify(existing));

  assert.equal(savedPlans(now + 1000, store, { stepFree: true }).length, 0, "no ordinary/legacy plan may enter step-free backup list or quick-pick hints");
  assert.equal(savedPlans(now + 1000, store, { stepFree: false }).length, 2, "ordinary mode still sees both saved plans");

  // Case 5: a plan saved from a step-free search passes both step-free and ordinary checks, and appears in filtered savedPlans.
  savePlan(timesSq, barclays, { options: [{ minutes: 24 }], step_free_request: true }, now + 500, store);
  const sfFiltered = savedPlans(now + 1000, store, { stepFree: true });
  assert.equal(sfFiltered.length, 1);
  assert.equal(sfFiltered[0].to?.id, "338");
  const sfRestored = savedPlan(timesSq, barclays, now + 1000, store, { stepFree: true });
  assert.equal(sfRestored?.step_free_request, true);
  assert.equal(savedPlanSuits(sfRestored, { stepFree: true }), true);
  assert.equal(savedPlanSuits(sfRestored, { stepFree: false }), true);

  // Case 6: map.js wires savedPlanSuits, neutral savedHere labels, and !tripOption / !tripFrom.savedHere online guards.
  const mapSrc = fs.readFileSync(path.join(DIR, "map.js"), "utf8");
  assert.match(mapSrc, /savedPlanSuits\(saved,\s*\{\s*stepFree\s*\}\)/);
  assert.match(mapSrc, /savedPlans\(Date\.now\(\),\s*globalThis\.localStorage,\s*\{\s*stepFree\s*\}\)/);
  assert.match(mapSrc, /savedPlanSuits\(savedPlan\(trip\.from,\s*trip\.to\),\s*\{\s*stepFree\s*\}\)/);
  assert.match(mapSrc, /savePlan\(tripFrom,\s*tripTo,\s*\{\s*\.\.\.result,\s*step_free_request:\s*stepFree\s*\}\)/);
  assert.match(mapSrc, /offline\.noStepFreeSaved/);
  assert.match(mapSrc, /offline\.savedLocation/);
  assert.match(mapSrc, /warn\.elevatorsUnavailable/);
  assert.match(mapSrc, /"trip-step-free"\)[\s\S]*renderQuickPicks\(\);\s*maybePlan\(\)/);
  assert.match(mapSrc, /!tripOption\s*&&\s*!navigation\s*&&\s*!tripFrom\.savedHere/);

  // Saving from live "My location" (here: true) strips here and "My location" name so backups never masquerade as live location.
  const hereOrigin = { here: true, lat: 40.6782, lon: -73.9442, name: "My location" };
  savePlan(hereOrigin, firstAv, { options: [{ minutes: 32 }], step_free_request: true }, now + 700, store);
  const savedHereEntry = savedPlans(now + 1000, store, { stepFree: true }).find((p) => p.to?.id === "119");
  assert.ok(savedHereEntry, "saved entry present");
  assert.equal(savedHereEntry.from?.here, undefined, "saved backup must never preserve here: true");
  assert.equal(savedHereEntry.from?.name, undefined, "saved backup must not store literal My location name");
  assert.equal(savedHereEntry.from?.savedHere, true);
  assert.equal(savedHereEntry.from?.lat, 40.6782);
  assert.equal(cleanPlace(savedHereEntry.from), null, "savedHere is not stored as a recent place");

  const prevLang = getLang();
  try {
    for (const lang of ALL_LANGS) {
      setLang(lang);
      assert.ok(t("offline.noStepFreeSaved").trim().length > 0, `${lang} offline.noStepFreeSaved present`);
      assert.ok(t("offline.savedLocation").trim().length > 0, `${lang} offline.savedLocation present`);
      assert.ok(t("warn.elevatorsUnavailable").trim().length > 0, `${lang} warn.elevatorsUnavailable present`);
    }
  } finally {
    setLang(prevLang);
  }
});
