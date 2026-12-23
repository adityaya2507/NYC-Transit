import test from 'node:test';
import assert from 'node:assert/strict';
import {
  announcement, arrived, oncePerJourney, bearing, compassPoint, distanceM, guidance, navStages, offRouteCheck, project, sideOf, straightRoute, turnList, upcomingStops,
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
