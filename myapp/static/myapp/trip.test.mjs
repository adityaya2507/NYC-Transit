import test from 'node:test';
import assert from 'node:assert/strict';
import { advisories, departText, departuresFor, firstWait, routingPrefs, serviceText } from './trip.js';
import { setLang } from './i18n.js';

const ride = { kind: 'ride', route: '2', also: ['3'], direction: 'N', minutes: 20 };
const option = (legs) => ({ minutes: legs.reduce((n, l) => n + l.minutes, 0), legs });

test('departures count every line that makes the same ride, in the right direction', () => {
  const arrivals = { arrivals: { N: [{ route: '2', minutes: 1 }, { route: '4', minutes: 2 }, { route: '3', minutes: 5 }], S: [{ route: '2', minutes: 0 }] } };
  assert.deepEqual(departuresFor(ride, arrivals), [1, 5]);
  assert.deepEqual(departuresFor(ride, null), []);
});

test('the wait counts the walk to the platform', () => {
  assert.equal(firstWait(option([ride]), [2, 6]), 2);
  const walkFirst = option([{ kind: 'walk', minutes: 4 }, ride]);
  assert.equal(firstWait(walkFirst, [2, 6, 11]), 2); // the 2-min train leaves before you get there
  assert.equal(firstWait(walkFirst, []), 0);
});

test('"departs in" text', () => {
  setLang('en');
  assert.equal(departText([2, 6, 11]), 'Departs in 2, 6 min');
  assert.equal(departText([0]), 'Departs now');
  assert.equal(departText([1, 3], 2), 'Departs in 3 min');
  assert.equal(departText([]), '');
});

test('advisories are active, non-notice alerts on the trip\'s lines', () => {
  const alerts = [
    { active: true, type: 'Delays', routes: ['3'] },
    { active: false, type: 'Delays', routes: ['2'] },
    { active: true, type: 'Station Notice', routes: ['2'] },
    { active: true, type: 'Delays', routes: ['L'] },
  ];
  assert.equal(advisories(['2', '3', '1'], alerts).length, 1);
});

test('routing preferences from Navigation settings become /api/trip/ options', () => {
  assert.deepEqual(routingPrefs({}), { avoid: [], maxWalk: 0 });
  assert.deepEqual(routingPrefs({ avoidBus: true, avoidFerry: true, maxWalk: '800' }), { avoid: ['bus', 'ferry'], maxWalk: 800 });
  assert.deepEqual(routingPrefs({ avoidRail: true, maxWalk: '' }), { avoid: ['rail'], maxWalk: 0 });
  assert.deepEqual(routingPrefs({ maxWalk: 'nonsense' }).maxWalk, 0);
});

test('express / local wording comes only from the stopping patterns', () => {
  setLang('en');
  assert.equal(serviceText({ route: '2', also: ['3'], service: { type: 'express', skips: 12, local: ['1'] } }),
    'The 2 runs express here: it skips 12 stations (1 stops at every one).');
  assert.equal(serviceText({ route: 'A', also: [], service: { type: 'express', skips: 3, local: [] } }), 'The A runs express here: it skips 3 stations.');
  assert.equal(serviceText({ route: '6', also: [], service: { type: 'local' } }), 'Local: stops at every station on the way.');
  assert.equal(serviceText({ route: '1', also: ['2'], service: { type: 'local' } }), ''); // the 2 wouldn't stop everywhere
  assert.equal(serviceText({ route: 'Q43', mode: 'bus', service: { type: 'express', skips: 2 } }), '');
  assert.equal(serviceText({ route: 'G', also: [] }), '');
});
