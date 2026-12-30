// Navigation when things go wrong: after a ride, a reload, a lost connection or End (Claude Account 4's audit, N3 and
// N6-N8, #3 8174510348). N5 is in walk-estimate.test.mjs.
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
let liveBus = null; // what /api/bus-arrivals/ answers; may throw. Null: not in this test
class Utterance { constructor(text) { this.text = text; } }
const synth = { speaking: false, pending: false, paused: false, getVoices: () => [], resume() {}, cancel() {},
  speak(u) { spoken.push({ at: Date.now() / 1000, text: u.text }); setTimeout(() => u.onend?.(), 1000); } };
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
  if (String(url).includes("/api/bus-arrivals/") && liveBus) return { ok: true, status: 200, headers: { get: () => null }, json: async () => liveBus() };
  if (!String(url).includes("/api/walk/")) throw new Error("not in this test");
  asked += 1;
  const { status, body: data } = await answer(String(url));
  return { ok: status === 200, status, headers: { get: () => null }, json: async () => data };
});

const { startNavigation, savedNav } = await import("./nav-live.js");


const M_LAT = 111_195, M_LON = M_LAT * Math.cos((40.75 * Math.PI) / 180);
let area = 0; // every test walks somewhere else: walk.js keeps good answers for the life of the page
const pt = (east, north) => [40.70 + area * 0.004 + north / M_LAT, -73.99 + east / M_LON];
const place = (east, north, name, id) => { const [lat, lon] = pt(east, north); return { lat, lon, name, ...(id ? { id } : {}) }; };
/** A street route through these points (metres), one named street per part. */
function street(points, names) {
  const legs = points.slice(1).map((p, i) => Math.hypot(p[0] - points[i][0], p[1] - points[i][1]));
  const total = legs.reduce((a, b) => a + b, 0);
  return { estimated: false, distance_m: Math.round(total), duration_s: Math.round(total / 1.3), geometry: points.map((p) => pt(...p)),
    steps: [...legs.map((d, i) => ({ type: i ? "turn" : "depart", modifier: i ? "right" : "", name: names[i], distance_m: d, duration_s: d / 1.3, at: pt(...points[i]) })),
      { type: "arrive", modifier: "", name: "", distance_m: 0, duration_s: 0, at: pt(...points.at(-1)) }] };
}
const ok = (body) => ({ status: 200, body });
const estimate = () => ok({ estimated: true, source: "estimate", distance_m: 500, duration_s: 400, geometry: [], steps: [] });
const down = () => ({ status: 503, body: {} });

let nav = null;
beforeEach(() => {
  mock.timers.enable({ apis: ["setTimeout", "setInterval", "Date"], now: 1_767_000_000_000 });
  area += 1; spoken = []; gps = null; asked = 0; body.children = []; saved.clear(); navigator.onLine = true; liveBus = null;
});
afterEach(() => { nav?.stop(); nav = null; mock.timers.reset(); });
const settle = async () => { for (let i = 0; i < 30; i += 1) await Promise.resolve(); };
async function pass(seconds) { for (let s = 0; s < seconds; s += 1) { mock.timers.tick(1000); await settle(); } }
async function navigate(legs, extra = {}) {
  nav = startNavigation({ map: chain({ getZoom: () => 17, getContainer: () => fakeNode() }), L: chain(), option: { legs }, from: null, to: null, onEnd() {}, onReplan() {}, ...extra });
  await settle();
}
function fixAt(east, north, accuracy = 8) {
  const [latitude, longitude] = pt(east, north);
  gps({ coords: { latitude, longitude, accuracy, speed: 1.3, heading: null }, timestamp: Date.now() });
}
/** The instruction at the top; the page's "All steps" list always names the arrival. */
function banner() {
  let found = null;
  walkTree(body, (n) => { if (n.classList?.contains("nav-banner")) found = n; });
  return found.textContent;
}
const said = (words) => spoken.filter((s) => s.text.includes(words));
const FAR = 2500; // where the ride ends, metres north
const EXIT_WALK = () => street([[0, FAR], [150, FAR], [150, FAR - 300], [0, FAR - 300]], ["W 72 St", "Columbus Av", "W 69 St"]);
const FIRST_WALK = () => street([[0, 0], [0, 300]], ["8 Av"]);
/** Walk to the train, ride `minutes`, walk from the exit. Stages: walk 0, board 1, ride 2, walk 3. */
function trip(minutes = 20) {
  const depart = Date.now() / 1000 + 300;
  const stop = (i) => ({ id: `S${i}`, name: `Stop ${i}` });
  return [{ kind: "walk", from: place(0, 0, "Start"), to: place(0, 300, "Stop 0", "S0"), minutes: 4 },
    { kind: "ride", route: "A", direction: "N", toward: ["Uptown"], from: stop(0), to: stop(2), minutes, depart, arrive: depart + minutes * 60,
      stops: [0, 1, 2].map((i) => ({ ...stop(i), time: depart + i * minutes * 30 })) },
    { kind: "walk", from: place(0, FAR, "Stop 2", "S2"), to: place(0, FAR - 300, "Museum"), minutes: 8, final: true }];
}
/** Answers by where the walk starts: the exit walk or the first one. */
const bothWalks = (url) => ok(Number(new URL(url, "http://x").searchParams.get("from").split(",")[0]) > pt(0, FAR / 2)[0] ? EXIT_WALK() : FIRST_WALK());

