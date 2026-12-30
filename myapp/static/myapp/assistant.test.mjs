import test from 'node:test';
import assert from 'node:assert/strict';
import { askUrl, parseRequest } from './assistant.js';
import { nyDate, nyParts } from './ny-time.js';

const NOW = nyDate(2026, 12, 10, 14, 0); // Thursday 2 PM in New York

test('trip requests from the assignment', () => {
  const ts = parseRequest('Get me to Times Square before 6 PM', NOW);
  assert.equal(ts.kind, 'trip');
  assert.equal(ts.to, 'times square');
  assert.equal(nyParts(ts.arriveBy).hour, 18);
  assert.equal(nyParts(ts.arriveBy).day, 10);

  const jfk = parseRequest('Find the cheapest way to JFK', NOW);
  assert.equal(jfk.to, 'jfk');
  assert.equal(jfk.pick, 'cheapest');

  const home = parseRequest('Take me home without using buses', NOW);
  assert.equal(home.saved, 'home');
  assert.equal(home.to, null);
  assert.deepEqual(home.avoid, ['bus']);

  const park = parseRequest('Find a step-free route to Central Park', NOW);
  assert.equal(park.to, 'central park');
  assert.equal(park.stepFree, true);

  const walk = parseRequest('Show me a route with less walking', NOW);
  assert.equal(walk.pick, 'least_walking');
  assert.equal(walk.to, null);
});

test('replanning, entrances and nearby places', () => {
  assert.deepEqual(parseRequest('My train was cancelled. Find another route.', NOW), { kind: 'replan' });
  assert.deepEqual(parseRequest('Which subway entrance should I use?', NOW), { kind: 'entrance' });
  const veg = parseRequest('Find a vegetarian restaurant near my destination', NOW);
  assert.equal(veg.kind, 'nearby');
  assert.equal(veg.nearby, 'restaurant');
  assert.equal(veg.at, 'destination');
  assert.equal(veg.note, 'unfiltered'); // we can't filter by diet: the page says so
  assert.equal(parseRequest('coffee near me', NOW).nearby, 'cafe');
});

test('plain place names stay searches', () => {
  for (const q of ['Times Square', '2 Broadway', 'Shake Shack Madison Square Park', 'JFK', '', '   ', '11 Wall St']) {
    assert.equal(parseRequest(q, NOW), null, q);
  }
});

test('times: a time already passed today means tomorrow; bare numbers are not times', () => {
  const morning = parseRequest('get me to work by 9:30am', NOW);
  assert.equal(morning.saved, 'work');
  assert.equal(nyParts(morning.arriveBy).day, 11);
  assert.equal(nyParts(morning.arriveBy).hour, 9);
  assert.equal(nyParts(morning.arriveBy).minute, 30);
  const at = parseRequest('take me to 2 Broadway at 5pm', NOW);
  assert.equal(at.to, '2 broadway');
  assert.equal(nyParts(at.departAt).hour, 17);
  assert.equal(parseRequest('route to Grand Central without the LIRR and no ferry', NOW).avoid.join(), 'rail,ferry');
  assert.equal(parseRequest('take me to college with fewer transfers', NOW).pick, 'fewest_transfers');
});

test('the planner link carries the request text', () => {
  assert.equal(askUrl(' take me home '), '/plan/?ask=take%20me%20home');
});
