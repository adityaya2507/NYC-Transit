import test from 'node:test';
import assert from 'node:assert/strict';
import {
  airtrainStep, announcement, BUS_MISSED_AFTER_S, MISSED_AFTER_S, arrived, CUE_UNSURE_ACCURACY_M, filterFix, turnCue, unsureCueKey, boarding, busLike, changeHow, isShuttle, oncePerJourney, bearing, compassPoint, cumulative, distanceM, guidance, matchRoute, navStages, offRouteCheck, pointAlong, project, reachedEnd, sideOf, smooth,
  straightRoute, tripAhead, turnList, upcomingStops, rideCheck, RIDE_OFF_SPAN_MS, RIDE_OFF_GAP_MS, captureTime, FIX_FUTURE_SKEW_MS,
} from './nav-core.js';

// An L-shaped walk: 200 m north up 7th Ave, then ~170 m east along W 44th St.
const A = [40.7560, -73.9870];
const B = [40.7578, -73.9870];
const C = [40.7578, -73.9850];
const route = {
  distance_m: 370, duration_s: 300, geometry: [A, B, C],
  steps: [
    { type: 'depart', modifier: '', name: '7th Avenue', at: A },
    { type: 'turn', modifier: 'right', name: 'West 44th Street', at: B },
    { type: 'arrive', modifier: '', name: '', at: C },
  ],
};

test('distances and bearings', () => {
  assert.ok(Math.abs(distanceM(A, B) - 200) < 2);
  assert.ok(Math.abs(bearing(A, B) - 0) < 1);
  assert.ok(Math.abs(bearing(B, C) - 90) < 1);
  assert.equal(compassPoint(44), 'NE');
  assert.equal(compassPoint(359), 'N');
});

test('projecting a GPS fix onto the route', () => {
  const p = project(route.geometry, [40.7569, -73.98705]); // half way up, ~4 m off to the west
  assert.ok(Math.abs(p.along - 100) < 3, p.along);
  assert.ok(p.offset < 6);
  const off = project(route.geometry, [40.7569, -73.9880]); // a block west
  assert.ok(off.offset > 70);
});

test('guidance: the next turn, how far to it, and what is left', () => {
  const g = guidance(route, 50);
  assert.equal(g.step.modifier, 'right');
  assert.ok(Math.abs(g.toNext - 150) < 3);
  assert.ok(Math.abs(g.remaining - (g.total - 50)) < 0.01);
  const after = guidance(route, 260);
  assert.equal(after.step.type, 'arrive');
  assert.ok(after.remainingS > 0 && after.remainingS < 300);
});

test('spoken once at 60 m and again at the turn', () => {
  const said = new Set();
  assert.equal(announcement(said, 1, 120), null);
  assert.equal(announcement(said, 1, 55), 'soon');
  assert.equal(announcement(said, 1, 40), null);
  assert.equal(announcement(said, 1, 10), 'now');
  assert.equal(announcement(said, 1, 5), null);
  assert.equal(announcement(new Set(), 2, 8), 'now'); // skip straight to "now" if we jump close
});

test('GPS wobble does not reroute; walking away does, but not too often', () => {
  const state = {};
  const t0 = 1_000_000;
  // jittery but within the accuracy: never off
  for (let i = 0; i < 10; i += 1) assert.equal(offRouteCheck(state, 35, 30, t0 + i * 1000).reroute, false);
  // a fix with terrible accuracy doesn't count
  assert.equal(offRouteCheck(state, 300, 200, t0).off, false);
  // three clear fixes off the route: reroute once
  assert.equal(offRouteCheck(state, 60, 10, t0 + 20000).reroute, false);
  assert.equal(offRouteCheck(state, 70, 10, t0 + 21000).reroute, false);
  assert.equal(offRouteCheck(state, 80, 10, t0 + 22000).reroute, true);
  // still off right after: waits for the gap
  for (let i = 0; i < 3; i += 1) offRouteCheck(state, 90, 10, t0 + 23000 + i * 1000);
  assert.equal(offRouteCheck(state, 90, 10, t0 + 26000).reroute, false);
  assert.equal(offRouteCheck(state, 90, 10, t0 + 36000).reroute, true);
});

test('arrival allows for GPS accuracy, within limits', () => {
  assert.ok(arrived(15, 5));
  assert.ok(!arrived(25, 5));
  assert.ok(arrived(30, 35));
  assert.ok(!arrived(60, 200));
});

test('left or right of the way you are walking', () => {
  assert.equal(sideOf(0, A, [40.7561, -73.9880]), 'left'); // heading north, target to the west
  assert.equal(sideOf(0, A, [40.7561, -73.9860]), 'right');
  assert.equal(sideOf(0, A, B), 'ahead');
});

test('a straight-line fallback says which way to head and is marked estimated', () => {
  const r = straightRoute({ lat: A[0], lon: A[1] }, { lat: C[0], lon: C[1] });
  assert.equal(r.estimated, true);
  assert.equal(r.steps[0].type, 'head');
  assert.equal(r.steps[0].compass, 'NE');
});

