// Keyboard behaviour of the place-search autocomplete (MU-02): arrow keys, Enter,
// Escape, and the async races between typing, the debounce and slow responses.
// Providers are mocked through fetch; no live calls. DOM via linkedom, as in the
// other *.test.mjs files. Kept in its own file so it does not collide with
// place-search.test.mjs edits in flight (PR #110).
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

const { attachPlaceSearch } = await import("./place-search.js");

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let placeSeq = 0;
const place = (name) => ({ name, label: "Queens", lat: 40.76 + (placeSeq += 1) / 100, lon: -73.92 - placeSeq / 100 }); // distinct spots: mergePlaces dedupes same-place results

// Mock both providers searchPlaces() talks to: the server (/api/geocode/) and
// browser Photon. `server(q)` returns results (or a promise of them).
function mockFetch(server) {
  const calls = [];
  globalThis.fetch = async (url) => {
    calls.push(String(url));
    if (String(url).startsWith("/api/geocode/")) {
      const q = new URLSearchParams(String(url).split("?")[1]).get("q");
      const results = await server(q, String(url));
      return { ok: true, status: 200, json: async () => ({ results, status: results.length ? "ok" : "no_match" }) };
    }
    return { ok: true, status: 200, json: async () => ({ features: [] }) }; // Photon: nothing
  };
  return calls;
}

function setup(server, opts = {}) {
  const calls = mockFetch(server);
  document.body.innerHTML = '<div><input id="q"><div id="r"></div></div>';
  const input = document.getElementById("q");
  const results = document.getElementById("r");
  const picked = [];
  const box = attachPlaceSearch({
    input, results,
    stations: () => [{ id: "9", name: "Clark St", lines: ["2", "3"] }],
    onPick: (p) => picked.push(p),
    ...opts,
  });
  input.focus();
  // linkedom does not track focus; the code checks document.activeElement before
  // rendering async results, so point it at this test's input.
  Object.defineProperty(document, "activeElement", { configurable: true, get: () => input });
  const type = (text) => { input.value = text; input.dispatchEvent(new window.Event("input")); };
  const key = (k, extra = {}) => {
    const e = new window.Event("keydown");
    e.key = k; Object.assign(e, extra);
    input.dispatchEvent(e);
  };
  const options = () => [...results.querySelectorAll('[role="option"]')];
  const activeName = () => {
    const id = input.getAttribute("aria-activedescendant");
    return id ? document.getElementById(id)?.textContent : null;
  };
  return { calls, input, results, picked, box, type, key, options, activeName };
}

test("arrow keys move the highlight with wrap-around and aria tracks it", async () => {
  const { type, key, options, activeName, input } = setup(async () => [place("Astoria"), place("Astoria Park"), place("Astoria Blvd")]);
  type("astoria");
  await sleep(300); // debounce 220 ms + fetch
  assert.equal(options().length, 3);
  assert.equal(input.getAttribute("aria-expanded"), "true");
  assert.match(activeName(), /Astoria(?! Park| Blvd)/); // first auto-highlighted
  key("ArrowDown"); assert.match(activeName(), /Astoria Park/);
  key("ArrowDown"); assert.match(activeName(), /Astoria Blvd/);
  key("ArrowDown"); assert.match(activeName(), /Astoria(?! Park| Blvd)/); // wraps to first
  key("ArrowUp"); assert.match(activeName(), /Astoria Blvd/); // wraps to last
  assert.equal(options().filter((o) => o.getAttribute("aria-selected") === "true").length, 1);
  assert.equal(input.value, "astoria"); // highlighting never rewrites the typed text
});

test("Enter picks the highlighted suggestion, not the top one", async () => {
  const { type, key, picked, input } = setup(async () => [place("Astoria"), place("Astoria Park")]);
  type("astoria");
  await sleep(300);
  key("ArrowDown");
  key("Enter");
  await sleep(20);
  assert.deepEqual(picked.map((p) => p.name), ["Astoria Park"]);
  assert.equal(input.value, "Astoria Park");
  assert.equal(input.getAttribute("aria-expanded"), "false");
});

test("Escape closes, preserves the typed text, and a pending search does not reopen it", async () => {
  const { type, key, options, input } = setup(async () => [place("Astoria")]);
  type("astoria");
  key("Escape"); // before the 220 ms debounce fires
  await sleep(350);
  assert.equal(options().length, 0, "dropdown reopened after Escape");
  assert.equal(input.getAttribute("aria-expanded"), "false");
  assert.equal(input.value, "astoria");
  // Escape with results showing, then ArrowDown reopens.
  type("astoria park");
  await sleep(300);
  assert.ok(options().length > 0);
  key("Escape");
  assert.equal(options().length, 0);
  key("ArrowDown");
  await sleep(300);
  assert.ok(options().length > 0, "ArrowDown after Escape should reopen");
});

