// N9: with no walking route from the server, navigation draws and says nothing it can't stand behind. A walk over a
// bridge (City Island, Fort Lee) used to become a straight line across the water whenever the router was down.
// Drives the real navigation screen with a fake DOM, map, clock, GPS and voice.
import test, { beforeEach, afterEach, mock } from "node:test";
import assert from "node:assert/strict";

// ---------- just enough DOM ----------
function fakeNode(tag = "div") {
  const listeners = {};
  const classes = new Set();
  const node = {
    tag, children: [], dataset: {}, attrs: {}, hidden: false, open: false, offsetHeight: 0, own: "",
    style: { setProperty() {}, removeProperty() {} },
    classList: {
      add: (...c) => c.forEach((x) => classes.add(x)), remove: (...c) => c.forEach((x) => classes.delete(x)),
      contains: (c) => classes.has(c),
      toggle: (c, on = !classes.has(c)) => { if (on) classes.add(c); else classes.delete(c); return on; },
    },
    get className() { return [...classes].join(" "); },
    set className(v) { classes.clear(); String(v).split(/\s+/).filter(Boolean).forEach((c) => classes.add(c)); },
    get textContent() { return node.own + node.children.map((c) => c.textContent ?? String(c)).join(" "); },
    set textContent(v) { node.own = String(v ?? ""); node.children = []; },
    get childNodes() { return node.children; },
    setAttribute(k, v) { node.attrs[k] = String(v); }, getAttribute: (k) => node.attrs[k] ?? null, removeAttribute(k) { delete node.attrs[k]; },
    append(...n) { node.children.push(...n); }, prepend(...n) { node.children.unshift(...n); },
    appendChild(n) { node.children.push(n); return n; },
    replaceChildren(...n) { node.own = ""; node.children = n; }, remove() {},
    addEventListener(type, fn) { (listeners[type] ||= []).push(fn); }, removeEventListener() {},
    click() { (listeners.click || []).forEach((fn) => fn({ preventDefault() {} })); },
    querySelector: () => fakeNode(), querySelectorAll: () => [],
  };
  return node;
}
const walkTree = (node, visit) => { visit(node); (node.children || []).forEach((c) => typeof c === "object" && walkTree(c, visit)); };
function press(root, label) {
  let found = null;
  walkTree(root, (n) => { if (n.tag === "button" && n.textContent.includes(label)) found = n; });
  assert.ok(found, `no button "${label}"`);
  found.click();
}
/** A Leaflet stand-in: every method answers with the same object, so calls can be chained. */
const chain = (known = {}) => { const p = new Proxy(() => p, { get: (_, k) => (k in known ? known[k] : k === "then" ? undefined : p), apply: () => p }); return p; };

const body = fakeNode("body");
const windowEvents = {};
const saved = new Map();
const store = { getItem: (k) => saved.get(k) ?? null, setItem: (k, v) => saved.set(k, String(v)), removeItem: (k) => saved.delete(k) };
let spoken = [];
let gps = null;
let answer = null; // (url) => {status, body}, or throws as a dropped connection does
let asked = 0;
class Utterance { constructor(text) { this.text = text; } }
const synth = { speaking: false, pending: false, paused: false, getVoices: () => [], resume() {}, cancel() {},
  speak(u) { spoken.push(u.text); setTimeout(() => u.onend?.(), 1000); } };
const define = (name, value) => Object.defineProperty(globalThis, name, { value, configurable: true, writable: true });
define("document", { body, documentElement: fakeNode("html"), visibilityState: "visible", createElement: fakeNode, addEventListener() {}, removeEventListener() {},
  createTextNode: (textContent) => ({ textContent }), querySelector: () => null, querySelectorAll: () => [], getElementById: () => null });
define("window", { addEventListener(type, fn) { (windowEvents[type] ||= new Set()).add(fn); }, removeEventListener(type, fn) { windowEvents[type]?.delete(fn); }, dispatchEvent() {},
  innerWidth: 390, innerHeight: 844, speechSynthesis: synth, SpeechSynthesisUtterance: Utterance, location: { href: "" }, matchMedia: () => ({ matches: false, addEventListener() {} }) });
define("localStorage", store);
define("sessionStorage", store);
define("navigator", { onLine: true, language: "en-US", languages: ["en-US"], geolocation: { watchPosition(ok) { gps = ok; return 1; }, clearWatch() {} } });
define("requestAnimationFrame", (fn) => fn());
define("fetch", async (url) => {
  if (!String(url).includes("/api/walk/")) throw new Error("not in this test");
  asked += 1;
  const { status, body: data } = answer(String(url));
  return { ok: status === 200, status, headers: { get: () => null }, json: async () => data };
});