test('trip stages: street walks, boarding, riding, changes, arrival', () => {
  const option = { legs: [
    { kind: 'walk', from: { id: null, lat: 1, lon: 1 }, to: { id: '1', lat: 1.001, lon: 1 } },
    { kind: 'ride', route: '2', from: { id: '1' }, to: { id: '2' } },
    { kind: 'transfer', at: { id: '2' } },
    { kind: 'ride', route: '4', from: { id: '2' }, to: { id: '3' } },
    { kind: 'walk', final: true, from: { id: '3', lat: 1.01, lon: 1 }, to: { id: null, lat: 1.011, lon: 1 } },
  ] };
  assert.deepEqual(navStages(option).map((s) => s.kind), ['walk', 'board', 'ride', 'change', 'board', 'ride', 'walk', 'arrived']);
  const walkOnly = { legs: [{ kind: 'walk', final: true, from: { id: null, lat: 1, lon: 1 }, to: { id: null, lat: 1.01, lon: 1 } }] };
  assert.deepEqual(navStages(walkOnly).map((s) => s.kind), ['walk', 'arrived']);
});

test('GPS jumps are held until a second fix agrees; poor fixes are ignored', async () => {
  const { filterFix } = await import('./nav-core.js');
  const state = {};
  const fix = (lat, lon, at, accuracy = 8) => ({ lat, lon, at, accuracy });
  assert.ok(filterFix(state, fix(40.7560, -73.9870, 0)));
  assert.ok(filterFix(state, fix(40.75605, -73.9870, 2000))); // ~5.5 m in 2 s: walking
  assert.equal(filterFix(state, fix(40.7580, -73.9870, 3000)), null); // 220 m in 1 s: a jump
  assert.ok(filterFix(state, fix(40.75801, -73.9870, 4000))); // ...but it agrees with itself: accept
  assert.equal(filterFix(state, fix(40.7581, -73.9870, 5000, 300)), null); // vague fix
});

test('smoothing trusts sharp fixes more than vague ones', async () => {
  const { smooth, distanceM } = await import('./nav-core.js');
  const prev = { lat: 40.756, lon: -73.987, accuracy: 10, at: 0 };
  const sharp = smooth(prev, { lat: 40.7562, lon: -73.987, accuracy: 5, at: 1000 });
  const vague = smooth(prev, { lat: 40.7562, lon: -73.987, accuracy: 60, at: 1000 });
  assert.ok(distanceM(prev, sharp) > distanceM(prev, vague) * 3);
  assert.ok(sharp.accuracy < 10);
});

test('the dot snaps to the route when plainly on it, and the camera zooms in near turns', async () => {
  const { snapToRoute, routeBearing, blendHeading, cameraZoom } = await import('./nav-core.js');
  const line = [[40.7560, -73.9870], [40.7578, -73.9870], [40.7578, -73.9850]];
  const near = snapToRoute(line, { lat: 40.7569, lon: -73.98710 }, 10); // ~8 m off
  assert.ok(near.snapped);
  assert.ok(Math.abs(near.lon - -73.9870) < 1e-6);
  assert.ok(!snapToRoute(line, { lat: 40.7569, lon: -73.9880 }, 10).snapped); // a block away
  assert.ok(Math.abs(routeBearing(line, 50) - 0) < 2);
  assert.ok(Math.abs(routeBearing(line, 260) - 90) < 2);
  assert.ok(Math.abs(blendHeading(350, 10, 0.5) - 0) < 0.01);
  assert.equal(cameraZoom(30), 19);
  assert.equal(cameraZoom(500), 17);
});

test('metric distances', async () => {
  const { distanceText } = await import('./walk.js');
  const { setLang } = await import('./i18n.js');
  setLang('en');
  assert.equal(distanceText(123, 'metric'), '120 m');
  assert.equal(distanceText(1530, 'metric'), '1.5 km');
  assert.equal(distanceText(123, 'imperial'), '400 ft');
});

test('smoothing starts over when a fix is far beyond what the old estimate allows', async () => {
  const { smooth } = await import('./nav-core.js');
  const before = { lat: 40.7560, lon: -73.9870, accuracy: 8, at: 0 };
  const after = smooth(before, { lat: 40.6840, lon: -73.9780, accuracy: 10, at: 20000 }); // 8 km later, off the train
  assert.equal(after.lat, 40.6840);
});

test('the full instruction list: distances between turns, passed / next / ahead', () => {
  const rows = turnList(route, 50);
  assert.equal(rows.length, 3);
  assert.deepEqual(rows.map((r) => r.state), ['done', 'next', 'ahead']);
  assert.equal(rows[0].walkM, 0);
  assert.ok(Math.abs(rows[1].walkM - 200) < 3);
  assert.ok(Math.abs(rows[2].walkM - 170) < 5);
  assert.ok(Math.abs(rows[1].aheadM - 150) < 3);
  assert.deepEqual(turnList(route, 300).map((r) => r.state), ['done', 'done', 'next']);
  assert.deepEqual(turnList({ steps: [] }), []);
  assert.deepEqual(turnList(null), []);
});

test('upcoming stops on a ride: the next few with times, and your stop', () => {
  const leg = { stops: [0, 1, 2, 3, 4, 5, 6].map((n) => ({ name: `S${n}`, time: 1000 + n * 100 })) };
  const rows = upcomingStops(leg, 1150);
  assert.deepEqual(rows.map((r) => r.name), ['S2', 'S3', 'S4', 'S6']);
  assert.equal(rows[0].time, 1200);
  assert.ok(rows[3].yours && rows[3].gap);
  assert.deepEqual(upcomingStops(leg, 1450).map((r) => r.name), ['S5', 'S6']);
  assert.ok(!upcomingStops(leg, 1450)[1].gap);
  assert.deepEqual(upcomingStops(leg, 9999).map((r) => r.name), ['S6']);
  const untimed = upcomingStops({ stops: [{ name: 'A' }, { name: 'B' }, { name: 'C' }] }, 0);
  assert.deepEqual(untimed.map((r) => [r.name, r.time]), [['B', null], ['C', null]]);
  assert.deepEqual(upcomingStops({ stops: [{ name: 'A' }] }, 0), []);
});

