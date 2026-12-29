// A2-22 (Codex on #3, 8184856133 and 8186475117): after the safety release, nothing kept under the old walking
// rules may come back: not a walk the browser cached for a day, not a saved trip, not a saved navigation.
import test from 'node:test';
import assert from 'node:assert/strict';
import { parseHTML } from 'linkedom';

const { document, window } = parseHTML('<html><body></body></html>');
const data = {};
const store = { getItem: (k) => (k in data ? data[k] : null), setItem: (k, v) => { data[k] = String(v); }, removeItem: (k) => { delete data[k]; } };
Object.assign(globalThis, { document, window, localStorage: store, sessionStorage: store });

// The browser's HTTP cache as it stands after the old site: a routed walk from JFK Terminal 4 to Howard Beach,
// kept for a day under the URL the old code asked for. The new server refuses that walk (404 no_walk).
const OLD_URL = '/api/walk/?from=40.64410,-73.78220&to=40.66050,-73.83020';
const asked = [];
globalThis.fetch = async (url) => {
  asked.push(String(url));
  if (String(url) === OLD_URL) {  // answered from the browser cache, never reaching the server
    return { ok: true, status: 200, headers: { get: () => null }, json: async () => ({ estimated: false, source: 'osrm-foot', geometry: [[40.6441, -73.7822], [40.6605, -73.8302]], steps: [] }) };
  }
  return { ok: false, status: 404, headers: { get: () => null }, json: async () => ({ error: 'No walking path', no_walk: true }) };
};

const { ROUTING_RULES_VERSION, fetchWalk } = await import('./walk.js');
const { savePlan, savedPlan } = await import('./trip.js');
const { savedNav } = await import('./nav-live.js');

test('walk requests name the rules version, so a walk cached under the old URL is never reused', async () => {
  assert.ok(Number.isInteger(ROUTING_RULES_VERSION) && ROUTING_RULES_VERSION >= 2);
  await assert.rejects(fetchWalk({ lat: 40.6441, lon: -73.7822 }, { lat: 40.6605, lon: -73.8302 }), (err) => err.status === 404);
  assert.equal(asked.length, 1);
  assert.notEqual(asked[0], OLD_URL);
  assert.match(asked[0], new RegExp(`[?&]v=${ROUTING_RULES_VERSION}(&|$)`));
});

test('a trip saved under older rules is not offered offline; one saved now is', () => {
  const a = { lat: 40.7178, lon: -74.0431 }, b = { lat: 40.7127, lon: -74.0119 }; // Jersey City -> WTC (C12)
  const key = JSON.stringify([[a.lat, a.lon], [b.lat, b.lon]]);
  const now = 10_000;
  // the old site's save: no rules field; its plan walked 42 minutes across the Hudson
  store.setItem('nyc-transit-saved-plans', JSON.stringify([{ key, at: now - 1000, result: { options: [{ minutes: 44 }] } }]));
  assert.equal(savedPlan(a, b, now, store), null);
  // an older numbered version is refused too
  store.setItem('nyc-transit-saved-plans', JSON.stringify([{ key, at: now - 1000, rules: ROUTING_RULES_VERSION - 1, result: { options: [{ minutes: 44 }] } }]));
  assert.equal(savedPlan(a, b, now, store), null);
  // a plan saved by this code comes back, marked as saved
  savePlan(a, b, { options: [{ minutes: 50 }] }, now, store);
  const kept = savedPlan(a, b, now + 1000, store);
  assert.equal(kept.options[0].minutes, 50);
  assert.equal(kept.saved_at, now);
});

test('a navigation saved under older rules is not resumed; one saved now is', () => {
  const trip = { option: { legs: [] }, stage: 0, routes: { 0: { geometry: [[40.6441, -73.7822], [40.6605, -73.8302]], steps: [] } } };
  store.setItem('nyc-transit-nav', JSON.stringify({ ...trip, at: Date.now() })); // the old site's save
  assert.equal(savedNav(), null);
  store.setItem('nyc-transit-nav', JSON.stringify({ ...trip, at: Date.now(), rules: ROUTING_RULES_VERSION - 1 }));
  assert.equal(savedNav(), null);
  store.setItem('nyc-transit-nav', JSON.stringify({ ...trip, at: Date.now(), rules: ROUTING_RULES_VERSION }));
  assert.equal(savedNav()?.stage, 0);
});
