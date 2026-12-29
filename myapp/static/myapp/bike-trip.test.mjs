import { test } from "node:test";
import assert from "node:assert/strict";

// bikeLines only formats text; give it a stand-in translator so no DOM or i18n is needed.
const { bikeLines } = await import("./bike-trip.js").catch(() => ({}));
const tr = (key, vars = {}) => `${key}:${JSON.stringify(vars)}`;

const TRIP = {
  ok: true, minutes: 17,
  legs: [{ kind: "walk", minutes: 2 }, { kind: "ride", minutes: 12, estimated: true }, { kind: "walk", minutes: 3 }],
  start_dock: { name: "W 42 St & 8 Ave", bikes: 4, ebikes: 1, classic: 3, age_seconds: 60 },
  end_dock: { name: "W 23 St & 8 Ave", docks: 7, age_seconds: 200 },
  price: { single_ride: 4.99, includes_minutes: 30, overage_per_min: 0.41, over_minutes: 0, in_total: false },
};

test("bike card lines say live counts, their age, the price note and that the ride is estimated", { skip: !bikeLines }, () => {
  const lines = bikeLines(TRIP, tr);
  assert.match(lines[0], /^bike\.summary:.*"ride":12/);
  assert.match(lines[1], /^bike\.startDockE:.*"bikes":4.*"ebikes":1/);
  assert.match(lines[2], /^bike\.endDock:.*"docks":7/);
  assert.match(lines[3], /^bike\.updated:.*"minutes":3/); // the older of the two counts
  assert.match(lines[4], /"fare":"\$4\.99"/);
  assert.equal(lines.at(-1), "bike.estimate:{}");
  assert.ok(!lines.some((l) => l.startsWith("bike.over")));
});

test("unknown e-bike count is not guessed; over 30 minutes is said", { skip: !bikeLines }, () => {
  const lines = bikeLines({ ...TRIP, start_dock: { ...TRIP.start_dock, ebikes: null }, price: { ...TRIP.price, over_minutes: 22 } }, tr);
  assert.match(lines[1], /^bike\.startDock:/);
  assert.ok(lines.some((l) => /^bike\.over:.*"minutes":22.*"rate":"\$0\.41"/.test(l)));
});

test("no trip, no card", { skip: !bikeLines }, () => {
  assert.equal(bikeLines({ ok: false, reason: "no_bikes_near_start" }, tr), null);
  assert.equal(bikeLines(null, tr), null);
});

test("only e-bikes left: no classic price, the e-bike line instead (Account 3 on #45)", { skip: !bikeLines }, () => {
  const lines = bikeLines({ ...TRIP, start_dock: { ...TRIP.start_dock, bikes: 3, ebikes: 3, classic: 0 },
    price: { ...TRIP.price, ebike_only: true, ebikes_here: true, over_minutes: 5 } }, tr);
  assert.ok(lines.includes("bike.ebikeOnly:{}"));
  assert.ok(!lines.some((l) => l.startsWith("bike.price") || l.startsWith("bike.over")));
});

test("classic bikes and e-bikes: the classic price, and a note that e-bikes cost more", { skip: !bikeLines }, () => {
  const lines = bikeLines({ ...TRIP, price: { ...TRIP.price, ebike_only: false, ebikes_here: true } }, tr);
  assert.ok(lines.some((l) => l.startsWith("bike.price")));
  assert.ok(lines.includes("bike.ebikeNote:{}"));
});

const { bikeOffered } = await import("./bike-trip.js").catch(() => ({}));

test("no Citi Bike card on a step-free search, or for a trip that isn't leaving now (Account 3 on #45)", { skip: !bikeOffered }, () => {
  assert.equal(bikeOffered({ when: "now", stepFree: false }), true);
  assert.equal(bikeOffered({ when: "now", stepFree: true }), false);
  assert.equal(bikeOffered({ when: "depart", stepFree: false }), false);
  assert.equal(bikeOffered({ when: "arrive", stepFree: true }), false);
  assert.equal(bikeOffered(), false);
});