test('usage events: arrival is counted once per journey, however often the arrived stage is shown', () => {
  const sent = [];
  const countOnce = oncePerJourney((name) => sent.push(name));
  assert.equal(countOnce('nav_arrived'), true);
  assert.equal(countOnce('nav_arrived'), false);
  countOnce('nav_arrived');
  assert.deepEqual(sent, ['nav_arrived']);
  const next = oncePerJourney((name) => sent.push(name)); // a new journey counts again
  next('nav_arrived');
  assert.deepEqual(sent, ['nav_arrived', 'nav_arrived']);
});

// ---------- following the route (BUG-46) ----------

const M_LAT = 1 / 111195;
const M_LON = M_LAT / Math.cos(40.75 * Math.PI / 180);
const at = (x, y) => [40.75 + y * M_LAT, -73.98 + x * M_LON]; // metres east and north of a corner
const WALK_MS = 1.4;

/** A walk along `line` with noisy GPS (repeatable): calls each({fix, truth, total}) every `stepM` metres. */
function simulate(line, accuracy, seed, each, { stepM = 7, from = 0, dwell = 0, position = (d, cum) => pointAlong(line, d, cum) } = {}) {
  let state = seed;
  const random = () => { state = (state * 16807) % 2147483647; return state / 2147483647; };
  const noise = () => Math.sqrt(-2 * Math.log(random())) * Math.cos(2 * Math.PI * random()) * accuracy * 0.5;
  const cum = cumulative(line);
  const total = cum[cum.length - 1];
  let previous = null;
  for (let truth = from; truth <= total; truth += stepM) {
    const [y, x] = position(truth, cum);
    const raw = { lat: y + noise() * M_LAT, lon: x + noise() * M_LON, accuracy, at: (truth / WALK_MS) * 1000 };
    previous = smooth(previous, raw);
    if (each({ raw, fix: previous, truth, total }) === false) return;
  }
  for (let i = 1; i <= dwell; i += 1) { // standing at the end
    const [y, x] = position(total, cum);
    const raw = { lat: y + noise() * M_LAT, lon: x + noise() * M_LON, accuracy, at: (total / WALK_MS + i * 5) * 1000 };
    previous = smooth(previous, raw);
    if (each({ raw, fix: previous, truth: total, total }) === false) return;
  }
}

const WALKS = {
  straight: [at(0, 0), at(0, 300)],
  'around a block': [at(0, 0), at(0, 200), at(80, 200), at(80, 0)],
  'up one side of an avenue and down the other': [at(0, 0), at(0, 200), at(20, 200), at(20, 0)],
  'out and back on one street': [at(0, 0), at(0, 150), at(0, 0), at(100, 0)],
};

test('following the route: noisy GPS never puts you on another part of it', () => {
  for (const [name, geometry] of Object.entries(WALKS)) {
    for (const accuracy of [8, 20, 35]) {
      let wrong = 0, fixes = 0;
      for (let seed = 1; seed <= 60; seed += 1) {
        const walk = { geometry };
        simulate(geometry, accuracy, seed * 7919, ({ raw, fix, truth }) => {
          fixes += 1;
          if (Math.abs(matchRoute(walk, raw, fix).along - truth) > 60) wrong += 1;
        });
      }
      // Under 1% with ordinary city GPS. At 35 m the two sides of an avenue look nearly the same: under 5%.
      assert.ok(wrong / fixes < (accuracy > 20 ? 0.05 : 0.01), `${name}, ${accuracy} m: ${(100 * wrong / fixes).toFixed(1)}% of fixes in the wrong place`);
    }
  }
});

test('following the route: you only arrive near the end, even if the route passes the door before', () => {
  for (const [name, geometry] of Object.entries(WALKS)) {
    for (let seed = 1; seed <= 60; seed += 1) {
      const walk = { geometry };
      let done = null;
      simulate(geometry, 15, seed * 104729, ({ raw, fix, truth, total }) => {
        if (!reachedEnd(walk, fix, matchRoute(walk, raw, fix))) return true;
        done = total - truth;
        return false;
      }, { dwell: 6 });
      assert.ok(done !== null && done < 90, `${name}: arrived ${done} m early`);
    }
  }
});

test('following the route: a shortcut is noticed, and staying at the door counts as arriving', () => {
  const geometry = WALKS['around a block'];
  const walk = { geometry };
  let last = null;
  // Cut straight across from the start corner to the end corner (80 m) instead of 480 m round the block.
  simulate([at(0, 0), at(80, 0)], 8, 42, ({ fix }) => { last = fix; matchRoute(walk, fix); });
  let arrivedAfter = 0;
  for (let i = 1; i <= 6 && !arrivedAfter; i += 1) {
    const fix = { ...last, at: last.at + i * 3000 };
    if (reachedEnd(walk, fix, matchRoute(walk, fix))) arrivedAfter = i;
  }
  assert.ok(arrivedAfter >= 1 && arrivedAfter <= 4, `arrived after ${arrivedAfter} fixes at the door`);
});

