import test from "node:test";
import assert from "node:assert/strict";
import { LANGUAGES, STRINGS } from "./i18n.js";

function memoryStorage() {
  const data = new Map();
  return {
    getItem: (k) => (data.has(k) ? data.get(k) : null),
    setItem: (k, v) => data.set(k, String(v)),
    removeItem: (k) => data.delete(k),
  };
}

test("a11y.reset exists in all six supported languages", () => {
  for (const lang of Object.keys(LANGUAGES)) {
    assert.ok(STRINGS[lang]["a11y.reset"], `${lang} has a11y.reset`);
  }
});

test("saveNavSettings and resetNavSettings keep nyc-transit-prefs stepFree in sync", async () => {
  const prevStorage = globalThis.localStorage;
  const store = memoryStorage();
  globalThis.localStorage = store;
  try {
    const { navSettings, resetNavSettings, saveNavSettings } = await import("./nav-settings.js");
    saveNavSettings({ stepFree: true, speed: "slow", voice: false });
    assert.equal(navSettings().stepFree, true);
    assert.equal(JSON.parse(store.getItem("nyc-transit-prefs")).stepFree, true);
    assert.equal(navSettings().voice, false);

    const reset = resetNavSettings();
    assert.equal(reset.stepFree, false);
    assert.equal(reset.speed, "normal");
    assert.equal(reset.voice, true);
    assert.equal(JSON.parse(store.getItem("nyc-transit-prefs")).stepFree, false);
  } finally {
    globalThis.localStorage = prevStorage;
  }
});

test("resetSettings clears nyc-transit-a11y and resets documentElement classes", async () => {
  const prevStorage = globalThis.localStorage;
  const prevDoc = globalThis.document;
  const store = memoryStorage();
  store.setItem("nyc-transit-a11y", JSON.stringify({ text: "larger", contrast: true, theme: "dark" }));
  const classes = new Set(["a11y-larger", "a11y-contrast"]);
  const root = {
    dataset: { theme: "dark" },
    classList: { toggle: (c, on) => (on ? classes.add(c) : classes.delete(c)) },
  };
  let themeEvents = 0;
  globalThis.localStorage = store;
  globalThis.document = {
    documentElement: root,
    querySelector: () => null,
    getElementById: () => null,
    dispatchEvent: (e) => { if (e.type === "themechange") themeEvents += 1; },
  };
  try {
    const { resetSettings } = await import("./a11y.js");
    resetSettings(null);
    assert.equal(store.getItem("nyc-transit-a11y"), null);
    assert.equal(classes.has("a11y-larger"), false);
    assert.equal(classes.has("a11y-contrast"), false);
    assert.equal("theme" in root.dataset, false);
    assert.equal(themeEvents, 1);
  } finally {
    globalThis.localStorage = prevStorage;
    globalThis.document = prevDoc;
  }
});

test("resolveInitialStepFree honors legacy nav-only state and explicit URL overrides", async () => {
  const { resolveInitialStepFree } = await import("./nav-settings.js");
  // Legacy nav-only state: nyc-transit-prefs has false/unset, nyc-transit-nav-settings has true
  assert.equal(resolveInitialStepFree(new URLSearchParams(""), false, true), true);
  assert.equal(resolveInitialStepFree(new URLSearchParams(""), true, false), true);
  assert.equal(resolveInitialStepFree(new URLSearchParams(""), false, false), false);
  // Explicit URL overrides win in both directions
  assert.equal(resolveInitialStepFree(new URLSearchParams("step_free=0"), true, true), false);
  assert.equal(resolveInitialStepFree(new URLSearchParams("step_free=1"), false, false), true);
});
