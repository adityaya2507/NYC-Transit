// R19: provider outage / no-result behaviour in the browser search box.
// Providers are mocked through fetch; no live calls. DOM via linkedom, as in
// place-search-keyboard.test.mjs. Kept in its own file so it does not collide
// with the MU-02/MU-03 test files.
import test from "node:test";
import assert from "node:assert/strict";
import { parseHTML } from "linkedom";

const { document, window } = parseHTML("<html><body></body></html>");
globalThis.document = document;
globalThis.window = window;
globalThis.getComputedStyle = window.getComputedStyle?.bind(window) || (() => ({ padding: "0px", font: "16px sans-serif" }));
globalThis.HTMLInputElement = window.HTMLInputElement;
globalThis.localStorage = {
  _m: new Map(),
  getItem(k) { return this._m.has(k) ? this._m.get(k) : null; },
  setItem(k, v) { this._m.set(k, String(v)); },
  removeItem(k) { this._m.delete(k); },
};
if (!window.HTMLElement.prototype.scrollIntoView) window.HTMLElement.prototype.scrollIntoView = () => {};

const { attachPlaceSearch, mergePlaces, photonSearch, searchPlaces, searchServer, simplifyPhoton } =
  await import("./place-search.js");

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const realFetch = globalThis.fetch;
const feature = (name, lat = 40.7644, lon = -73.9235) => ({
  geometry: { coordinates: [lon, lat] },
  properties: { name, state: "New York", city: "New York" },
});
const jsonResponse = (status, body) => ({ ok: status < 400, status, json: async () => body });

async function withFetch(fetchImpl, run) {
  const calls = [];
  globalThis.fetch = async (url, opts) => { calls.push(String(url)); return fetchImpl(String(url), opts); };
  try { return await run(calls); } finally { globalThis.fetch = realFetch; }
}

test("browser Photon failure modes all return [] after exactly one request, never throw", async () => {
  const scenarios = [
    ["429", () => jsonResponse(429, {})],
    ["500", () => jsonResponse(500, {})],
    ["malformed JSON", () => ({ ok: true, status: 200, json: async () => { throw new SyntaxError("bad"); } })],
    ["abort/timeout", () => { throw Object.assign(new Error("aborted"), { name: "AbortError" }); }],
    ["network error", () => { throw new TypeError("Failed to fetch"); }],
    ["features [null]", () => jsonResponse(200, { features: [null] })],
    ["features not an array", () => jsonResponse(200, { features: "nope" })],
    ["null body", () => jsonResponse(200, null)],
  ];
  for (const [name, impl] of scenarios) {
    await withFetch(impl, async (calls) => {
      assert.deepEqual(await photonSearch("astoria"), [], name);
      assert.equal(calls.length, 1, `${name}: exactly one Photon request, no retry`);
    });
  }
});

test("simplifyPhoton drops malformed features and keeps the valid ones", () => {
  assert.deepEqual(simplifyPhoton(null), []);
  assert.deepEqual(simplifyPhoton([]), []);
  assert.deepEqual(simplifyPhoton({ features: "nope" }), []);
  const out = simplifyPhoton({ features: [
    null,
    { geometry: { coordinates: "nope" }, properties: { name: "Bad Coords" } },
    { geometry: { coordinates: [-73.9235, 40.7644] }, properties: { name: 42 } },
    feature("Astoria Park"),
  ] });
  assert.deepEqual(out.map((p) => p.name), ["Astoria Park"]);
});

test("a malformed 200 from our own server is 'down', not a silent no-match", async () => {
  const bodies = [
    ["garbage body", () => ({ ok: true, status: 200, json: async () => { throw new SyntaxError("bad"); } })],
    ["null body", () => jsonResponse(200, null)],
    ["array body", () => jsonResponse(200, [])],
    ["results not an array", () => jsonResponse(200, { results: "nope", status: "ok" })],
    ["no results list", () => jsonResponse(200, { status: "ok" })],
  ];
  for (const [name, impl] of bodies) {
    await withFetch(impl, async () => {
      const data = await searchServer("/api/geocode/?q=astoria");
      assert.equal(data.problem, "down", name);
      assert.deepEqual(data.results, [], name);
    });
  }
  // And through searchPlaces that means exactly one browser Photon fallback.
  await withFetch((url) => (url.startsWith("/api/geocode/")
    ? jsonResponse(200, null)
    : jsonResponse(200, { features: [feature("Astoria Park")] })), async (calls) => {
    const { places, data } = await searchPlaces("astoria park");
    assert.equal(data.problem, "down");
    assert.deepEqual(places.map((p) => p.name), ["Astoria Park"]);
    assert.equal(calls.filter((u) => u.includes("photon.komoot.io")).length, 1);
  });
});