test('following the route: reopening half-way finds your place at once, and the same fix twice changes nothing', () => {
  const geometry = WALKS['around a block'];
  const walk = { geometry };
  const [y, x] = pointAlong(geometry, 240);
  const fix = { lat: y, lon: x, accuracy: 10, at: 5000 };
  const place = matchRoute(walk, fix);
  assert.ok(Math.abs(place.along - 240) < 5);
  assert.equal(matchRoute(walk, fix), place);
  assert.ok(Math.abs(matchRoute({ geometry }, { ...fix, accuracy: undefined }).along - 240) < 5);
});

test('following the route: leaving it still shows as off the route', () => {
  const walk = { geometry: WALKS.straight };
  const [y, x] = at(90, 150);
  matchRoute(walk, { lat: at(0, 140)[0], lon: at(0, 140)[1], accuracy: 8, at: 100000 });
  assert.ok(matchRoute(walk, { lat: y, lon: x, accuracy: 8, at: 160000 }).offset > 85);
});

// ---------- missed trains and connections ----------
const T = 1_800_000_000;
const rideLeg = (route, departMin, arriveMin) => ({ kind: 'ride', route, from: { name: `${route} stop` }, depart: T + departMin * 60, arrive: T + arriveMin * 60, minutes: arriveMin - departMin });

test('waiting: the planned train, then the next live one once it has gone', () => {
  const leg = rideLeg('Q', 5, 20);
  assert.deepEqual(boarding(leg, null, 0, T), { at: T + 300, late: 0, overdue: false });
  // live says 6 minutes for a train planned in 5: the same train, not a late one
  assert.deepEqual(boarding(leg, [6, 14], T, T), { at: T + 360, late: 0, overdue: false });
  // 7 minutes on, the planned one has gone and the next is 9 minutes away
  const now = T + 7 * 60;
  assert.deepEqual(boarding(leg, [9], now, now), { at: now + 540, late: 11 * 60, overdue: false });
});

test('waiting: nothing live and long past the planned time says so instead of "now"', () => {
  const leg = rideLeg('Q', 5, 20);
  assert.equal(boarding(leg, [], 0, T + 6 * 60).overdue, false); // a minute late is normal
  const gone = boarding(leg, [], 0, T + 9 * 60);
  assert.deepEqual([gone.at, gone.overdue], [null, true]);
  // live minutes read long ago (the connection dropped) don't count down for ever
  assert.equal(boarding(leg, [2], T, T + 9 * 60).overdue, true);
  assert.deepEqual(boarding({ kind: 'ride' }, null, 0, T), { at: null, late: 0, overdue: false }); // no times at all
});

test('waiting for a bus with no live time: more patience than a train before "it has left" (CL-43)', () => {
  const bus = { ...rideLeg('Q36', 5, 25), mode: 'bus' };
  const train = rideLeg('F', 5, 25);
  const at = (min) => T + (5 + min) * 60; // minutes after the planned departure
  assert.equal(boarding(train, [], 0, at(4)).overdue, true); // trains: as before
  assert.equal(boarding(bus, [], 0, at(4)).overdue, false); // a bus 4 minutes behind is still coming
  assert.deepEqual(boarding(bus, [], 0, at(4)), { at: at(4), late: 0, overdue: false });
  assert.equal(boarding(bus, [], 0, at(5)).overdue, false);
  const gone = boarding(bus, [], 0, at(7));
  assert.deepEqual([gone.at, gone.overdue, gone.late], [null, true, 7 * 60]);
  const shuttle = { ...rideLeg('S', 5, 25), mode: 'shuttle' };
  assert.equal(boarding(shuttle, [], 0, at(4)).overdue, false); // shuttle buses have estimated times only
  // live bus times still win: a bus tracked 2 minutes away is not "left", however late
  assert.deepEqual(boarding(bus, [2], at(8), at(8)), { at: at(10), late: 600, overdue: false });
  assert.ok(BUS_MISSED_AFTER_S > MISSED_AFTER_S);
});

test('waiting for a bus: early, late, live then gone, and one "it has left" per wait (CL-43)', () => {
  const bus = { ...rideLeg('Q36', 5, 25), mode: 'bus' };
  const planned = bus.depart;
  // Early: the planned bus went by early; live shows only the next one, 12 minutes away. Follow it, not the timetable.
  const early = boarding(bus, [12], planned - 120, planned - 60);
  assert.deepEqual(early, { at: planned + 600, late: 600, overdue: false });
  // Late, nothing live: exactly at the limit it's still coming, one second after it has probably left.
  assert.equal(boarding(bus, [], 0, planned + BUS_MISSED_AFTER_S).overdue, false);
  assert.equal(boarding(bus, null, 0, planned + BUS_MISSED_AFTER_S + 1).overdue, true);
  // A live time read a while ago that has now passed doesn't keep the bus "coming" forever.
  assert.equal(boarding(bus, [1], planned, planned + BUS_MISSED_AFTER_S + 60).overdue, true);
  // Minute by minute from 3 minutes before to 15 after, with live times for a while and then none:
  // "it has left" switches on once and stays on, so the warning (alertOnce 'missed:<stage>') fires once.
  const feed = (m) => (m >= 2 && m <= 4 ? [1] : []); // tracked 1 minute away for three polls, then lost
  let flips = 0;
  let was = false;
  for (let m = -3; m <= 15; m += 1) {
    const now = planned + m * 60;
    const { overdue } = boarding(bus, feed(m), now, now);
    if (overdue !== was) flips += 1;
    if (m >= 2 && m <= 4) assert.equal(overdue, false, `minute ${m}: tracked, so not gone`);
    was = overdue;
  }
  assert.equal(flips, 1, 'the overdue state should switch on once and stay on');
  assert.equal(was, true);
});

