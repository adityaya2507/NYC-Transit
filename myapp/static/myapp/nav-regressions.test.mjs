// N1 (Claude Account 4's audit, #3, 8174510348): board an earlier train than planned and "get off" was said after your
// stop (nav-live.js, journey.js). Also guards for off-route detection on sharp and fair GPS.
// They drive the real screens with a fake DOM, map, clock, GPS and voice.
import test, { beforeEach, afterEach, mock } from "node:test";
import assert from "node:assert/strict";

const START_MS = 1_767_000_000_000;
const MINUTE_S = 60;
const FIX_EVERY_S = 2;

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
const store = { getItem: () => null, setItem() {}, removeItem() {} };
let spoken = []; // [{at (epoch s), text}]
let gps = null;
let walkAnswer = null;
let walkRequests = 0;
class Utterance { constructor(text) { this.text = text; } }
const synth = { speaking: false, pending: false, paused: false, getVoices: () => [], resume() {}, cancel() {},
  speak(u) { spoken.push({ at: Date.now() / 1000, text: u.text }); setTimeout(() => u.onend?.(), 1000); } };
const define = (name, value) => Object.defineProperty(globalThis, name, { value, configurable: true, writable: true });
define("document", { body, documentElement: fakeNode("html"), visibilityState: "visible", createElement: fakeNode, addEventListener() {}, removeEventListener() {},
  createTextNode: (textContent) => ({ textContent }), querySelector: () => null, querySelectorAll: () => [], getElementById: () => null });
define("window", { addEventListener() {}, removeEventListener() {}, dispatchEvent() {}, innerWidth: 390, innerHeight: 844,
  speechSynthesis: synth, SpeechSynthesisUtterance: Utterance, location: { href: "" }, matchMedia: () => ({ matches: false, addEventListener() {} }) });
define("localStorage", store);
define("sessionStorage", store);
define("navigator", { onLine: true, language: "en-US", languages: ["en-US"], geolocation: { watchPosition(ok) { gps = ok; return 1; }, clearWatch() {} } });
define("requestAnimationFrame", (fn) => fn());
define("fetch", async (url) => {
  if (!String(url).includes("/api/walk/")) throw new Error("not in this test");
  walkRequests += 1;
  return { ok: true, status: 200, headers: { get: () => null }, json: async () => walkAnswer };
});

const { startNavigation } = await import("./nav-live.js");
const { runJourney } = await import("./journey.js");
const { boardedShift, tripAhead } = await import("./nav-core.js");

let open = null;
beforeEach(() => {
  mock.timers.enable({ apis: ["setTimeout", "setInterval", "Date"], now: START_MS });
  spoken = []; gps = null; walkRequests = 0; body.children = [];
});
afterEach(() => { open?.stop(); open = null; mock.timers.reset(); });

const settle = async () => { for (let i = 0; i < 20; i += 1) await Promise.resolve(); };
async function pass(seconds) { for (let s = 0; s < seconds; s += 1) { mock.timers.tick(1000); await settle(); } }
async function navigate(legs) {
  const map = chain({ getZoom: () => 17, getContainer: () => fakeNode() });
  open = startNavigation({ map, L: chain(), option: { legs }, from: null, to: null, onEnd() {}, onReplan() {} });
  await settle();
}

// ---------- N1: the train you boarded isn't the planned one ----------
const RIDE_MIN = 10;
const RIDE_STOPS = 5; // one every 2 minutes
const LAST_STOP_NEXT_MIN = RIDE_MIN - RIDE_MIN / RIDE_STOPS; // from here on, the next stop is yours
const place = (i) => ({ id: `S${i}`, name: `Stop ${i}` });

/** A ride planned to leave `leavesInMin` from now. */
function rideLeg(leavesInMin) {
  const depart = START_MS / 1000 + leavesInMin * MINUTE_S;
  return { kind: "ride", route: "A", direction: "N", toward: ["Uptown"], from: place(0), to: place(RIDE_STOPS), minutes: RIDE_MIN, depart, arrive: depart + RIDE_MIN * MINUTE_S,
    stops: Array.from({ length: RIDE_STOPS + 1 }, (_, i) => ({ ...place(i), time: depart + (i * RIDE_MIN * MINUTE_S) / RIDE_STOPS })) };
}
/** Board now, ride to the end, and say how many minutes after boarding "Next stop: yours" was spoken. */
async function nextStopCueAfterBoarding(leavesInMin) {
  await navigate([rideLeg(leavesInMin)]);
  const boarded = Date.now() / 1000;
  press(body, "on the train");
  await pass((RIDE_MIN + 12) * MINUTE_S);
  const cue = spoken.find((s) => s.text.includes("Next stop: Stop 5"));
  assert.ok(cue, "never told to get off");
  return (cue.at - boarded) / MINUTE_S;
}
const inTime = (min) => assert.ok(min >= LAST_STOP_NEXT_MIN - 0.5 && min < RIDE_MIN - 1, `"Next stop" ${min.toFixed(1)} min after boarding; the train arrives at ${RIDE_MIN}`);

test("navigation: the get-off alert comes before your stop on a train 8 minutes earlier than planned", async () => inTime(await nextStopCueAfterBoarding(8)));
test("navigation: ...and on one 3 minutes earlier", async () => inTime(await nextStopCueAfterBoarding(3)));
test("navigation: tapped 45 s before the planned train leaves, the alert waits for that train", async () => {
  const cue = await nextStopCueAfterBoarding(0.75);
  assert.ok(cue >= LAST_STOP_NEXT_MIN + 0.5 && cue < RIDE_MIN, `${cue.toFixed(1)} min after the tap`);
});
test("navigation guard: the get-off alert is on time on the planned train", async () => inTime(await nextStopCueAfterBoarding(0)));
test("navigation guard: ...and on one 5 minutes later than planned", async () => inTime(await nextStopCueAfterBoarding(-5)));

