import { test } from "node:test";
import assert from "node:assert/strict";
// Imported directly: if a module fails to load, these tests fail rather than skip.
import { nycFerryPopup, NYC_FERRY_MAX_AGE } from "./nycferry-text.js";
import { t } from "./i18n.js";

const clock = (epoch) => `@${epoch}`;
const T0 = 1800000000;
const DATA = { covers_today: true, fetched_at: T0, routes: { "NYCF-ER": { name: "East River" } } };
const boat = (at) => ({ route: "NYCF-ER", toward: "East 34th Street", at });
const LANDING = { name: "Wall St/Pier 11", accessible: true, next: [boat(T0 + 30)] };
// The epochs of the boats a popup shows.
const times = (lines) => lines.flatMap((l) => [...l.matchAll(/@(\d+)/g)].map((m) => Number(m[1])));

test("a landing lists its next scheduled boats", () => {
  const lines = nycFerryPopup(LANDING, DATA, clock, T0);
  assert.equal(lines[0], "Wall St/Pier 11");
  assert.equal(lines.length, 4);
  assert.deepEqual(times(lines), [T0 + 30]);
});

test("no times from a timetable that doesn't cover today", () => {
  const lines = nycFerryPopup(LANDING, { ...DATA, covers_today: false }, clock, T0);
  assert.equal(lines.length, 3);
  assert.deepEqual(times(lines), []);
});

test("a boat that has left drops off at display time", () => {
  const landing = { ...LANDING, next: [boat(T0 + 30), boat(T0 + 900)] };
  assert.deepEqual(times(nycFerryPopup(landing, DATA, clock, T0)), [T0 + 30, T0 + 900]);
  assert.deepEqual(times(nycFerryPopup(landing, DATA, clock, T0 + 120)), [T0 + 900]);
});

test("when every boat sent has left, a full list doesn't claim there are no more", () => {
  const full = { ...LANDING, next: [boat(T0 + 10), boat(T0 + 20), boat(T0 + 30)] };
  const lines = nycFerryPopup(full, DATA, clock, T0 + 60);
  assert.deepEqual(times(lines), []);
  assert.ok(lines.includes(t("nycferry.checking")));
  assert.ok(!lines.includes(t("nycferry.noneToday")));
  // A short list was the whole rest of the day, so "no more today" is true.
  const short = nycFerryPopup({ ...LANDING, next: [boat(T0 + 10)] }, DATA, clock, T0 + 60);
  assert.ok(short.includes(t("nycferry.noneToday")));
});

test("times expire when the fetch is too old, failed or never happened", () => {
  const landing = { ...LANDING, next: [boat(T0 + 3600)] };
  assert.deepEqual(times(nycFerryPopup(landing, DATA, clock, T0 + NYC_FERRY_MAX_AGE)), [T0 + 3600]);
  for (const [data, now] of [[DATA, T0 + NYC_FERRY_MAX_AGE + 1], [{ ...DATA, failed: true }, T0], [{ ...DATA, fetched_at: undefined }, T0]]) {
    const lines = nycFerryPopup(landing, data, clock, now);
    assert.deepEqual(times(lines), []);
    assert.ok(lines.includes(t("nycferry.timesExpired")));
  }
});

// ---------- the layer, with a fake Leaflet, fetch, timers and clock ----------

const markers = [];
function fakeItem(isMarker) {
  const self = { popup: null, open: false, content: null,
    bindTooltip() { return self; }, bindPopup(fn) { self.popup = fn; return self; },
    isPopupOpen() { return self.open; }, setPopupContent(c) { self.content = c; return self; } };
  if (isMarker) markers.push(self);
  return self;
}
const fakeElement = () => {
  const node = { children: [], textContent: "", className: "", style: {}, append(...c) { node.children.push(...c); } };
  return node;
};
globalThis.window ??= globalThis;
window.L = {
  layerGroup() {
    const items = [];
    return { addLayer(x) { items.push(x); }, clearLayers() { items.length = 0; }, getLayers() { return items; }, addTo() {}, remove() {} };
  },
  polyline: () => fakeItem(false),
  circleMarker: () => fakeItem(true),
};
globalThis.document ??= { createElement: fakeElement, documentElement: { lang: "en" }, addEventListener() {},
  querySelector() { return null; }, querySelectorAll() { return []; } };
globalThis.localStorage ??= { getItem() { return null; }, setItem() {} };
const shown = (box) => times(box.children.map((c) => c.textContent));

test("the layer re-renders an open popup and drops times when a refetch fails", async () => {
  const { createNycFerryLayer } = await import("./map-layers.js");
  let now = T0;
  let up = true;
  const reply = { ok: true, covers_today: true, routes: { "NYCF-ER": { name: "East River" } }, lines: {},
    landings: [{ id: "87", name: "Wall St/Pier 11", lat: 40.7, lon: -74, accessible: true, next: [boat(T0 + 30), boat(T0 + 900)] }] };
  globalThis.fetch = async () => (up ? { ok: true, json: async () => reply } : { ok: false });
  const timers = [];
  const stopped = [];
  const layer = createNycFerryLayer({}, clock, { now: () => now, every: (fn, ms) => (timers.push([fn, ms]), timers.length), stop: (id) => stopped.push(id) });
  layer.set(true);
  await layer.refresh();
  assert.deepEqual(timers.map(([, ms]) => ms).sort(), [30000, 60000]);
  assert.equal(markers.length, 1);
  const marker = markers[0];
  assert.deepEqual(shown(marker.popup()), [T0 + 30, T0 + 900]);

  // The rider opens the popup; two minutes later the 30 s tick drops the boat that has left.
  marker.open = true;
  now = T0 + 120;
  layer.tick();
  assert.deepEqual(shown(marker.content), [T0 + 900]);

  // A failed refetch keeps the landing (no redraw) but shows no times, even inside the open popup.
  up = false;
  await layer.refresh();
  assert.equal(markers.length, 1);
  assert.deepEqual(shown(marker.content), []);
  assert.ok(marker.content.children.some((c) => c.textContent === t("nycferry.timesExpired")));

  // Switching off stops both timers; back on after the failure still shows no old times.
  layer.set(false);
  assert.equal(stopped.length, 2);
  layer.set(true);
  assert.deepEqual(shown(marker.popup()), []);
  layer.set(false);
});