test('a later train uses up the slack before it delays you', () => {
  const change = { kind: 'transfer', minutes: 8, change_minutes: 3 };
  const next = rideLeg('LIRR', 28, 60);
  const walk = { kind: 'walk', minutes: 5, final: true };
  // Off the first train at :20 as planned, or up to 5 minutes late: same connection, same arrival.
  for (const lateMin of [0, 5]) {
    assert.deepEqual(tripAhead([change, next, walk], T + (20 + lateMin) * 60, { late: lateMin * 60 }), { arrive: T + 65 * 60, missed: null });
  }
  const tooLate = tripAhead([change, next, walk], T + 30 * 60, { late: 600 });
  assert.equal(tooLate.missed, next);
  assert.ok(tooLate.arrive > T + 65 * 60);
});

test('the wait is not counted twice, and your walking pace counts', () => {
  const oldAnswer = { kind: 'transfer', minutes: 8 }; // saved before the server sent change_minutes
  assert.equal(tripAhead([oldAnswer, rideLeg('N', 28, 40)], T + 25 * 60).missed, null);
  // typical times (no clock times): the transfer's minutes are all there is
  assert.equal(tripAhead([oldAnswer, { kind: 'ride', minutes: 10 }], T).arrive, T + 18 * 60);
  assert.equal(tripAhead([{ kind: 'walk', minutes: 10 }], T, { pace: (s) => s * 1.5 }).arrive, T + 15 * 60);
  assert.equal(tripAhead([{ kind: 'walk', minutes: 10, transfer: true }], T, { pace: (s) => s * 1.5 }).arrive, T + 10 * 60);
});

// JFK trips (airtrain.py): the walk between Howard Beach or Jamaica and the terminals is the AirTrain.
const HOWARD_BEACH = { id: 'H03', name: 'Howard Beach-JFK Airport', lat: 40.6604, lon: -73.8302 };
const TERMINAL_4 = { name: 'Terminal 4', lat: 40.6441, lon: -73.7822 };
const airtrainLeg = (from, to) => ({ kind: 'walk', transfer: true, how: 'airtrain', from, to, minutes: 15, walked_minutes: 69,
  airtrain: { fare: 8.75, every_min: [5, 15], timed: false } });
const aRide = { kind: 'ride', route: 'A', from: { id: 'A27', name: '59 St-Columbus Circle', lat: 40.768, lon: -73.982 }, to: HOWARD_BEACH, toward: ['Far Rockaway'] };

test('navigation: the AirTrain is its own step, not a walk to the terminal or a platform change', () => {
  const toAirport = navStages({ legs: [aRide, airtrainLeg(HOWARD_BEACH, TERMINAL_4)] });
  assert.deepEqual(toAirport.map((s) => s.kind), ['board', 'ride', 'change', 'arrived']);
  assert.equal(toAirport[2].airtrain, true);
  assert.deepEqual(airtrainStep(toAirport[2].leg), {
    title: ['airtrain.stepTo', {}],
    how: ['airtrain.stepHow', { min: 5, max: 15, allow: 15 }],
  });
  // Leaving the airport: the first step, titled with the station it takes you to.
  const back = { ...aRide, from: HOWARD_BEACH, to: aRide.from };
  const fromAirport = navStages({ legs: [airtrainLeg(TERMINAL_4, HOWARD_BEACH), back] });
  assert.deepEqual(fromAirport.map((s) => s.kind), ['change', 'board', 'ride', 'arrived']);
  assert.deepEqual(airtrainStep(fromAirport[0].leg).title, ['airtrain.stepFrom', { place: 'Howard Beach-JFK Airport' }]);
  // Any other walk or change is unchanged.
  assert.equal(airtrainStep({ kind: 'walk', from: HOWARD_BEACH, to: TERMINAL_4, minutes: 69 }), null);
  assert.equal(airtrainStep({ kind: 'transfer', how: 'same_platform' }), null);
});

test('shuttle buses (CL-38) are waited for like a bus, and each change says where to go', () => {
  const shuttle = { kind: 'ride', mode: 'shuttle', route: '1' };
  assert.ok(isShuttle(shuttle) && busLike(shuttle) && busLike({ mode: 'bus' }));
  assert.ok(!busLike({ kind: 'ride', route: '1' }) && !isShuttle({ mode: 'bus' }));
  const at = { name: '116 St-Columbia University' };
  assert.deepEqual(changeHow({ kind: 'transfer', how: 'shuttle_stop', at }), ['shuttle.waitHere', { place: at.name }]);
  assert.deepEqual(changeHow({ kind: 'transfer', how: 'from_shuttle', at }), ['shuttle.enter', { place: at.name }]);
  assert.deepEqual(changeHow({ kind: 'transfer', how: 'bus_stop', at }), ['bus.waitHere', { place: at.name }]);
  // Before a boat: the landing, never "the other platform" for trains toward the terminal (#163)
  const terminal = { name: 'St George' };
  assert.deepEqual(changeHow({ kind: 'transfer', how: 'ferry_landing', at: terminal }, 'Whitehall Terminal (Manhattan)'),
    ['nycferry.waitHere', { place: 'St George' }]);
  assert.deepEqual(changeHow({ kind: 'transfer', how: 'same_platform' }), ['trip.howSame', {}]);
  assert.deepEqual(changeHow({ kind: 'transfer', how: 'other_platform' }, 'Uptown'), ['trip.howOther', { place: 'Uptown' }]);
});

