import test from 'node:test';
import assert from 'node:assert/strict';
import { distanceText, doorText, isStreetWalk, stepText, walkEnds } from './walk.js';
import { LANGUAGES, STRINGS, setLang } from './i18n.js';
import { NAV_STRINGS } from './i18n-nav.js';

test('turn-by-turn steps read as sentences, with or without a street name', () => {
  setLang('en');
  assert.equal(stepText({ type: 'depart', name: '7th Avenue' }), 'Start on 7th Avenue');
  assert.equal(stepText({ type: 'turn', modifier: 'left', name: 'West 45th Street' }), 'Turn left onto West 45th Street');
  assert.equal(stepText({ type: 'turn', modifier: 'slight right', name: '' }), 'Bear right');
  assert.equal(stepText({ type: 'new name', modifier: 'straight', name: 'Broadway' }), 'Continue onto Broadway');
  assert.equal(stepText({ type: 'end of road', modifier: 'weird', name: '' }), 'Continue straight');
  assert.equal(stepText({ type: 'arrive' }, 'Barclays Center'), 'Arrive at Barclays Center');
});

test('distances in feet up close, miles further away', () => {
  setLang('en');
  assert.equal(distanceText(10), '50 ft');
  assert.equal(distanceText(120), '400 ft');
  assert.equal(distanceText(1056), '0.7 mi');
});

test('entrances and exits name the corner', () => {
  setLang('en');
  const door = { kind: 'elevator', corner: 'NW', streets: '6th Ave & 50th St', lat: 40.76, lon: -73.98 };
  assert.match(doorText(door), /^Enter at NW corner, 6th Ave & 50th St$/);
  assert.match(doorText(door, false), /^Leave by /);
  assert.equal(doorText(null), '');
});

test('only street walks get a walking route, from the exit / to the entrance', () => {
  const door = { kind: 'stairs', corner: 'SE', streets: 'x', lat: 40.70, lon: -73.99 };
  const first = { kind: 'walk', from: { id: null, lat: 40.69, lon: -73.98 }, to: { id: '123', lat: 40.71, lon: -73.99 }, entrance: door };
  assert.ok(isStreetWalk(first));
  assert.deepEqual(walkEnds(first).to, door);
  const last = { kind: 'walk', final: true, from: { id: '9', lat: 40.7, lon: -73.9 }, to: { id: null, lat: 40.71, lon: -73.91 }, exit: door };
  assert.deepEqual(walkEnds(last).from, door);
  assert.ok(!isStreetWalk({ kind: 'walk', transfer: true, from: first.to, to: last.from }));
  assert.ok(!isStreetWalk({ kind: 'walk', from: { id: '1', lat: 1, lon: 1 }, to: { id: '2', lat: 1, lon: 1 } }));
  assert.ok(!isStreetWalk({ kind: 'walk', from: {}, to: {} }));
});

test('every navigation string exists in every language', () => {
  const keys = Object.keys(NAV_STRINGS.en);
  for (const lang of Object.keys(LANGUAGES)) {
    assert.deepEqual(Object.keys(NAV_STRINGS[lang]).sort(), [...keys].sort(), lang);
    for (const key of keys) assert.ok(STRINGS[lang][key], `${lang} ${key}`);
  }
});

test('bus routes are told apart from subway lines', async () => {
  const { isBus } = await import('./components.js');
  for (const r of ['Q43', 'B63', 'Bx12', 'M15-SBS', 'S79-SBS', 'QM68', 'X27', 'SIM1C']) assert.ok(isBus(r), r);
  for (const r of ['A', 'Q', 'M', '7X', 'SI', 'GS', 'FS', 'H', 'S', 'L']) assert.ok(!isBus(r), r);
});