test("malformed server entries are filtered, never merged or pickable", async () => {
  const valid = { name: "Astoria Park", label: "Queens", lat: 40.7644, lon: -73.9235 };
  await withFetch(() => jsonResponse(200, { status: "ok", results: [
    valid,
    { name: "No Coordinates" },
    { lat: 40.76, lon: -73.92 },
    null,
    { name: 42, lat: 40.76, lon: -73.92 },
    { name: "   ", lat: 40.76, lon: -73.92 },
    { name: "String Coords", lat: "40.76", lon: "-73.92" },
  ] }), async () => {
    const data = await searchServer("/api/geocode/?q=astoria");
    assert.deepEqual(data.results, [valid]);
  });
  assert.deepEqual(mergePlaces([{ name: "No Coordinates" }, valid], [null], "astoria").map((p) => p.name),
    ["Astoria Park"]);
});

test("a malformed split hint is ignored and the normal fallback still runs once", async () => {
  await withFetch((url) => (url.startsWith("/api/geocode/")
    ? jsonResponse(200, { results: [], status: "no_match_partial", degraded: ["photon"],
                          split: { name: 42, place: "Somewhere", lat: "x", lon: null } })
    : jsonResponse(200, { features: [feature("Shake Shack")] })), async (calls) => {
    const { places } = await searchPlaces("shake shack somewhere");
    assert.deepEqual(places.map((p) => p.name), ["Shake Shack"]);
    assert.equal(calls.filter((u) => u.includes("photon.komoot.io")).length, 1);
  });
});

// ---------- degraded rendering: warning shown, no auto-pick ----------

function setup(server, photonFeatures = [], opts = {}) {
  const calls = [];
  globalThis.fetch = async (url) => {
    calls.push(String(url));
    if (String(url).startsWith("/api/geocode/")) return server(String(url));
    if (photonFeatures === null) return jsonResponse(500, {});
    return jsonResponse(200, { features: photonFeatures });
  };
  document.body.innerHTML = '<div><input id="q"><div id="r"></div></div>';
  const input = document.getElementById("q");
  const results = document.getElementById("r");
  const picked = [];
  const box = attachPlaceSearch({
    input, results, stations: () => [], onPick: (p) => picked.push(p), ...opts,
  });
  input.focus();
  Object.defineProperty(document, "activeElement", { configurable: true, get: () => input });
  const type = (text) => { input.value = text; input.dispatchEvent(new window.Event("input")); };
  const key = (k) => {
    const e = new window.Event("keydown");
    e.key = k;
    input.dispatchEvent(e);
  };
  const options = () => [...results.querySelectorAll('[role="option"]')];
  const note = () => results.querySelector(".place-problem");
  return { calls, input, results, picked, box, type, key, options, note };
}

test("partial results: warning visible, nothing auto-highlighted, Enter does not pick", async () => {
  const { type, key, options, note, input, picked } = setup(
    () => jsonResponse(200, { results: [{ name: "Weak Match", label: "Queens", lat: 40.7644, lon: -73.9235 }],
                              status: "ok", degraded: ["geosearch", "photon"] }),
    [feature("Weak Match")],
  );
  try {
    type("weak match");
    await sleep(350); // debounce + server + browser Photon fallback
    assert.deepEqual(options().map((o) => o.textContent.includes("Weak Match")), [true]);
    assert.ok(note()?.classList.contains("is-partial"), "partial warning must show even with places");
    assert.ok(!note().textContent.includes("No match"), "results are shown, so the note must not say No match");
    assert.equal(input.getAttribute("aria-activedescendant"), null, "no auto-highlight when degraded");
    key("Enter");
    await sleep(50);
    assert.deepEqual(picked, [], "Enter alone must not auto-pick a degraded top hit");
    key("ArrowDown"); // explicit choice
    assert.ok(input.getAttribute("aria-activedescendant"));
    key("Enter");
    await sleep(50);
    assert.deepEqual(picked.map((p) => p.name), ["Weak Match"]);
  } finally { globalThis.fetch = realFetch; }
});

test("provider down with a browser-Photon hit: warning visible, Enter does not pick", async () => {
  const { type, key, options, note, input, picked } = setup(
    () => jsonResponse(503, { results: [], status: "outage" }),
    [feature("Astoria Park")],
  );
  try {
    type("astoria park");
    await sleep(350);
    assert.equal(options().length, 1);
    assert.ok(note()?.classList.contains("is-down"));
    assert.equal(input.getAttribute("aria-activedescendant"), null);
    key("Enter");
    await sleep(50);
    assert.deepEqual(picked, []);
    key("ArrowDown");
    key("Enter");
    await sleep(50);
    assert.deepEqual(picked.map((p) => p.name), ["Astoria Park"]);
  } finally { globalThis.fetch = realFetch; }
});

