// A plan saved from "My location", planned again later, is still marked as where the rider was (#261).
// And the real refreshAfterReconnect from map.js waits while a trip is open (Codex on #302).
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { savePlan, savedPlans } from "./trip.js";

const src = fs.readFileSync(path.join(import.meta.dirname, "map.js"), "utf8");
const body = src.match(/function refreshAfterReconnect\(\) \{[\s\S]*?\n\}/)[0];
/** Run map.js's own function with this page state; `set` changes it. */
function page(state) {
  const run = new Function("s", `with (s) { ${body}; return refreshAfterReconnect(); }`);
  const s = { reconnected: true, journey: null, navigation: null, tripOption: null, tripFrom: { id: "317" }, tripTo: { id: "119" },
    tripResult: { saved_at: 1 }, lastPlan: null, plans: 0, maybePlan() { s.plans += 1; }, ...state };
  return { s, refresh: () => run(s) };
}

test("planned again from a saved location, it keeps its mark", () => {
  const kept = new Map();
  const store = { getItem: (k) => kept.get(k) ?? null, setItem: (k, v) => kept.set(k, v) };
  savePlan({ savedHere: true, lat: 40.6782, lon: -73.9442 }, { id: "317", name: "Times Sq-42 St" }, { options: [{ minutes: 40 }] }, 1_800_000_000_000, store);
  assert.deepEqual(savedPlans(1_800_000_000_000, store)[0].from, { savedHere: true, lat: 40.6782, lon: -73.9442 });
});
for (const open of ["tripOption", "navigation", "journey"]) {
  test(`reconnecting waits while there is an open ${open}, then plans once`, () => {
    const { s, refresh } = page({ [open]: {} });
    refresh();
    assert.equal(s.plans, 0);
    s[open] = null;
    refresh();
    refresh();
    assert.equal(s.plans, 1);
  });
}
test("reconnecting never replaces a fresh plan or one from a saved location", () => {
  const fresh = page({ tripResult: {} });
  fresh.refresh();
  assert.equal(fresh.s.plans, 0);
  const past = page({ tripFrom: { savedHere: true, lat: 40.7, lon: -73.9 } });
  past.refresh();
  assert.equal(past.s.plans, 0);
});