test("the shift: earlier trains count, a tap up to a minute early doesn't, and no times means none", () => {
  const leg = { depart: 1000 };
  assert.deepEqual([400, 939, 940, 999, 1000, 1300].map((now) => boardedShift(leg, now)), [-600, -61, 0, 0, 0, 300]);
  assert.equal(boardedShift({}, 1000), 0);
  assert.equal(boardedShift(undefined, 1000), 0);
});
test("an earlier train doesn't raise a false missed connection, and a real one still shows", () => {
  const change = { kind: "transfer", minutes: 10, change_minutes: 3 };
  const next = { kind: "ride", depart: 2000, arrive: 2600 };
  assert.deepEqual(tripAhead([change, next], 1200, { late: -480 }), { arrive: 2600, missed: null });
  assert.equal(tripAhead([change, next], 2400, { late: -480 }).missed, next);
});

/** Journey mode has no voice: the stops left on its card, `min` minutes after boarding. */
async function journeyCard(leavesInMin, min) {
  const box = fakeNode();
  open = runJourney(box, { option: { legs: [rideLeg(leavesInMin)], arrive_at: START_MS / 1000 + (leavesInMin + RIDE_MIN) * MINUTE_S }, onEnd() {}, onReroute() {} });
  press(box, "on the train");
  await pass(min * MINUTE_S);
  return box.children[0].textContent; // the card, not the timeline under it
}
test("journey mode: an earlier train counts its own stops, not the plan's", async () => {
  assert.match(await journeyCard(8, LAST_STOP_NEXT_MIN + 1), /Next stop: Stop 5/);
});
test("journey mode guard: the planned train counts its stops", async () => {
  assert.match(await journeyCard(0, LAST_STOP_NEXT_MIN + 1), /Next stop: Stop 5/);
});

// ---------- N2: weak GPS on the route ----------
const LAT = 40.75, LON = -73.99;
const M_PER_LAT = 111_195, M_PER_LON = M_PER_LAT * Math.cos((LAT * Math.PI) / 180);
const at = (east, north) => [LAT + north / M_PER_LAT, LON + east / M_PER_LON];
const WALK_M = 600;
const PACE_MS = 1.3;

const upTheAvenue = (t) => PACE_MS * t;
/**
 * Walk `seconds` up the avenue; the phone reads `east(t)` metres to the side and `north(t)` along it, at ±accuracy.
 * Returns when each new route was asked for (s).
 */
async function reroutesOnWalk({ accuracy, east, north = upTheAvenue, seconds = 180 }) {
  // A different street each time: walk.js remembers answers for the life of the page.
  const shift = (reroutesOnWalk.count = (reroutesOnWalk.count || 0) + 1) * 1000;
  const point = (e, n) => at(e + shift, n);
  const end = point(0, WALK_M);
  walkAnswer = { estimated: false, distance_m: WALK_M, duration_s: WALK_M / PACE_MS, geometry: [point(0, 0), end],
    steps: [{ type: "depart", modifier: "", name: "8 Av", at: point(0, 0) }, { type: "arrive", modifier: "", name: "", at: end }] };
  const spot = ([lat, lon], name) => ({ lat, lon, name });
  await navigate([{ kind: "walk", from: spot(point(0, 0), "Start"), to: spot(end, "Cafe"), minutes: 8, final: true }]);
  const asked = [];
  for (let t = 0; t < seconds; t += FIX_EVERY_S) {
    const [latitude, longitude] = point(east(t), 20 + north(t));
    const before = walkRequests;
    gps({ coords: { latitude, longitude, accuracy, speed: PACE_MS, heading: null }, timestamp: Date.now() });
    await pass(FIX_EVERY_S);
    if (walkRequests > before) asked.push(t);
  }
  return asked;
}
const TURN_AT_S = 40;
// Turns off the route at a right angle: from TURN_AT_S on, all the walking is sideways (Codex on #269).
const wrongTurn = { east: (t) => Math.max(0, t - TURN_AT_S) * PACE_MS, north: (t) => upTheAvenue(Math.min(t, TURN_AT_S)) };
/** Seconds from the wrong turn to the first new route; none may be asked for before the turn. */
async function noticedAfter(accuracy) {
  const asked = await reroutesOnWalk({ accuracy, ...wrongTurn });
  assert.ok(asked.length, "never rerouted");
  assert.ok(asked[0] >= TURN_AT_S, `rerouted at ${asked[0]} s, before the turn at ${TURN_AT_S} s`);
  return asked[0] - TURN_AT_S;
}

test("guard: sharp GPS on the route never reroutes", async () => {
  assert.deepEqual(await reroutesOnWalk({ accuracy: 10, east: () => 5 }), []);
});
const NOTICE_SHARP_S = 45;
const NOTICE_WEAK_S = 75; // without noise; a ceiling, not a target
test("guard: a real wrong turn on sharp GPS is noticed within 45 s", async () => {
  const s = await noticedAfter(10);
  assert.ok(s <= NOTICE_SHARP_S, `${s} s`);
});
test("guard: a real wrong turn at ±40 m is noticed within 75 s", async () => {
  const s = await noticedAfter(40);
  assert.ok(s <= NOTICE_WEAK_S, `${s} s`);
});