test('turn cues: weak GPS names the street without "now" (CL-41)', () => {
  const sure = new Set();
  assert.equal(turnCue(sure, 1, 55, 8), 'soon');
  assert.equal(turnCue(sure, 1, 10, 8), 'now');
  const weak = new Set();
  assert.equal(turnCue(weak, 1, 55, 60), 'soonUnsure');
  assert.equal(turnCue(weak, 1, 10, 60), 'nowUnsure');
  assert.equal(turnCue(weak, 1, 5, 8), null); // said once, even when the GPS gets better
  assert.equal(turnCue(new Set(), 2, 10, CUE_UNSURE_ACCURACY_M), 'now'); // the limit itself is still sure
  assert.equal(turnCue(new Set(), 2, 10, CUE_UNSURE_ACCURACY_M + 1), 'nowUnsure');
  assert.equal(turnCue(new Set(), 2, 10, undefined), 'now'); // no accuracy reported: as before
  const mixed = new Set();
  assert.equal(turnCue(mixed, 3, 50, 70), 'soonUnsure');
  assert.equal(turnCue(mixed, 3, 12, 9), 'now'); // GPS recovered before the corner: a real "now"
});

test('weak-GPS words: a turn says check the street sign, the arrival says look for the entrance (CL-42)', async () => {
  const turn = { type: 'turn', modifier: 'right', name: 'W 14th St' };
  const arrive = { type: 'arrive' };
  assert.equal(unsureCueKey('nowUnsure', turn), 'nav.nowUnsure');
  assert.equal(unsureCueKey('nowUnsure', arrive), 'nav.arriveUnsure');
  assert.equal(unsureCueKey('soonUnsure', arrive), 'nav.soonUnsure'); // "Coming up: Arrive at ..." is right as it is
  assert.equal(unsureCueKey('soonUnsure', turn), 'nav.soonUnsure');
  assert.equal(unsureCueKey('now', arrive), null); // a sure cue keeps its own words
  assert.equal(unsureCueKey(null, turn), null);
  assert.equal(unsureCueKey('nowUnsure', undefined), 'nav.nowUnsure');
  const { NAV_STRINGS } = await import('./i18n-nav.js');
  assert.ok(Object.keys(NAV_STRINGS).length >= 6);
  for (const [lang, table] of Object.entries(NAV_STRINGS)) {
    const words = table['nav.arriveUnsure'];
    assert.ok(words && words.includes('{what}'), `${lang} has nav.arriveUnsure with {what}`);
    assert.notEqual(words, table['nav.nowUnsure'], `${lang}: arrival words differ from the turn's`);
  }
});

test('arriving at the wrong exit: never "arrived", the cue is not repeated, and good GPS sees you are off the route (CL-42)', () => {
  // The planned entrance is the end of a 300 m walk north; the station's other exit is 70 m east of it.
  const geometry = WALKS.straight;
  const wrongExit = at(70, 300);
  const arrive = { type: 'arrive' };
  for (const accuracy of [8, 25, 50, 75]) {
    const walk = { geometry };
    const spoken = new Set();
    const cues = [];
    const cue = (place, acc) => { const c = turnCue(spoken, 1, 300 - place.along, acc); if (c) cues.push(unsureCueKey(c, arrive) || c); };
    // Walk up the street to 30 m short of the entrance, then cross to the other exit.
    simulate([at(0, 0), at(0, 270)], accuracy, 7919, ({ fix }) => { cue(matchRoute(walk, fix), accuracy); }, { stepM: 10 });
    const before = cues.length;
    let arrivedThere = false;
    let offSeen = false;
    const off = {};
    for (let i = 1; i <= 12; i += 1) { // stand at the wrong exit for 12 fixes
      const fix = { lat: wrongExit[0], lon: wrongExit[1], accuracy, at: 1e9 + i * 3000 };
      const place = matchRoute(walk, fix);
      arrivedThere = arrivedThere || reachedEnd(walk, fix, place);
      offSeen = offSeen || offRouteCheck(off, place.offset, accuracy, fix.at).off;
      cue(place, accuracy);
    }
    assert.equal(arrivedThere, false, `${accuracy} m GPS: 70 m from the entrance counted as arrived`);
    assert.ok(cues.length <= 2, `${accuracy} m: cues repeated (${cues})`); // "soon" and "now" at most once each
    if (accuracy <= 25) assert.ok(offSeen, `${accuracy} m: 70 m from the route not seen as off it`);
    if (accuracy > CUE_UNSURE_ACCURACY_M) assert.ok(cues.every((c) => c !== 'now' && c !== 'soon'), `${accuracy} m: a sure cue on weak GPS (${cues})`);
    if (accuracy > CUE_UNSURE_ACCURACY_M && cues.length > before) assert.equal(cues.at(-1), 'nav.arriveUnsure');
  }
});

