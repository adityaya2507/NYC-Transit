import test from "node:test";
import assert from "node:assert/strict";
import {
  describeAccessibility,
  describeFreshness,
  describeOptionFare,
  isSafetyCriticalAlert,
  normalizeMode,
  partitionTripAlerts,
  summarizeRouteOption,
  tagRouteOptions,
} from "./route-cards.js";

test("real MTA alert payloads: safety, skipped stops, closures, descriptions & unknown severity stay pinned", () => {
  const alerts = [
    { active: true, type: "Elevator Outage", header: "Elevator out at Fulton St", description: "Street-to-mezzanine elevator out of service", routes: ["A"] },
    { active: true, type: "Planned Work", header: "Weekend service change", description: "Uptown A trains skip 50 St and 23 St due to station closure", routes: ["A"] },
    { active: true, type: "Delays", effect: "SUSPENDED", header: "No 2 service", routes: ["2"] },
    { active: true, type: "Advisory", severity: "mystery_level", header: "Custom vendor alert", routes: ["Q"] },
    { active: true, type: "Service Notice", header: "Systemwide weather watch", routes: [] },
    { active: true, type: "Planned Work", header: "Minor weekend schedule adjustment", description: "Trains run every 12 minutes", routes: ["A"] },
    { active: true, type: "Service Change", header: "Reroute on distant line", routes: ["Q"] },
    { active: false, type: "Suspended", header: "Expired alert", routes: ["A"] },
  ];
  const { pinned, collapsible } = partitionTripAlerts(alerts, ["A"]);
  assert.equal(pinned.length, 5); // Elevator outage, planned skipped-stop closure, suspended 2, unknown severity, unscoped routes: []
  assert.equal(collapsible.length, 2); // Minor planned schedule adjustment + off-segment Q notice
  assert.equal(isSafetyCriticalAlert(alerts[1]), true); // detected from description ("skip ... closure")
  assert.equal(isSafetyCriticalAlert(alerts[3]), true); // unknown severity
  assert.equal(isSafetyCriticalAlert(alerts[5]), false);
});

test("describeOptionFare respects priced LIRR/MNR tickets when option.fare exists", () => {
  // Real IN-16 / CL-09d priced railroad response: option.lirr or option.mnr is true, fare.lirr_unpriced is false
  assert.deepEqual(describeOptionFare({ lirr: true, fare: { total: 8.0, lirr: true, lirr_unpriced: false } }), { kind: "known", amount: 8.0 });
  assert.deepEqual(describeOptionFare({ mnr: true, fare: { total: 8.0, mnr: true, mnr_unpriced: false } }), { kind: "known", amount: 8.0 });
  // Leaving the city: *_unpriced is true
  assert.deepEqual(describeOptionFare({ lirr: true, fare: { total: 3.0, lirr_unpriced: true } }), { kind: "plus_lirr", amount: 3.0 });
  assert.deepEqual(describeOptionFare({ mnr: true, fare: { total: 3.0, mnr_unpriced: true } }), { kind: "plus_mnr", amount: 3.0 });
  assert.deepEqual(describeOptionFare({ airtrain: true, fare: { total: 3.0, airtrain_unpriced: true } }), { kind: "separate_ticket", amount: 3.0 });
  assert.deepEqual(describeOptionFare({ walk_only: true }), { kind: "free", amount: 0 });
  assert.deepEqual(describeOptionFare({}), { kind: "unknown", amount: null });
});

test("describeFreshness distinguishes live, mixed, scheduled, stale, and outdated feeds honestly", () => {
  assert.equal(describeFreshness({ legs: [{ kind: "ride", live: true }] }), "live");
  assert.equal(describeFreshness({ legs: [{ kind: "ride", live: true }, { kind: "ride", live: false }] }), "mixed");
  assert.equal(describeFreshness({ legs: [{ kind: "ride", live: false }] }), "scheduled");
  assert.equal(describeFreshness({ stale: true, legs: [{ kind: "ride", live: true }] }), "stale");
  assert.equal(describeFreshness({ legs: [{ kind: "ride", schedule_outdated: true }] }), "outdated");
});

