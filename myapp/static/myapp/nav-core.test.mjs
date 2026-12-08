import test from 'node:test';
import assert from 'node:assert/strict';
import {
  announcement, arrived, bearing, compassPoint, distanceM, guidance, navStages, offRouteCheck, project, sideOf, straightRoute,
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