// ---------- N3: leaving the train with a position from before the ride ----------
async function rideAndGetOff({ minutes = 20, fixBefore = [0, 280] } = {}) {
  answer = bothWalks;
  await navigate(trip(minutes), { stage: 2 });
  if (fixBefore) fixAt(...fixBefore);
  await pass(minutes * 60);
  press(body, "I got off");
  await pass(2);
  assert.equal(nav.state().index, 3);
}
test("N3: after a 20 minute ride without GPS, the exit walk starts at its first turn", async () => {
  await rideAndGetOff();
  assert.match(banner(), /Columbus Av|W 72 St/);
  assert.doesNotMatch(banner(), /Arrive at Museum/);
});
test("N3: ...and after a 3 minute ride", async () => {
  await rideAndGetOff({ minutes: 3 });
  assert.doesNotMatch(banner(), /Arrive at Museum/);
});
test("N3 guard: the first position after the ride is followed", async () => {
  await rideAndGetOff();
  for (let i = 0; i < 4; i += 1) { fixAt(20 + i * 3, FAR); await pass(2); }
  assert.match(banner(), /Columbus Av/);
});
test("N3 guard: with no position at all, the exit walk starts at its first turn", async () => {
  await rideAndGetOff({ fixBefore: null });
  assert.doesNotMatch(banner(), /Arrive at Museum/);
});
test("N3 guard: a walk with no ride before it follows the position it has", async () => {
  answer = bothWalks;
  await navigate(trip());
  for (let i = 0; i < 4; i += 1) { fixAt(0, 40 + i * 3); await pass(2); }
  assert.match(banner(), /Stop 0/);
});

// ---------- N6: the exit walk must survive a reload underground ----------
const STARTUP_S = 10;
test("N6: starting a trip saves the exit walk's streets too", async () => {
  answer = bothWalks;
  await navigate(trip());
  await pass(STARTUP_S);
  assert.ok(savedNav().routes[3]?.geometry.length > 1);
});
test("N6: page reloaded on the train, offline at the exit: real streets", async () => {
  answer = bothWalks;
  await navigate(trip());
  await pass(STARTUP_S);
  const kept = savedNav();
  nav.stop();
  // a reload empties the page's memory: walk somewhere the page hasn't asked about, with the saved routes
  navigator.onLine = false;
  answer = () => { throw new TypeError("offline"); };
  const legs = kept.option.legs.map((leg) => ({ ...leg, ...(leg.final ? { from: { ...leg.from, lat: leg.from.lat + 1e-4 } } : {}) }));
  await navigate(legs, { stage: 3, routes: kept.routes });
  await pass(5);
  assert.equal(nav.state().verified, true);
});
test("N6 guard: the walk you're on is saved", async () => {
  answer = bothWalks;
  await navigate(trip());
  await pass(STARTUP_S);
  assert.ok(savedNav().routes[0]?.geometry.length > 1);
});
test("N6 guard: an estimate is never saved as a street route", async () => {
  answer = estimate;
  await navigate(trip());
  await pass(STARTUP_S);
  assert.deepEqual(Object.keys(savedNav()?.routes || {}), []);
});
test("N6 guard: the exit walk failing doesn't stop the first one", async () => {
  answer = (url) => (bothWalks(url).body.steps[0].name === "8 Av" ? bothWalks(url) : down());
  await navigate(trip());
  await pass(STARTUP_S);
  assert.equal(nav.state().verified, true);
});

