import test from "node:test";
import assert from "node:assert/strict";
import { markOfflineSavedPlan, savedPlan, savePlan } from "./trip.js";
import { describeFreshness } from "./route-cards.js";

function memoryStorage() {
  const data = new Map();
  return {
    getItem: (k) => (data.has(k) ? data.get(k) : null),
    setItem: (k, v) => data.set(k, String(v)),
    removeItem: (k) => data.delete(k),
  };
}

test("markOfflineSavedPlan and savedPlan strip live/realtime flags and preserve saved_at", () => {
  const store = memoryStorage();
  const from = { id: "164", name: "Times Sq" };
  const to = { id: "317", name: "Grand Central" };
  const now = 1_800_000_000_000;
  const liveResult = {
    live: true,
    timed: true,
    options: [
      {
        minutes: 6,
        live: true,
        legs: [{ kind: "ride", mode: "subway", route: "7", live: true, realtime: true }],
      },
    ],
  };

  savePlan(from, to, liveResult, now, store);
  const restored = savedPlan(from, to, now + 60_000, store);
  assert.equal(restored.saved_at, now);
  assert.equal(restored.live, false);
  assert.equal(restored.options[0].live, false);
  assert.equal(restored.options[0].stale, true);
  assert.equal(restored.options[0].legs[0].live, false);
  assert.equal(restored.options[0].legs[0].realtime, false);
  assert.equal(describeFreshness(restored.options[0]), "stale");
  assert.equal(markOfflineSavedPlan(null, now), null);
});
