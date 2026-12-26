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

// ---------- overlapping refreshes (Codex's review of fb5c18b) ----------

const REPLY = (next) => ({ ok: true, covers_today: true, routes: { "NYCF-ER": { name: "East River" } }, lines: {},
  landings: [{ id: "87", name: "Wall St/Pier 11", lat: 40.7, lon: -74, accessible: true, next }] });
// A fetch whose replies the test settles by hand, one deferred promise per request.
function deferredFetch() {
  const calls = [];
  globalThis.fetch = (url, options = {}) => new Promise((resolve, reject) => calls.push({ resolve, reject, signal: options.signal }));
  const ok = (body) => ({ ok: true, json: async () => body });
  return { calls, succeed: (i, body) => calls[i].resolve(ok(body)), fail: (i) => calls[i].resolve({ ok: false }), reject: (i) => calls[i].reject(new Error("network")) };
}
const settle = () => new Promise((r) => setImmediate(r));
function layerAt(clockRef) {
  const later = [];
  const layer = createLayer({}, clock, { now: () => clockRef.now, every: () => 0, stop() {},
    later: (fn, ms) => (later.push({ fn, ms, cleared: false }), later.length - 1), unlater: (id) => { if (later[id]) later[id].cleared = true; } });
  return { layer, later };
}
let createLayer;

test("a slow old success can't bring back times after a newer refresh failed", async () => {
  ({ createNycFerryLayer: createLayer } = await import("./map-layers.js"));
  const f = deferredFetch();
  const at = { now: T0 };
  const { layer } = layerAt(at);
  const before = markers.length;
  layer.set(true);                                  // a first good load, so the landing exists
  f.succeed(0, REPLY([boat(T0 + 900)]));
  await settle();
  const marker = markers[before];
  marker.open = true;
  const a = layer.refresh();                        // A starts at T0 and stalls
  at.now = T0 + 310;
  const b = layer.refresh();                        // B starts at T0+310 and fails
  assert.ok(f.calls[1].signal?.aborted, "starting B aborts A");
  f.fail(2);
  await b;
  assert.deepEqual(shown(marker.content), []);
  f.succeed(1, REPLY([boat(T0 + 900)]));            // A's old success arrives late
  await a;
  assert.deepEqual(shown(marker.content), [], "the superseded result is discarded");
  assert.deepEqual(shown(marker.popup()), []);
  layer.set(false);
});

test("a late failure can't erase a newer success", async () => {
  const f = deferredFetch();
  const at = { now: T0 };
  const { layer } = layerAt(at);
  const before = markers.length;
  layer.set(true);                                  // request A, held
  at.now = T0 + 10;
  const b = layer.refresh();                        // request B succeeds
  f.succeed(1, REPLY([boat(T0 + 900)]));
  await b;
  const marker = markers[before];
  assert.deepEqual(shown(marker.popup()), [T0 + 900]);
  f.reject(0);                                      // A fails afterwards
  await settle();
  assert.deepEqual(shown(marker.popup()), [T0 + 900]);
  // Times are dated from when B started: 300 s after T0+10 they still show, one second later they don't.
  at.now = T0 + 10 + NYC_FERRY_MAX_AGE;
  assert.deepEqual(shown(marker.popup()), [T0 + 900]);
  at.now += 1;
  assert.deepEqual(shown(marker.popup()), []);
  layer.set(false);
});

test("a request from before switching off and on again is discarded", async () => {
  const f = deferredFetch();
  const at = { now: T0 };
  const { layer } = layerAt(at);
  layer.set(true);                                  // A, held
  layer.set(false);
  assert.ok(f.calls[0].signal?.aborted, "switching off aborts A");
  layer.set(true);                                  // C, held
  f.succeed(0, REPLY([boat(T0 + 900)]));
  await settle();
  assert.equal(layer.count, 0, "nothing is drawn from A");
  f.succeed(1, REPLY([boat(T0 + 900)]));
  await settle();
  assert.equal(layer.count, 1);
  layer.set(false);
});

test("a stalled provider never has more than one request outstanding, and each one times out", async () => {
  const f = deferredFetch();
  const at = { now: T0 };
  const { layer, later } = layerAt(at);
  layer.set(true);
  for (let i = 0; i < 4; i++) layer.refresh();
  assert.equal(f.calls.length, 5);
  assert.equal(f.calls.filter((c) => !c.signal.aborted).length, 1);
  const live = later.filter((x) => !x.cleared);
  assert.equal(live.length, 1);
  assert.equal(live[0].ms, 30000);
  live[0].fn();                                     // the timeout fires
  assert.ok(f.calls[4].signal.aborted);
  layer.set(false);
});