// A walker up 7th Ave at 1.4 m/s, one fix a second with Gaussian error (each axis 0.6 x accuracy,
// as matchRoute assumes), then east on W 44th St. Where does a plain "turn now" fire?
function walkCues(accuracy, walks = 200) {
  let seed = 11;
  const rnd = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
  const gauss = () => Math.sqrt(-2 * Math.log(rnd())) * Math.cos(2 * Math.PI * rnd());
  const out = { plainEarly: 0, plain: 0, unsure: 0 };
  for (let w = 0; w < walks; w++) {
    const r = { ...route, _cum: null, _match: null };
    const spoken = new Set(); const ff = {}; let sm = null;
    for (let s = 0; s * 1.4 < 330; s++) {
      const d = s * 1.4;
      const lat = A[0] + (B[0] - A[0]) * Math.min(200, d) / 200;
      const lon = A[1] + (C[1] - B[1]) * Math.max(0, d - 200) / 170;
      const sig = accuracy * 0.6;
      const raw = { lat: lat + gauss() * sig / 111000, lon: lon + gauss() * sig / 84000, accuracy, at: s * 1000 };
      const now = filterFix(ff, raw); if (!now) continue;
      sm = smooth(sm, now);
      const g = guidance(r, matchRoute(r, now, sm).along);
      if (g.step?.type !== 'turn') continue;
      const cue = turnCue(spoken, g.next, g.toNext, now.accuracy);
      if (cue === 'now') { out.plain++; if (200 - d > 40) out.plainEarly++; }
      if (cue === 'nowUnsure') out.unsure++;
    }
  }
  return out;
}

test('simulated walks: no plain "turn now" half a block early on weak GPS (CL-41)', () => {
  for (const acc of [40, 60, 80]) {
    const r = walkCues(acc);
    assert.equal(r.plain, 0, `±${acc} m`); // before CL-41: 9-29% of these walks heard "now" 40+ m early
    assert.ok(r.unsure > 0, `±${acc} m still names the turn`);
  }
  const good = walkCues(10);
  assert.equal(good.unsure, 0);
  assert.ok(good.plain >= 190, `${good.plain}`); // good GPS: the plain cue, as before
  assert.equal(good.plainEarly, 0);
});

// CL-58: riding past your stop, or the wrong way. A 2.2 km ride due north along Broadway-ish.
const RIDE = [[40.7000, -73.9900], [40.7100, -73.9900], [40.7200, -73.9900]];
const NORTH_M = 1 / 111195; // degrees of latitude per metre
const rideFix = (dLatM, dLonM, at, accuracy = 15) => ({ lat: 40.72 + dLatM * NORTH_M, lon: -73.99 + dLonM * NORTH_M / Math.cos(40.72 * Math.PI / 180), accuracy, at });

test('rideCheck: two fresh, sharp fixes well past the stop, 20 s apart, say "past"', () => {
  const state = {};
  const t0 = 1_000_000;
  assert.equal(rideCheck(state, RIDE, rideFix(700, 0, t0), t0), null); // one fix is never enough
  const second = rideFix(900, 0, t0 + 25000);
  const alarm = rideCheck(state, RIDE, second, t0 + 25000);
  assert.equal(alarm.kind, 'past');
  assert.ok(Math.abs(alarm.at.lat - second.lat) < 1e-9); // where to plan from
});

test('rideCheck: fixes closer together than the span wait for a later one', () => {
  const state = {};
  const t0 = 1_000_000;
  rideCheck(state, RIDE, rideFix(700, 0, t0), t0);
  assert.equal(rideCheck(state, RIDE, rideFix(750, 0, t0 + 5000), t0 + 5000), null);
  assert.equal(rideCheck(state, RIDE, rideFix(800, 0, t0 + RIDE_OFF_SPAN_MS), t0 + RIDE_OFF_SPAN_MS).kind, 'past');
});

test('rideCheck: the same fix drawn twice counts once', () => {
  const state = {};
  const t0 = 1_000_000;
  const f = rideFix(700, 0, t0);
  rideCheck(state, RIDE, f, t0);
  assert.equal(rideCheck(state, RIDE, f, t0 + 25000 - 1), null); // a stale-ish redraw, not a second opinion
});

test('rideCheck: stale, vague or nearby fixes never raise it', () => {
  const t0 = 1_000_000;
  // From before the tunnel: a minute old.
  let state = {};
  rideCheck(state, RIDE, rideFix(900, 0, t0 - 60000), t0);
  assert.equal(rideCheck(state, RIDE, rideFix(950, 0, t0 - 35000), t0), null);
  // ±80 m.
  state = {};
  rideCheck(state, RIDE, rideFix(900, 0, t0, 80), t0);
  assert.equal(rideCheck(state, RIDE, rideFix(950, 0, t0 + 25000, 80), t0 + 25000), null);
  // 300 m on: still around the station and its exits.
  state = {};
  rideCheck(state, RIDE, rideFix(300, 0, t0), t0);
  assert.equal(rideCheck(state, RIDE, rideFix(320, 0, t0 + 25000), t0 + 25000), null);
  // ±45 m and 420 m: 3x the accuracy (135 m) is less than 400 m, so 400 m decides; 380 m doesn't.
  state = {};
  rideCheck(state, RIDE, rideFix(380, 0, t0, 45), t0);
  assert.equal(rideCheck(state, RIDE, rideFix(380, 0, t0 + 25000, 45), t0 + 25000), null);
});

