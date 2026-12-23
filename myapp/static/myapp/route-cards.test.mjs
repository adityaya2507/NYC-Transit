import test from "node:test";
import assert from "node:assert/strict";
import {
  describeFreshness,
  describeOptionFare,
  isSafetyCriticalAlert,
  normalizeMode,
  partitionTripAlerts,
  summarizeRouteOption,
  tagRouteOptions,
} from "./route-cards.js";

test("safety, accessibility, closure, and direct-leg alerts are never collapsed", () => {
  const alerts = [
    { active: true, type: "Elevator Outage", header: "Elevator out at Fulton St", routes: ["A"] },
    { active: true, type: "Delays", effect: "SUSPENDED", header: "No 2 service", routes: ["2"] },
    { active: true, type: "Delays", header: "Minor signal delay", routes: ["A"] },
    { active: true, type: "Planned Work", header: "Weekend track work on A uptown", routes: ["A"] },
    { active: true, type: "Service Change", header: "Reroute on distant line", routes: ["Q"] },
    { active: false, type: "Suspended", header: "Expired alert", routes: ["A"] },
  ];
  const { pinned, collapsible } = partitionTripAlerts(alerts, ["A"]);
  assert.equal(pinned.length, 3); // Elevator outage, Suspended, direct-leg minor delay
  assert.equal(collapsible.length, 2); // Planned work + off-segment Q notice
  assert.equal(isSafetyCriticalAlert(alerts[0]), true);
  assert.equal(isSafetyCriticalAlert(alerts[1]), true);
  assert.equal(isSafetyCriticalAlert(alerts[3]), false);
});

test("describeOptionFare never invents prices for unpriced commuter rail or separate tickets", () => {
  assert.deepEqual(describeOptionFare({ fare: { mnr_unpriced: true, total: 3.0 } }), { kind: "plus_mnr", amount: 3.0 });
  assert.deepEqual(describeOptionFare({ fare: { lirr_unpriced: true, total: 3.0 } }), { kind: "plus_lirr", amount: 3.0 });
  assert.deepEqual(describeOptionFare({ airtrain: true, fare: { total: 3.0 } }), { kind: "separate_ticket", amount: 3.0 });
  assert.deepEqual(describeOptionFare({ walk_only: true }), { kind: "free", amount: 0 });
  assert.deepEqual(describeOptionFare({ fare: { total: 3.0 } }), { kind: "known", amount: 3.0 });
  assert.deepEqual(describeOptionFare({}), { kind: "unknown", amount: null });
});

test("describeFreshness distinguishes live, mixed, scheduled, stale, and outdated feeds honestly", () => {
  assert.equal(describeFreshness({ legs: [{ kind: "ride", live: true }] }), "live");
  assert.equal(describeFreshness({ legs: [{ kind: "ride", live: true }, { kind: "ride", live: false }] }), "mixed");
  assert.equal(describeFreshness({ legs: [{ kind: "ride", live: false }] }), "scheduled");
  assert.equal(describeFreshness({ stale: true, legs: [{ kind: "ride", live: true }] }), "stale");
  assert.equal(describeFreshness({ legs: [{ kind: "ride", schedule_outdated: true }] }), "outdated");
});

test("normalizeMode recognizes multimodal NYC transit legs", () => {
  assert.equal(normalizeMode({ mode: "ferry" }), "ferry");
  assert.equal(normalizeMode({ mode: "nyc_ferry" }), "nyc_ferry");
  assert.equal(normalizeMode({ mode: "citibike" }), "citibike");
  assert.equal(normalizeMode({ mode: "airtrain" }), "airtrain");
  assert.equal(normalizeMode({ mnr: true, route: "Hudson" }), "mnr");
  assert.equal(normalizeMode({ route: "M15" }), "bus");
  assert.equal(normalizeMode({ route: "A" }), "subway");
});

test("tagRouteOptions ranks fastest, direct, least_walk, and step_free_verified without mutating inputs", () => {
  const options = [
    { minutes: 22, walk_min: 6, step_free_status: "verified", legs: [{ kind: "ride", route: "1" }, { kind: "ride", route: "A" }] },
    { minutes: 26, walk_min: 3, legs: [{ kind: "ride", route: "C" }] },
  ];
  const snapshot = JSON.stringify(options);
  const tags = tagRouteOptions(options);
  assert.equal(JSON.stringify(options), snapshot);
  assert.deepEqual(tags[0], ["fastest", "step_free_verified"]);
  assert.deepEqual(tags[1], ["direct", "least_walk"]);

  const sum = summarizeRouteOption(options[0], { fallbackFare: 3.0 });
  assert.equal(sum.transfers, 1);
  assert.equal(sum.fare.amount, 3.0);
  assert.equal(sum.accessibility, "verified");
});