// ---------- N7: off the route with no connection ----------
const TURNING = () => street([[0, 0], [0, 100], [300, 100]], ["8 Av", "W 34 St"]);
/** Walk to just before the turn, lose the connection, then stand 60 m off the route. */
async function standOffRoute(seconds, { offline = true } = {}) {
  answer = () => ok(TURNING());
  await navigate([{ kind: "walk", from: place(0, 0, "Start"), to: place(300, 100, "Cafe"), minutes: 6, final: true }]);
  for (let t = 0; t < 60; t += 2) { fixAt(0, 20 + t); await pass(2); }
  if (offline) { navigator.onLine = false; answer = () => { throw new TypeError("offline"); }; }
  spoken = [];
  for (let t = 0; t < seconds; t += 2) { fixAt(-60, 90); await pass(2); }
}
test("N7: standing off the route offline for 2 minutes, the turn isn't said over and over", async () => {
  await standOffRoute(120);
  assert.ok(said("W 34 St").length <= 1, `said ${said("W 34 St").length} times`);
});
test("N7: ...nor \"off route\"", async () => {
  await standOffRoute(120);
  assert.ok(said("ff route").length <= 2, `said ${said("ff route").length} times`);
});
test("N7: back on the route and off it again: said again", async () => {
  await standOffRoute(30);
  for (let t = 0; t < 10; t += 2) { fixAt(0, 90); await pass(2); }
  spoken = [];
  for (let t = 0; t < 30; t += 2) { fixAt(-60, 90); await pass(2); }
  assert.equal(said("ff route").length, 1);
});
test("N7 guard: it is said at least once", async () => {
  await standOffRoute(40);
  assert.ok(said("ff route").length >= 1);
});
test("N7 guard: the checked route is kept", async () => {
  await standOffRoute(40);
  assert.equal(nav.state().verified, true);
});
test("N7 guard: with a connection, a new route is asked for and its first cue is said", async () => {
  await standOffRoute(0, { offline: false });
  const before = asked;
  answer = () => ok(street([[-60, 90], [-60, 140], [300, 140]], ["9 Av", "W 35 St"]));
  for (let t = 0; t < 30; t += 2) { fixAt(-60, 90); await pass(2); }
  assert.ok(asked > before);
  assert.ok(said("W 35 St").length >= 1);
});

// ---------- N8: a trip you ended stays ended ----------
/** Navigation whose walk answer is held back until release() is called. */
async function heldAnswer(result) {
  let release;
  const gate = new Promise((resolve) => { release = resolve; });
  answer = async () => { await gate; return result(); };
  await navigate([{ kind: "walk", from: place(0, 0, "Start"), to: place(0, 300, "Cafe"), minutes: 5, final: true }]);
  return async () => { release(); await settle(); await pass(3); };
}
test("N8: ended while the route is loading: nothing is saved when it arrives", async () => {
  const release = await heldAnswer(() => ok(FIRST_WALK()));
  nav.stop();
  await release();
  assert.equal(savedNav(), null);
});
test("N8: ended while rerouting: nothing is saved when the new route arrives", async () => {
  await standOffRoute(0, { offline: false });
  let release;
  const gate = new Promise((resolve) => { release = resolve; });
  answer = async () => { await gate; return ok(street([[-60, 90], [-60, 140], [300, 140]], ["9 Av", "W 35 St"])); };
  for (let t = 0; t < 14; t += 2) { fixAt(-60, 90); await pass(2); }
  nav.stop();
  spoken = [];
  release();
  await settle();
  await pass(5);
  assert.equal(savedNav(), null);
  assert.deepEqual(spoken, [], "and nothing is said");
});
test("N8 guard: ended while loading, then the router fails: nothing is saved", async () => {
  const release = await heldAnswer(() => ({ status: 400, body: {} }));
  nav.stop();
  await release();
  assert.equal(savedNav(), null);
});
test("N8 guard: ended normally: nothing is saved", async () => {
  answer = bothWalks;
  await navigate(trip());
  await pass(2);
  nav.stop();
  assert.equal(savedNav(), null);
});
test("N8 guard: while it's running, the trip is saved", async () => {
  const release = await heldAnswer(() => ok(FIRST_WALK()));
  await release();
  assert.ok(savedNav());
});