test("normalizeMode recognizes real LIRR-*, MNR-*, bus IDs, and walk vs transfer legs", () => {
  assert.equal(normalizeMode({ kind: "ride", route: "LIRR-1" }), "lirr");
  assert.equal(normalizeMode({ kind: "ride", route: "MNR-2" }), "mnr");
  assert.equal(normalizeMode({ kind: "ride", route: "M15-SBS" }), "bus");
  assert.equal(normalizeMode({ kind: "ride", route: "Bx12" }), "bus");
  assert.equal(normalizeMode({ kind: "ride", route: "A" }), "subway");
  assert.equal(normalizeMode({ kind: "walk", how: "outside" }), "walk");
  assert.equal(normalizeMode({ kind: "walk", how: "inside" }), "transfer");
  assert.equal(normalizeMode({ kind: "transfer" }), "transfer");
  assert.equal(normalizeMode({ mode: "nyc_ferry" }), "nyc_ferry");
  assert.equal(normalizeMode({ mode: "citibike" }), "citibike");
  assert.equal(normalizeMode({ mode: "airtrain" }), "airtrain");
});

test("describeAccessibility never promotes step_free: true to verified and aligns with result.step_free_status", () => {
  assert.equal(describeAccessibility({ step_free: true, legs: [{ kind: "ride", route: "1" }] }, null), "standard");
  assert.equal(
    describeAccessibility({ step_free: true, legs: [{ kind: "ride", route: "1" }] }, { step_free_status: "verified" }),
    "verified",
  );
  // Street walk outside still triggers BUG-32 caveat -> unverified, not verified
  assert.equal(
    describeAccessibility(
      { step_free: true, legs: [{ kind: "walk", how: "outside" }, { kind: "ride", route: "1" }] },
      { step_free_status: "verified" },
    ),
    "unverified",
  );
  // Entrance unverified or unchecked elevator -> unverified
  assert.equal(
    describeAccessibility(
      { accessibility: { stations: { entrance_unverified: ["Fulton St"] } }, legs: [{ kind: "ride", route: "A" }] },
      { step_free_status: "verified" },
    ),
    "unverified",
  );
  // Station not step-free -> not_step_free
  assert.equal(
    describeAccessibility(
      { accessibility: { stations: { station_not_step_free: ["86 St"] } }, legs: [{ kind: "ride", route: "1" }] },
      { step_free_status: "not_step_free" },
    ),
    "not_step_free",
  );
});

test("tagRouteOptions ranks fastest, direct, least_walk, and step_free_verified without mutating inputs", () => {
  const result = { step_free_status: "verified" };
  const options = [
    { minutes: 22, walk_min: 6, legs: [{ kind: "ride", route: "1" }, { kind: "ride", route: "A" }] },
    { minutes: 26, walk_min: 3, accessibility: { stations: { entrance_unverified: ["23 St"] } }, legs: [{ kind: "ride", route: "C" }] },
  ];
  const snapshot = JSON.stringify(options);
  const tags = tagRouteOptions(options, result);
  assert.equal(JSON.stringify(options), snapshot);
  assert.deepEqual(tags[0], ["fastest", "step_free_verified"]);
  assert.deepEqual(tags[1], ["direct", "least_walk"]);

  const sum = summarizeRouteOption(options[0], { fallbackFare: 3.0, result, safetyNotes: [{ key: "a11y.elevatorAt", text: "Elevator at 34 St" }] });
  assert.equal(sum.transfers, 1);
  assert.equal(sum.fare.amount, 3.0);
  assert.equal(sum.accessibility, "verified");
  assert.equal(sum.safetyNotes.length, 1);
});