test('rideCheck: a fix beside the middle of the ride (another branch) stays silent', () => {
  const state = {};
  const t0 = 1_000_000;
  rideCheck(state, RIDE, rideFix(-1100, 1500, t0), t0);
  assert.equal(rideCheck(state, RIDE, rideFix(-1000, 1600, t0 + 25000), t0 + 25000), null);
});

test('rideCheck: going away from where you boarded says "away"', () => {
  const state = {};
  const t0 = 1_000_000;
  rideCheck(state, RIDE, rideFix(-2200 - 600, 0, t0), t0); // 600 m south of the boarding station
  assert.equal(rideCheck(state, RIDE, rideFix(-2200 - 900, 0, t0 + 30000), t0 + 30000).kind, 'away');
});

test('rideCheck: the warning stays through the tunnel and clears on a fresh fix back on the ride', () => {
  const state = {};
  const t0 = 1_000_000;
  rideCheck(state, RIDE, rideFix(700, 0, t0), t0);
  rideCheck(state, RIDE, rideFix(900, 0, t0 + 25000), t0 + 25000);
  // Underground again: no new fix for two minutes. Still warned, still planning from the last good fix.
  const held = rideCheck(state, RIDE, rideFix(900, 0, t0 + 25000), t0 + 145000);
  assert.equal(held.kind, 'past');
  // A sharp fix at the right stop after all (the phone was wrong): gone.
  assert.equal(rideCheck(state, RIDE, rideFix(-50, 0, t0 + 150000), t0 + 150000), null);
  assert.equal(rideCheck(state, RIDE, null, t0 + 160000), null);
});

test('rideCheck: past then away needs its own two fixes', () => {
  const state = {};
  const t0 = 1_000_000;
  rideCheck(state, RIDE, rideFix(700, 0, t0), t0);
  assert.equal(rideCheck(state, RIDE, rideFix(900, 0, t0 + 25000), t0 + 25000).kind, 'past');
  assert.equal(rideCheck(state, RIDE, rideFix(-2900, 0, t0 + 50000), t0 + 50000), null);
  assert.equal(rideCheck(state, RIDE, rideFix(-2950, 0, t0 + 75000), t0 + 75000).kind, 'away');
});

test('rideCheck: no shape (a leg without one) is never checked', () => {
  const t0 = 1_000_000;
  assert.equal(rideCheck({}, [], rideFix(900, 0, t0), t0), null);
  assert.equal(rideCheck({}, undefined, rideFix(900, 0, t0), t0), null);
});

test('captureTime: the phone\'s fix time, clamped for skew; missing or far-future times are not trusted', () => {
  const now = 1_800_000_000_000;
  assert.equal(captureTime(now - 90000, now), now - 90000);
  assert.equal(captureTime(new Date(now - 1000), now), now - 1000);
  assert.equal(captureTime(now + FIX_FUTURE_SKEW_MS - 1, now), now); // a little skew: now
  assert.equal(captureTime(now + FIX_FUTURE_SKEW_MS + 1, now), null);
  for (const bad of [undefined, null, NaN, 0, -5, 'soon']) assert.equal(captureTime(bad, now), null);
});

test('rideCheck: callbacks delivered late carry old fixes, judged by when they were taken (CL-58 review)', () => {
  // Two positions taken 90 s before each callback, delivered 25 s apart: both too old to say anything.
  const state = {};
  const t0 = 1_000_000;
  const delay = 90000;
  for (const [d, at] of [[700, t0], [900, t0 + 25000]]) {
    const taken = captureTime(at - delay, at);
    assert.equal(rideCheck(state, RIDE, rideFix(d, 0, taken), at), null);
  }
  // The same fixes on time say "past".
  const fresh = {};
  rideCheck(fresh, RIDE, rideFix(700, 0, t0), t0);
  assert.equal(rideCheck(fresh, RIDE, rideFix(900, 0, t0 + 25000), t0 + 25000).kind, 'past');
});

test('rideCheck: two lone fixes far apart in time are not paired; a confirmed warning still lasts', () => {
  const t0 = 1_000_000;
  const state = {};
  rideCheck(state, RIDE, rideFix(700, 0, t0), t0);
  const later = t0 + 10 * 60000; // ten minutes on, after a tunnel
  assert.equal(rideCheck(state, RIDE, rideFix(900, 0, later), later), null);
  assert.equal(rideCheck(state, RIDE, rideFix(950, 0, later + 25000), later + 25000).kind, 'past'); // a fresh pair does
  // Just inside the gap, the pair still counts.
  const near = {};
  rideCheck(near, RIDE, rideFix(700, 0, t0), t0);
  assert.equal(rideCheck(near, RIDE, rideFix(900, 0, t0 + RIDE_OFF_GAP_MS), t0 + RIDE_OFF_GAP_MS).kind, 'past');
  // Confirmed, then 10 minutes without a usable fix: kept, and a fresh past fix keeps it.
  assert.equal(rideCheck(near, RIDE, null, t0 + 11 * 60000).kind, 'past');
  assert.equal(rideCheck(near, RIDE, rideFix(1500, 0, t0 + 11 * 60000), t0 + 11 * 60000).kind, 'past');
});