const { startNavigation } = await import("./nav-live.js");

// What the server says (walking.py): a refusal across water, a dropped connection, its own on-land estimate, a street route.
const refused = () => ({ status: 503, body: { error: "crosses water", across_water: true } });
const dropped = () => { throw new TypeError("Failed to fetch"); };
const estimate = () => ({ status: 200, body: { estimated: true, source: "estimate", distance_m: 700, duration_s: 520, geometry: [], steps: [] } });
const routed = (walk) => () => {
  const mid = [(walk.from.lat + walk.to.lat) / 2 + 0.002, (walk.from.lon + walk.to.lon) / 2];
  return { status: 200, body: { estimated: false, distance_m: 3100, duration_s: 2400, geometry: [[walk.from.lat, walk.from.lon], mid, [walk.to.lat, walk.to.lon]],
    steps: [{ type: "depart", modifier: "", name: "Bridge path", at: [walk.from.lat, walk.from.lon] }, { type: "turn", modifier: "left", name: "Shore Rd", at: mid },
      { type: "arrive", modifier: "", name: "", at: [walk.to.lat, walk.to.lon] }] } };
};

// Each test walks between slightly different points: walk.js keeps good answers for the life of the page.
let nth = 0;
const at = (lat, lon, name, id) => ({ lat: lat + nth * 1e-5, lon, name, ...(id ? { id } : {}) });
const PLACES = {
  "City Island to Pelham Bay Park": () => ({ from: at(40.8468, -73.7868, "City Island"), to: at(40.8526, -73.8282, "Pelham Bay Park", "601") }),
  "Pelham Bay Park to City Island": () => ({ from: at(40.8526, -73.8282, "Pelham Bay Park", "601"), to: at(40.8468, -73.7868, "City Island") }),
  "Fort Lee to 175 St": () => ({ from: at(40.8510, -73.9660, "Fort Lee"), to: at(40.8472, -73.9398, "175 St", "146") }),
  "175 St to Fort Lee": () => ({ from: at(40.8472, -73.9398, "175 St", "146"), to: at(40.8510, -73.9660, "Fort Lee") }),
};
const door = { lat: 40.8525, lon: -73.8280, corner: "NW", streets: "Bruckner Blvd & Westchester Av", kind: "stairs" };

let nav = null;
let drawn = []; // every line put on the map
beforeEach(() => {
  mock.timers.enable({ apis: ["setTimeout", "setInterval", "Date"], now: 1_767_000_000_000 });
  nth += 1; spoken = []; gps = null; asked = 0; body.children = []; drawn = []; saved.clear(); navigator.onLine = true;
});
afterEach(() => { nav?.stop(); nav = null; mock.timers.reset(); });