test("provider down with only a local station match: warning shown, Enter picks the station", async () => {
  const { type, key, options, note, picked, calls } = setup(
    () => jsonResponse(503, { results: [], status: "outage" }),
    [],
    { stations: () => [{ id: "9", name: "Clark St", lines: ["2", "3"] }] },
  );
  try {
    type("clark");
    await sleep(350);
    assert.ok(options().some((o) => o.textContent.includes("Clark St")));
    assert.ok(note()?.classList.contains("is-down"), "outage warning must show beside the station");
    key("Enter");
    await sleep(50);
    // Station data is local and exact, so it stays pickable; no full search is wasted.
    assert.deepEqual(picked.map((p) => p.id), ["9"]);
    assert.equal(calls.filter((u) => u.includes("full=1")).length, 0);
  } finally { globalThis.fetch = realFetch; }
});

test("healthy results still auto-highlight and Enter picks the top hit", async () => {
  const place = { name: "Astoria Park", label: "Queens", lat: 40.7644, lon: -73.9235 };
  const { type, key, input, picked, note } = setup(
    () => jsonResponse(200, { results: [place], status: "ok" }),
  );
  try {
    type("astoria park");
    await sleep(350);
    assert.equal(note(), null);
    assert.ok(input.getAttribute("aria-activedescendant"), "healthy top hit is auto-highlighted");
    key("Enter");
    await sleep(50);
    assert.deepEqual(picked.map((p) => p.name), ["Astoria Park"]);
  } finally { globalThis.fetch = realFetch; }
});

test("server Photon down, browser Photon up, one exact match: no warning, Enter picks (Account 3 QA)", async () => {
  const museum = { name: "Brooklyn Museum", label: "Brooklyn", lat: 40.6712, lon: -73.9636 };
  const { type, key, options, note, input, picked } = setup(
    () => jsonResponse(200, { results: [museum], status: "ok", degraded: ["photon"] }),
    [feature("Brooklyn Museum", 40.6712, -73.9636)],
  );
  try {
    type("brooklyn museum");
    await sleep(350);
    assert.equal(options().length, 1);
    assert.equal(note(), null, "browser Photon answered, so the search is not partial");
    assert.ok(input.getAttribute("aria-activedescendant"), "exact match is auto-highlighted");
    key("Enter");
    await sleep(50);
    assert.deepEqual(picked.map((p) => p.name), ["Brooklyn Museum"]);
  } finally { globalThis.fetch = realFetch; }
});

test("Photon down on server and browser, result shown: incomplete warning, never No match, Enter does not pick", async () => {
  const museum = { name: "Brooklyn Museum", label: "Brooklyn", lat: 40.6712, lon: -73.9636 };
  const { type, key, options, note, picked } = setup(
    () => jsonResponse(200, { results: [museum], status: "ok", degraded: ["photon"] }),
    null, // browser Photon fails too
  );
  try {
    type("brooklyn museum");
    await sleep(350);
    assert.equal(options().length, 1);
    assert.ok(note()?.classList.contains("is-partial"));
    assert.ok(!note().textContent.includes("No match"), "a result is shown; the note must not claim no match");
    key("Enter");
    await sleep(50);
    assert.deepEqual(picked, [], "still degraded: Enter alone must not auto-pick");
    key("ArrowDown");
    key("Enter");
    await sleep(50);
    assert.deepEqual(picked.map((p) => p.name), ["Brooklyn Museum"]);
  } finally { globalThis.fetch = realFetch; }
});

test("malformed browser-Photon 200 does not clear the partial warning (Codex delta review)", async () => {
  const museum = { name: "Brooklyn Museum", label: "Brooklyn", lat: 40.6712, lon: -73.9636 };
  for (const [name, photonFeatures] of [["features not an array", "nope"], ["features [null]", [null]]]) {
    const { type, key, options, note, input, picked } = setup(
      () => jsonResponse(200, { results: [museum], status: "ok", degraded: ["photon"] }),
      photonFeatures,
    );
    try {
      type("brooklyn museum");
      await sleep(350);
      assert.equal(options().length, 1, name);
      assert.ok(note()?.classList.contains("is-partial"), `${name}: warning must stay`);
      assert.equal(input.getAttribute("aria-activedescendant"), null, `${name}: no auto-highlight`);
      key("Enter");
      await sleep(50);
      assert.deepEqual(picked, [], `${name}: Enter must not pick`);
    } finally { globalThis.fetch = realFetch; }
  }
});

test("valid empty browser-Photon answer still clears the partial warning", async () => {
  const museum = { name: "Brooklyn Museum", label: "Brooklyn", lat: 40.6712, lon: -73.9636 };
  const { type, key, note, picked } = setup(
    () => jsonResponse(200, { results: [museum], status: "ok", degraded: ["photon"] }),
    [],
  );
  try {
    type("brooklyn museum");
    await sleep(350);
    assert.equal(note(), null, "a valid empty Photon answer means Photon has answered");
    key("Enter");
    await sleep(50);
    assert.deepEqual(picked.map((p) => p.name), ["Brooklyn Museum"]);
  } finally { globalThis.fetch = realFetch; }
});
