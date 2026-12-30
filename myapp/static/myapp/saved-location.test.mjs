// A plan saved from "My location" must not come back hours later as where the rider is now (#261).
import test from "node:test";
import assert from "node:assert/strict";
import { savePlan, savedPlans } from "./trip.js";
import { addRecentTrip, cleanPlace } from "./places.js";

function memStorage() {
  const map = new Map();
  return { getItem: (k) => map.get(k) ?? null, setItem: (k, v) => map.set(k, String(v)), removeItem: (k) => map.delete(k) };
}
const MORNING = 1_800_000_000_000;
const HOURS = 3600 * 1000;
const crownHeights = { here: true, name: "My location", lat: 40.6782, lon: -73.9442 };
const timesSq = { id: "317", name: "Times Sq-42 St" };

test("a saved \"My location\" is where the rider was, with the time", () => {
  const store = memStorage();
  savePlan(crownHeights, timesSq, { options: [{ minutes: 40 }] }, MORNING, store);
  const [plan] = savedPlans(MORNING + 10 * HOURS, store);
  assert.deepEqual(plan.from, { was_here_at: MORNING, lat: 40.6782, lon: -73.9442 });
  assert.deepEqual(plan.to, timesSq);
});
test("planned again from there, it keeps the first time", () => {
  const store = memStorage();
  savePlan({ was_here_at: MORNING, lat: 40.6782, lon: -73.9442 }, timesSq, { options: [{ minutes: 40 }] }, MORNING + HOURS, store);
  assert.equal(savedPlans(MORNING + HOURS, store)[0].from.was_here_at, MORNING);
});
test("other places are kept as they were", () => {
  const store = memStorage();
  const cafe = { name: "Cafe", lat: 40.7, lon: -73.99 };
  savePlan(cafe, timesSq, { options: [{ minutes: 20 }] }, MORNING, store);
  assert.deepEqual(savedPlans(MORNING, store)[0].from, cafe);
});
test("a trip from there isn't added to recent trips as a place", () => {
  assert.equal(cleanPlace({ was_here_at: MORNING, lat: 40.6782, lon: -73.9442 }), null);
  globalThis.localStorage = memStorage();
  assert.equal(addRecentTrip({ was_here_at: MORNING, lat: 40.6782, lon: -73.9442 }, timesSq, MORNING)[0].from, null);
});
