import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

import {
  captureTime,
  filterFix,
  matchRoute,
  OFF_ROUTE_FIXES,
  OFF_ROUTE_MAX_ACCURACY_M,
  OFF_ROUTE_MIN_M,
  offRouteCheck,
  REROUTE_GAP_MS,
  RIDE_OFF_MIN_M,
  RIDE_OFF_SPAN_MS,
  rideCheck,
  smooth,
  snapToRoute,
} from "./nav-core.js";
import { rideProgress, rideProgressPercent } from "./journey.js";

const DIR = path.resolve(import.meta.dirname);
const WALK_LINE = [
  [40.7500, -73.9900],
  [40.7536, -73.9900], // ~400m north along 7th Ave
];

test("GPS drift handling: erratic accuracy spikes and single canyon jumps are damped, not off-route", () => {
  const filterState = {};
  const t0 = 1_766_900_000_000;
  const f1 = filterFix(filterState, { lat: 40.7509, lon: -73.9900, accuracy: 12, at: t0 });
  assert.ok(f1);

  // Sudden 180m east urban-canyon multipath spike should be held back as a single outlier.
  const outlier = filterFix(filterState, { lat: 40.7509, lon: -73.9878, accuracy: 18, at: t0 + 2000 });
  assert.equal(outlier, null);

  // Very poor accuracy fix right after a good fix is ignored (< 30s).
  const vague = filterFix(filterState, { lat: 40.7511, lon: -73.9896, accuracy: 150, at: t0 + 6000 });
  assert.equal(vague, null);

  // Moderate drift (~10m east, < SNAP_MIN_M) keeps dot snapped near route and never calls off-route.
  const drifted = { lat: 40.7512, lon: -73.98988, accuracy: 15, at: t0 + 10_000 };
  assert.ok(filterFix(filterState, drifted));
  const route = { geometry: WALK_LINE };
  const matched = matchRoute(route, drifted);
  const snapped = snapToRoute(WALK_LINE, drifted, drifted.accuracy, undefined, matched);
  assert.equal(snapped.snapped, true);

  const offState = {};
  for (let i = 0; i < 4; i += 1) {
    const res = offRouteCheck(offState, OFF_ROUTE_MIN_M - 4, 15, t0 + i * 2000);
    assert.deepEqual(res, { off: false, reroute: false });
  }

  // Large drift compensated by wide GPS uncertainty stays unflagged or non-rerouting.
  const noisy = offRouteCheck(offState, 40, 35, t0 + 12_000);
  assert.equal(noisy.reroute, false);
  const worseThanCap = offRouteCheck(offState, 200, OFF_ROUTE_MAX_ACCURACY_M + 25, t0 + 14_000);
  assert.equal(worseThanCap.reroute, false);

  // Kalman smoother moves estimate modestly when a 40m GPS wobble has 60m uncertainty.
  const smoothed = smooth(f1, { lat: 40.7509, lon: -73.98952, accuracy: 60, at: t0 + 3000 });
  assert.ok(smoothed.lon > f1.lon && smoothed.lon < -73.9897, "vague fix only nudges the smoothed point");
});

test("wrong turns: requires consecutive sharp off-route fixes, respects reroute cooldown, and recovers on return", () => {
  const state = {};
  const t0 = 1_766_900_000_000;

  for (let i = 1; i < OFF_ROUTE_FIXES; i += 1) {
    const r = offRouteCheck(state, 55, 10, t0 + i * 2000);
    assert.deepEqual(r, { off: true, reroute: false }, `fix ${i} warns without rerouting yet`);
  }

  const trigger = offRouteCheck(state, 55, 10, t0 + OFF_ROUTE_FIXES * 2000);
  assert.deepEqual(trigger, { off: true, reroute: true }, "3rd off-route fix triggers bounded reroute");

  // Rapid subsequent wrong-way fixes even after 3 samples obey REROUTE_GAP_MS throttle.
  for (let i = 1; i <= OFF_ROUTE_FIXES; i += 1) {
    const throttled = offRouteCheck(state, 70, 10, t0 + OFF_ROUTE_FIXES * 2000 + i * 1000);
    assert.deepEqual(throttled, { off: true, reroute: false });
  }

  // After cooldown expires, the next qualifying off-route fix triggers another reroute.
  const again = offRouteCheck(state, 80, 10, t0 + OFF_ROUTE_FIXES * 2000 + REROUTE_GAP_MS + 100);
  assert.deepEqual(again, { off: true, reroute: true });

  // Stepping back onto the route clears off-route state immediately.
  const back = offRouteCheck(state, 8, 10, t0 + 30_000);
  assert.deepEqual(back, { off: false, reroute: false });
});

