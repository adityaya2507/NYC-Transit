// Citi Bike dock wording and colour (IN-09): live counts only when the server trusts them.
import test from "node:test";
import assert from "node:assert/strict";

globalThis.window = globalThis.window || { L: {} };
globalThis.localStorage = globalThis.localStorage || { getItem: () => null, setItem: () => {} };
const { bikeText, bikeColor } = await import("./map-layers.js");

const live = { known: true, bikes: 5, ebikes: 2, docks: 30, renting: true, returning: true };

test("live dock lists bikes, e-bikes and free docks", () => {
  const text = bikeText(live);
  assert.match(text, /5/);
  assert.match(text, /2/);
  assert.match(text, /30/);
  assert.equal(bikeColor(live), "#0b7a75");
});

test("unknown dock shows no numbers and a neutral colour", () => {
  const dock = { known: false, reason: "stale" };
  assert.doesNotMatch(bikeText(dock), /\d/);
  assert.equal(bikeColor(dock), "#ffffff");
});

test("no e-bike count from the feed means none is claimed", () => {
  const text = bikeText({ ...live, ebikes: null });
  assert.equal((text.match(/·/g) || []).length, 1); // bikes · docks
});

test("a dock that isn't renting says so and is drawn as empty", () => {
  const dock = { ...live, renting: false };
  assert.ok(bikeText(dock).split(" · ").length === 4);
  assert.equal(bikeColor(dock), "#9aa0a6");
});