// ---------- After the bus schedule ends (2 Jan 2027): bus times borrowed from an earlier week ----------
/** Waiting at the stop for a bus planned to leave in `leavesInMin`. */
async function waitForBus(leavesInMin, more = {}) {
  const depart = Date.now() / 1000 + leavesInMin * 60;
  const stop = (i) => ({ id: `B${i}`, name: `Stop ${i}`, time: depart + i * 240 });
  await navigate([{ kind: "ride", mode: "bus", route: "M15", direction: "0", toward: ["South Ferry"], from: stop(0), to: stop(2), minutes: 8,
    depart, arrive: depart + 480, stops: [0, 1, 2].map(stop), ...more }]);
}
const BORROWED = { schedule_outdated: true };

test("borrowed bus times: shown as an estimate, not a countdown", async () => {
  await waitForBus(5, BORROWED);
  assert.match(banner(), /Bus around .+\(estimated\)/);
  assert.doesNotMatch(banner(), /Bus in \d+ min/);
  assert.match(banner(), /estimates from an earlier week/);
});
test("borrowed bus times: never \"2 minutes away\", \"arriving now\" or \"has left\"", async () => {
  await waitForBus(5, BORROWED);
  for (let min = 0; min < 20; min += 1) {
    await pass(60);
    assert.doesNotMatch(banner(), /arriving now|has left/, `${min + 1} min in`);
  }
  assert.deepEqual([...said("minutes away"), ...said("has left")], []);
});
test("borrowed bus times: \"I'm on the bus\" and \"Missed it?\" still work", async () => {
  await waitForBus(5, BORROWED);
  await pass(9 * 60);
  assert.match(body.textContent, /Missed it\?/);
  press(body, "on the bus");
  await settle();
  assert.match(banner(), /Stop 2/);
  await pass(5 * 60);
  assert.ok(said("Stop 2").length, "told to get off");
});
const AT_LIVE_STOP = { ...BORROWED, from: { id: "B0", name: "Stop 0", bus_stop: "401234" } };
for (const [what, outage] of [["the live times stop answering", () => { throw new Error("503"); }], ["the feed has no live times", () => ({ live: false, minutes: [] })]]) {
  test(`borrowed bus times: once a live prediction has run out and ${what}, it's an estimate again`, async () => {
    liveBus = () => ({ live: true, minutes: [4] });
    await waitForBus(8, AT_LIVE_STOP);
    await pass(2);
    assert.match(banner(), /Bus in 4 min/, "a live time is counted down");
    liveBus = outage;
    await pass(5 * 60);
    const before = spoken.length;
    for (let min = 0; min < 15; min += 1) {
      assert.match(banner(), /Bus around .+\(estimated\)/);
      assert.doesNotMatch(banner(), /Bus in \d|arriving now|has left/);
      await pass(60);
    }
    assert.deepEqual(spoken.slice(before).filter((s) => /minutes away|has left/.test(s.text)), []);
    liveBus = () => ({ live: true, minutes: [8] });
    await pass(90);
    assert.match(banner(), /Bus in [78] min/, "live times are back");
  });
}
test("a live bus with borrowed times still says when it's near", async () => {
  liveBus = () => ({ live: true, minutes: [2] });
  await waitForBus(8, AT_LIVE_STOP);
  await pass(2);
  assert.equal(said("minutes away").length, 1);
});
test("guard: a real bus schedule still counts down, warns that it's near and that it has left", async () => {
  await waitForBus(5);
  assert.match(banner(), /Bus in 5 min/);
  await pass(4 * 60);
  assert.equal(said("minutes away").length, 1);
  await pass(8 * 60);
  assert.match(banner(), /has left/);
});