const settle = async () => { for (let i = 0; i < 20; i += 1) await Promise.resolve(); };
async function pass(seconds) { for (let s = 0; s < seconds; s += 1) { mock.timers.tick(1000); await settle(); } }
async function navigate(walk, routes) {
  nth += 1;
  const map = chain({ getZoom: () => 17, getContainer: () => fakeNode() });
  const L = chain({ polyline: (points) => { drawn.push(points); return chain(); } });
  nav = startNavigation({ map, L, option: { legs: [{ kind: "walk", ...walk, minutes: 52, final: true }] }, from: null, to: null, routes, onEnd() {}, onReplan() {} });
  await pass(5); // the page asks twice before it gives up
}
const lines = () => drawn.filter((points) => points?.length > 1);
function assertHonest(walk) {
  assert.deepEqual(lines(), [], "no line on the map");
  assert.equal(nav.state().route, null);
  assert.match(body.textContent, /Walking directions aren't available right now/);
  assert.match(body.textContent, new RegExp(`Walk to ${walk.to.name}`));
  assert.match(body.textContent, /Try again/);
  assert.doesNotMatch(body.textContent, /Approximate direction/);
}

for (const [name, points] of Object.entries(PLACES)) {
  test(`${name}, refused by the server: no line, an honest message, and the destination`, async () => {
    const walk = points();
    answer = refused;
    await navigate(walk);
    assertHonest(walk);
  });
  test(`${name}, connection dropped: the browser can't know it's a bridge, so no line either`, async () => {
    const walk = points();
    answer = dropped;
    navigator.onLine = false;
    await navigate(walk);
    assertHonest(walk);
  });
}

test("the entrance to use is still shown, and no turn is spoken, with GPS coming in", async () => {
  const walk = { ...PLACES["City Island to Pelham Bay Park"](), entrance: door };
  answer = refused;
  await navigate(walk);
  for (let i = 0; i < 10; i += 1) {
    gps({ coords: { latitude: walk.from.lat, longitude: walk.from.lon - i * 1e-4, accuracy: 8, speed: 1.3, heading: null }, timestamp: Date.now() });
    await pass(2);
  }
  assertHonest(walk);
  assert.match(body.textContent, /Bruckner Blvd & Westchester Av/);
  assert.deepEqual(spoken.filter((s) => !s.startsWith("Starting")), []);
});

test("Try again: still refused twice, then the real route over the bridge", async () => {
  const walk = PLACES["Fort Lee to 175 St"]();
  answer = refused;
  await navigate(walk);
  for (let i = 0; i < 2; i += 1) {
    const before = asked;
    press(body, "Try again");
    assert.match(body.textContent, /Finding|Loading|walking route/i);
    await pass(5);
    assert.ok(asked > before, "asked the server again");
    assertHonest(walk);
  }
  answer = routed(walk);
  press(body, "Try again");
  await pass(2);
  assert.equal(nav.state().verified, true);
  assert.equal(nav.state().route.geometry.length, 3);
  assert.doesNotMatch(body.textContent, /aren't available/);
  assert.ok(lines().every((points) => points.length === 3), "only the real route was drawn");
});

test("back online: the route is asked for again without a tap", async () => {
  const walk = PLACES["City Island to Pelham Bay Park"]();
  answer = dropped;
  navigator.onLine = false;
  await navigate(walk);
  assertHonest(walk);
  answer = routed(walk);
  navigator.onLine = true;
  windowEvents.online.forEach((fn) => fn());
  await pass(2);
  assert.equal(nav.state().verified, true);
});

test("a routed walk over a bridge is drawn as before", async () => {
  const walk = PLACES["175 St to Fort Lee"]();
  answer = routed(walk);
  await navigate(walk);
  assert.equal(nav.state().verified, true);
  assert.ok(lines().length);
});

test("a checked route saved earlier is still used when the server refuses", async () => {
  const walk = PLACES["City Island to Pelham Bay Park"]();
  const kept = routed(walk)().body;
  answer = refused;
  await navigate(walk, { 0: kept });
  assert.equal(nav.state().verified, true);
  assert.match(body.textContent, /last checked route/);
});

// JFK: the server says no walking path exists (404), which isn't an outage: a copy saved before that rule doesn't count.
const noPath = () => ({ status: 404, body: { error: "no walking path", no_walk: true } });
const JFK = { "Terminal 4 to Howard Beach": () => ({ from: at(40.6441, -73.7822, "Terminal 4"), to: at(40.6605, -73.8302, "Howard Beach", "198") }),
  "Howard Beach to Terminal 4": () => ({ from: at(40.6605, -73.8302, "Howard Beach", "198"), to: at(40.6441, -73.7822, "Terminal 4") }) };
for (const [name, points] of Object.entries(JFK)) {
  test(`${name}, no walking path: a route saved earlier is dropped, on screen and in storage`, async () => {
    const walk = points();
    answer = noPath;
    await navigate(walk, { 0: routed(walk)().body });
    assertHonest(walk);
    assert.equal(asked, 1, "a final answer isn't asked for twice");
    assert.ok([...saved.values()].every((v) => !v.includes('"geometry"')), "no saved geometry left");
  });
}

const MIDTOWN = () => ({ from: at(40.7527, -73.9772, "Grand Central"), to: at(40.7560, -73.9860, "Times Sq") });
test("same land: the server's own estimate is still a labelled straight guide", async () => {
  answer = estimate;
  await navigate(MIDTOWN());
  assert.equal(nav.state().route.estimated, true);
  assert.match(body.textContent, /Approximate direction only/);
});

test("off a straight guide with the connection gone: the guide is dropped, not redrawn from a guess", async () => {
  const walk = MIDTOWN();
  answer = estimate;
  await navigate(walk);
  answer = dropped;
  drawn = [];
  for (let i = 0; i < 12; i += 1) {
    gps({ coords: { latitude: walk.from.lat - 0.002, longitude: walk.from.lon - i * 2e-5, accuracy: 8, speed: 1.3, heading: null }, timestamp: Date.now() });
    await pass(2);
  }
  assertHonest(walk);
});