test("missed stops & wrong direction: rideCheck gates on freshness, accuracy, span, and recovery", () => {
  // Subway ride going North: from [40.70, -73.99] to [40.74, -73.99] (~4.4 km).
  const shape = [[40.70, -73.99], [40.72, -73.99], [40.74, -73.99]];
  const state = {};
  const t0 = 1_766_900_000_000;
  assert.equal(captureTime(null, t0), null);
  assert.equal(captureTime(t0 + 10_000, t0), null);

  // Stop countdown tracks remaining stops up to exit time.
  const leg = {
    stops: [
      { name: "Start", time: 1000 },
      { name: "Mid", time: 1200 },
      { name: "Exit", time: 1400 },
    ],
  };
  assert.deepEqual(rideProgress(leg, 1100), { next: leg.stops[1], left: 2 });
  assert.deepEqual(rideProgress(leg, 1300), { next: leg.stops[2], left: 1 });

  // 1st fix > 400m past exit stop (40.745 > ~555m north) must not warn yet.
  const pastFix1 = { lat: 40.7455, lon: -73.99, accuracy: 15, at: t0 };
  assert.equal(rideCheck(state, shape, pastFix1, t0 + 1000), null);

  // Late queued fix (> 30s old) is ignored even past the stop.
  assert.equal(rideCheck(state, shape, { lat: 40.7460, lon: -73.99, accuracy: 15, at: t0 + 5000 }, t0 + 45_000), null);

  // 2nd fresh sharp fix >= RIDE_OFF_SPAN_MS later confirms missed stop ("past").
  const pastFix2 = { lat: 40.7465, lon: -73.99, accuracy: 15, at: t0 + RIDE_OFF_SPAN_MS + 1000 };
  const alarm = rideCheck(state, shape, pastFix2, t0 + RIDE_OFF_SPAN_MS + 2000);
  assert.equal(alarm?.kind, "past");
  assert.ok(RIDE_OFF_MIN_M >= 400);

  // Warning persists underground when fixes disappear.
  assert.equal(rideCheck(state, shape, null, t0 + 90_000)?.kind, "past");

  // Returning onto the ride clears the warning.
  assert.equal(rideCheck(state, shape, { lat: 40.725, lon: -73.99, accuracy: 15, at: t0 + 95_000 }, t0 + 96_000), null);

  // Going opposite direction (> 400m south of boarding station [40.70]) fires "away".
  const awayState = {};
  assert.equal(rideCheck(awayState, shape, { lat: 40.6945, lon: -73.99, accuracy: 12, at: t0 }, t0 + 1000), null);
  assert.equal(rideCheck(awayState, shape, { lat: 40.6940, lon: -73.99, accuracy: 12, at: t0 + RIDE_OFF_SPAN_MS + 1000 }, t0 + RIDE_OFF_SPAN_MS + 2000)?.kind, "away");
});

test("upright map labels on rotation, walking chevrons, and honest stage progress indicators", () => {
  const navLive = fs.readFileSync(path.join(DIR, "nav-live.js"), "utf8");
  const navCss = fs.readFileSync(path.join(DIR, "nav.css"), "utf8");

  assert.match(navLive, /const ARROW_EVERY_M = 40;/);
  assert.match(navLive, /--nav-map-rot/);
  assert.match(navLive, /removeProperty\("--nav-map-rot"\)/);
  assert.match(navLive, /nav-progress-seg current has-pct/);
  assert.match(navLive, /nav-progress-fill/);
  assert.match(navLive, /routeCum = null;\s*progressAt = -Infinity;/);
  assert.match(navLive, /route\?\.geometry\?\.length > 1/);
  assert.doesNotMatch(navLive, /stagePct = 35/);

  for (const selector of [
    "#map\\.nav-rotated \\.line-label > \\*",
    "#map\\.nav-rotated \\.bus-marker",
    "#map\\.nav-rotated \\.bus-cluster",
    "#map\\.nav-rotated \\.entrance-pin",
    "#map\\.nav-rotated \\.ferry-pin",
    "#map\\.nav-rotated \\.nav-door",
    "#map\\.nav-rotated \\.train-marker:not\\(\\.express\\) span b",
    "#map\\.nav-rotated \\.train-marker\\.express span b",
    "#map\\.nav-rotated \\.route-label",
    "#map\\.nav-rotated \\.nearby-pin \\.icon",
  ]) {
    assert.match(navCss, new RegExp(selector));
  }
  assert.doesNotMatch(navCss, /#map\.nav-rotated \.leaflet-tooltip/);
  assert.doesNotMatch(navCss, /#map\.nav-rotated \.leaflet-popup/);
  assert.match(navCss, /\.nav-route-arrow::before/);
  assert.match(navCss, /\.nav-progress-seg\.current\.has-pct/);
  assert.match(navCss, /\.nav-progress-fill/);
  assert.match(navLive, /measuredPct = rideProgressPercent\(s\.leg,/);
});

test("rideProgressPercent handles 1-stop, 5-stop, untimed, and stop-less rides honestly", () => {
  const oneStop = { stops: [{ name: "Times Sq", time: 1000 }, { name: "Penn", time: 1600 }] };
  assert.equal(rideProgressPercent(oneStop, 1000), 0);
  assert.equal(rideProgressPercent(oneStop, 1300), 50);
  assert.equal(rideProgressPercent(oneStop, 1540), 90);
  assert.equal(rideProgressPercent(oneStop, 1650), 100);

  const fiveStops = {
    stops: [
      { name: "S0", time: 1000 },
      { name: "S1", time: 1200 },
      { name: "S2", time: 1400 },
      { name: "S3", time: 1600 },
      { name: "S4", time: 1800 },
      { name: "S5", time: 2000 },
    ],
  };
  assert.equal(rideProgressPercent(fiveStops, 1000), 0);
  assert.equal(rideProgressPercent(fiveStops, 1500), 50);
  assert.equal(rideProgressPercent(fiveStops, 1990), 99);
  assert.equal(rideProgressPercent(fiveStops, 2100), 100);

  // Typical-times / untimed stops, single stop, and missing stops omit percentage (null)
  assert.equal(rideProgressPercent({ stops: [{ name: "A" }, { name: "B" }] }, 1300), null);
  assert.equal(rideProgressPercent({ stops: [{ name: "A", time: 1000 }] }, 1300), null);
  assert.equal(rideProgressPercent({ stops: [] }, 1300), null);
  assert.equal(rideProgressPercent({}, 1300), null);
});