test("a slow stale response never replaces the newest query's results", async () => {
  const { type, options } = setup(async (q) => {
    if (q === "ast") await sleep(400);
    return [place(q === "ast" ? "Stale Result" : "Fresh Result")];
  });
  type("ast");
  await sleep(260); // first request in flight
  type("astoria");
  await sleep(700); // both have answered by now
  const names = options().map((o) => o.textContent);
  assert.ok(names.some((n) => n.includes("Fresh Result")), names.join("|"));
  assert.ok(!names.some((n) => n.includes("Stale Result")), names.join("|"));
});

test("highlight survives the async re-render for the same query", async () => {
  // Station options render synchronously; place results arrive after the debounce.
  // Arrow to the station, then the re-render must not yank the highlight back to
  // the first place (Enter would pick something the rider did not highlight).
  const { type, key, activeName, picked, options } = setup(async () => [place("Astoria"), place("Astoria Park")],
    { stations: () => [{ id: "1", name: "Astoria Blvd", lines: ["N", "W"] }] });
  type("astoria");
  key("ArrowDown"); // only the station option exists yet; highlight stays/wraps to it
  assert.match(activeName(), /Astoria Blvd/);
  await sleep(350); // places arrive, list re-renders station-first
  assert.match(activeName(), /Astoria Blvd/, "highlight was reset by async re-render");
  key("Enter");
  await sleep(20);
  assert.equal(picked[0]?.id, "1");
});

test("a same-named place arriving async does not steal the lit station's highlight", async () => {
  // "clark" (no station word): the Clark St station renders synchronously while
  // places load, then a geocoder place also named "Clark St" arrives and is
  // displayed before the station. Matching the kept highlight by name alone
  // would move it to that place, so Enter would pick a point, not the station
  // the rider lit up. Identity must include the kind (and station id).
  const { type, key, activeName, picked, options } = setup(async () => [place("Clark St")]);
  type("clark");
  key("ArrowDown"); // only the station option exists yet; highlight it while loading
  assert.match(activeName(), /Clark St/);
  assert.match(activeName(), /Subway station/);
  await sleep(350); // same-named place arrives, list re-renders place-first
  assert.equal(options().length, 2);
  assert.match(options()[0].textContent, /Queens/, "place should be displayed first");
  assert.match(activeName(), /Subway station/, "highlight was stolen by the same-named place");
  key("Enter");
  await sleep(20);
  assert.equal(picked[0]?.id, "9", "Enter should pick the station, not the place");
  assert.equal(picked[0]?.lat, undefined);
});

test("double Enter while a search is in flight picks only once", async () => {
  const { type, key, picked, box } = setup(async () => { await sleep(150); return [place("Astoria")]; });
  type("Astoria");
  const a = box.pickTop();
  const b = box.pickTop();
  await Promise.all([a, b]);
  assert.equal(picked.length, 1);
  key("Enter"); // a later, deliberate Enter is a new action and may pick again
  await sleep(250);
  assert.ok(picked.length >= 1);
});

test("Enter during IME composition does not pick a suggestion", async () => {
  const { type, key, picked } = setup(async () => [place("Astoria")]);
  type("astoria");
  await sleep(300);
  key("Enter", { isComposing: true }); // confirming a composed character, not choosing
  await sleep(20);
  assert.equal(picked.length, 0);
  key("Enter", { keyCode: 229 }); // WebKit IME: keydown 229 with isComposing unset
  await sleep(20);
  assert.equal(picked.length, 0);
  key("Enter");
  await sleep(20);
  assert.equal(picked.length, 1);
});

test("Enter with no autocomplete hits makes exactly one full (Nominatim) search", async () => {
  const { type, key, picked, calls } = setup(async (q, url) => (url.includes("full=1") ? [place("Faraway Place")] : []));
  type("zzzz nowhere");
  await sleep(300);
  key("Enter");
  await sleep(50);
  assert.equal(calls.filter((u) => u.includes("full=1")).length, 1);
  assert.deepEqual(picked.map((p) => p.name), ["Faraway Place"]);
});

test("auto-highlight and arrow order follow display order, not creation order", async () => {
  // Station options are created before place options but displayed after them
  // (unless the query says "station"); the lit-up row must be the first shown.
  const { type, key, activeName, options } = setup(async () => [place("Astoria"), place("Astoria Park")],
    { stations: () => [{ id: "1", name: "Astoria Blvd", lines: ["N", "W"] }] });
  type("astoria");
  await sleep(300);
  assert.match(options()[0].textContent, /^AstoriaQueens/);
  assert.match(activeName(), /^AstoriaQueens/);
  key("ArrowDown"); assert.match(activeName(), /Astoria Park/);
  key("ArrowDown"); assert.match(activeName(), /Astoria Blvd/);
});
