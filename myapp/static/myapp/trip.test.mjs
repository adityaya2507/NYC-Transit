import test from 'node:test';
import assert from 'node:assert/strict';
import { advisories, departText, departuresFor, firstWait, tradeoffText, getArrivals, rideArrivals, routeWords, routingPrefs, serviceText, savePlan, savedPlan, savedPlanSuits, savedStepFree, SAVED_PLAN_MAX_AGE_MS, commuteDirection, stepFreeNotes, sourceTag, optionCard } from './trip.js';
import { setLang } from './i18n.js';
import { nyDate } from './ny-time.js';

const ride = { kind: 'ride', route: '2', also: ['3'], direction: 'N', minutes: 20 };
const option = (legs) => ({ minutes: legs.reduce((n, l) => n + l.minutes, 0), legs });

test('departures count every line that makes the same ride, in the right direction', () => {
  const arrivals = { arrivals: { N: [{ route: '2', minutes: 1 }, { route: '4', minutes: 2 }, { route: '3', minutes: 5 }], S: [{ route: '2', minutes: 0 }] } };
  assert.deepEqual(departuresFor(ride, arrivals), [1, 5]);
  assert.deepEqual(departuresFor(ride, null), []);
});

test('departuresFor leaves out trains that do not stop where you get off (CL-44)', () => {
  const ride = { route: '2', direction: 'N' };
  const arrivals = { arrivals: { N: [
    { route: '2', minutes: 2, stops_at: false }, // skips your stop, turns short or takes another branch
    { route: '2', minutes: 6, stops_at: true },
    { route: '2', minutes: 9 }, // no stop list (railroads, an older server): kept, as before
  ] } };
  assert.deepEqual(departuresFor(ride, arrivals), [6, 9]);
});

test('a ride asks for its own lines and stop, so other trains cannot crowd its own off the list (CL-45)', async () => {
  const urls = [];
  const realFetch = globalThis.fetch;
  globalThis.fetch = async (url) => { urls.push(String(url)); return { ok: true, json: async () => ({ arrivals: {} }), headers: { get: () => null } }; };
  try {
    await rideArrivals({ route: '2', also: ['3'], from: { id: '334' }, to: { id: '333' } });
    await rideArrivals({ route: 'E', from: { id: '167' } });
    await getArrivals('167'); // the station board: every line, as before
  } finally { globalThis.fetch = realFetch; }
  assert.deepEqual(urls, [
    '/api/arrivals/?station=334&to=333&lines=2,3',
    '/api/arrivals/?station=167&lines=E',
    '/api/arrivals/?station=167',
  ]);
});

test('the wait counts the walk to the platform', () => {
  assert.equal(firstWait(option([ride]), [2, 6]), 2);
  const walkFirst = option([{ kind: 'walk', minutes: 4 }, ride]);
  assert.equal(firstWait(walkFirst, [2, 6, 11]), 2); // the 2-min train leaves before you get there
  assert.equal(firstWait(walkFirst, []), 0);
});

test('typical-time comparisons never throw on a wrong departures shape (P0 /plan/ hang)', () => {
  // map.js once passed an object of every leg's departures here; firstWait threw and /plan/ hung
  const a = { ...option([ride]), minutes: 20, departures: [2, 9] };
  const b = { ...option([ride]), minutes: 25, departures: [4] };
  assert.equal(firstWait(a, { 0: [2, 9] }), 0);
  assert.equal(firstWait(a, [null, 'x', 3]), 3);
  assert.doesNotThrow(() => tradeoffText(b, a, { departures: b.departures, baseDepartures: { 1: [2] } }));
  setLang('en');
  assert.match(tradeoffText(b, a, { departures: [4], baseDepartures: [2] }), /slower/);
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

import { busScheduleOutdated } from './trip.js'; // imports are hoisted; kept here, away from the main import line

test('bus times from a stand-in week are flagged, walks and subway-only trips are not (CL-02)', () => {
  assert.equal(busScheduleOutdated({ bus_schedule_outdated: true, legs: [] }), true);
  assert.equal(busScheduleOutdated({ legs: [{ kind: 'ride', mode: 'bus', schedule_outdated: true }] }), true);
  assert.equal(busScheduleOutdated({ legs: [{ kind: 'ride', mode: 'bus' }, ride] }), false);
  assert.equal(busScheduleOutdated({ walk_only: true, bus_schedule_outdated: true }), false);
  assert.equal(busScheduleOutdated(null), false);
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

test('the last plans are kept on the device and marked when shown again', () => {
  const mem = new Map();
  const store = { getItem: (k) => mem.get(k) ?? null, setItem: (k, v) => mem.set(k, v) };
  const a = { id: '317' }, b = { lat: 40.7, lon: -73.9, name: 'Somewhere' };
  assert.equal(savedPlan(a, b, 0, store), null);
  savePlan(a, b, { options: [{ minutes: 20 }] }, 1000, store);
  const kept = savedPlan(a, b, 2000, store);
  assert.equal(kept.saved_at, 1000);
  assert.equal(kept.options[0].minutes, 20);
  assert.equal(savedPlan(b, a, 2000, store), null); // the other way round is another trip
  assert.equal(savedPlan(a, b, 1000 + SAVED_PLAN_MAX_AGE_MS, store), null); // too old
  for (let i = 0; i < 8; i += 1) savePlan({ id: String(i) }, b, { options: [{}] }, 3000 + i, store);
  assert.equal(JSON.parse(mem.get('nyc-transit-saved-plans')).length, 5);
  savePlan(a, b, { options: [] }, 5000, store);
  assert.equal(savedPlan(a, b, 5001, store), null); // an empty answer is never offered
  const broken = { getItem: () => { throw new Error('blocked'); }, setItem: () => { throw new Error('blocked'); } };
  assert.equal(savedPlan(a, b, 0, broken), null);
  savePlan(a, b, { options: [{}] }, 0, broken); // doesn't throw
});

test('the commute runs out in the morning and back from noon, and can be flipped', () => {
  const saved = { from: { id: 'home' }, to: { id: 'work' } };
  const at = (h) => nyDate(2026, 12, 10, h, 30);
  assert.deepEqual(commuteDirection(saved, at(8)), { from: saved.from, to: saved.to, back: false });
  assert.deepEqual(commuteDirection(saved, at(17)), { from: saved.to, to: saved.from, back: true });
  assert.equal(commuteDirection(saved, at(11)).back, false);
  assert.equal(commuteDirection(saved, at(12)).back, true);
  assert.deepEqual(commuteDirection(saved, at(8), true), { from: saved.to, to: saved.from, back: true });
  assert.equal(commuteDirection(saved, at(18), true).back, false);
});

test('step-free notes: nothing for an ordinary trip or a verified one', () => {
  setLang('en');
  const verified = { accessibility: { status: 'verified', reasons: [], stations: {} } };
  assert.deepEqual(stepFreeNotes({ options: [verified] }, verified), []);
  assert.deepEqual(stepFreeNotes({ step_free_status: 'verified', options: [verified] }, verified), []);
});

test('step-free notes: outages unknown, missing elevator entrance and an unusable end are all said', () => {
  setLang('en');
  const unverified = { accessibility: { status: 'unverified', reasons: ['outages_unknown', 'entrance_unverified'], stations: { entrance_unverified: ['137 St-City College'] } } };
  const keys = stepFreeNotes({ step_free_status: 'unverified' }, unverified).map((n) => n.key);
  assert.deepEqual(keys, ['a11y.noVerified', 'a11y.entranceUnverified']);
  assert.match(stepFreeNotes({ step_free_status: 'unverified' }, unverified)[1].text, /137 St-City College: .*elevator or ramp/);
  const blocked = { accessibility: { status: 'not_step_free', reasons: ['station_not_step_free'], stations: { station_not_step_free: ['1 Av'] } } };
  const notes = stepFreeNotes({ step_free_status: 'not_step_free' }, blocked);
  assert.deepEqual(notes.map((n) => n.key), ['a11y.noVerified', 'a11y.stationNotStepFree']);
  assert.match(notes[1].text, /isn't step-free: 1 Av/);
});

test('step-free notes: an unverified option under a verified answer still names its gap', () => {
  setLang('en');
  const option = { accessibility: { status: 'unverified', reasons: ['entrance_unverified'], stations: { entrance_unverified: ['Jay St-MetroTech'] } } };
  assert.deepEqual(stepFreeNotes({ step_free_status: 'verified' }, option).map((n) => n.key), ['a11y.entranceUnverified']);
  assert.deepEqual(stepFreeNotes({ step_free_status: 'verified' }, { walk_only: true }).map((n) => n.key), ['a11y.streetWalkSteps']);
});

test('step-free notes: say where the street elevator is when it is not on the map (BUG-19)', () => {
  setLang('en');
  const option = { accessibility: { status: 'verified', reasons: [], stations: {}, elevators: [{ station: '14 St-Union Sq', at: ['14 St and 4th Av (NE corner)'] }] }, legs: [ride] };
  const notes = stepFreeNotes({ step_free_status: 'verified' }, option);
  assert.deepEqual(notes.map((n) => n.key), ['a11y.elevatorAt']);
  assert.equal(notes[0].text, '14 St-Union Sq: street elevator at 14 St and 4th Av (NE corner).');
});

test('step-free notes: an elevator whose outages were not checked may be out of service', () => {
  setLang('en');
  const option = { accessibility: { status: 'unverified', reasons: ['outages_unknown'], stations: {}, elevators: [{ station: '14 St-Union Sq', at: ['14 St and 4th Av (NE corner)'], outages_unknown: true }] }, legs: [ride] };
  const notes = stepFreeNotes({ step_free_status: 'unverified' }, option);
  assert.deepEqual(notes.map((n) => n.key), ['a11y.noVerified', 'a11y.elevatorAtUnchecked']);
  assert.match(notes[1].text, /may be out of service/);
});

test('step-free notes: a street walk to or from a station is flagged, because it may use stairs (BUG-32)', () => {
  setLang('en');
  const door = { lat: 40.69, lon: -73.99 };
  const station = { id: 'A41', name: 'Jay St-MetroTech', lat: 40.692, lon: -73.987 };
  const walk = { kind: 'walk', from: door, to: station, minutes: 4 };
  const inside = { kind: 'walk', transfer: true, from: station, to: { ...station, id: 'R29' }, minutes: 2 };
  const verified = { accessibility: { status: 'verified', reasons: [], stations: {} } };
  const withWalk = { ...verified, legs: [walk, ride] };
  assert.deepEqual(stepFreeNotes({ step_free_status: 'verified' }, withWalk).map((n) => n.key), ['a11y.streetWalkSteps']);
  assert.match(stepFreeNotes({ step_free_status: 'verified' }, withWalk)[0].text, /can't avoid steps/);
  assert.deepEqual(stepFreeNotes({ step_free_status: 'verified' }, { ...verified, legs: [inside, ride] }), []);
  const outside = { kind: 'walk', transfer: true, how: 'outside', from: station, to: { ...station, id: 'R29' }, minutes: 3 };
  assert.deepEqual(stepFreeNotes({ step_free_status: 'verified' }, { ...verified, legs: [ride, outside, ride] }).map((n) => n.key), ['a11y.streetWalkSteps']);
  assert.deepEqual(stepFreeNotes({ options: [] }, withWalk), []); // not a step-free plan: nothing
});

test('a replacement shuttle bus has no live times and is named as a free shuttle (CL-38)', () => {
  setLang('en');
  const arrivals = { arrivals: { N: [{ route: '1', minutes: 3 }] } };
  const shuttle = { kind: 'ride', mode: 'shuttle', route: '1', also: [], direction: 'N', minutes: 26, fare_paid: 0 };
  assert.deepEqual(departuresFor(shuttle, arrivals), []); // the 1's trains aren't running on the closed stretch
  assert.deepEqual(departuresFor({ ...shuttle, mode: undefined }, arrivals), [3]);
  const words = routeWords({ legs: [{ ...ride, also: [], route: '1', fare_paid: 3 }, shuttle] });
  assert.equal(words, '1 train ($3.00) → 1 shuttle bus (free)');
});

test('the ride summary names the bus route, not just "Bus" (BUG-64)', () => {
  setLang('en');
  const words = routeWords({ legs: [{ kind: 'ride', mode: 'bus', route: 'Q36', fare_paid: 3 }, { ...ride, also: [], route: 'F', fare_paid: 0 }] });
  assert.equal(words, 'Q36 bus ($3.00) → F train (free)');
});

test('the train after a shuttle bus says free re-entry is unconfirmed (D-014)', async () => {
  const src = await import('node:fs').then((fs) => fs.readFileSync(new URL('./i18n-nav.js', import.meta.url), 'utf8'));
  assert.equal((src.match(/"shuttle\.reentry":/g) || []).length, 6); // every language
  assert.match(src, /"shuttle\.reentry": "Included: re-entry after the shuttle bus is usually free/);
});

test('offline, a step-free search uses only a plan saved from a step-free search (A2-20)', () => {
  const data = {};
  const store = { getItem: (k) => data[k] ?? null, setItem: (k, v) => { data[k] = v; } };
  const a = { id: '317' }, b = { id: '338' }, c = { id: '119' };
  savePlan(a, b, { options: [{ minutes: 20 }], step_free_request: false }, 1000, store); // ordinary search
  savePlan(a, c, { options: [{ minutes: 25 }], step_free_request: true }, 1000, store); // step-free search
  const ordinary = savedPlan(a, b, 2000, store), stepFree = savedPlan(a, c, 2000, store);
  assert.equal(savedPlanSuits(ordinary, { stepFree: true }), false);
  assert.equal(savedPlanSuits(ordinary, { stepFree: false }), true);
  assert.equal(savedPlanSuits(stepFree, { stepFree: true }), true);
  assert.equal(savedPlanSuits(stepFree, { stepFree: false }), true); // a step-free plan suits anyone
  assert.equal(savedPlanSuits({ options: [{}], saved_at: 1 }, { stepFree: true }), false); // an older save that doesn't say
  assert.equal(savedPlanSuits(null, { stepFree: false }), false);
});

// QA3-18: offline, elevators can't be checked, so a saved plan graded "Step-free" when it was made no longer says so.
const stepFreeAnswer = (status, label) => ({
  step_free_request: true, step_free_status: status, elevator_outages_considered: true,
  options: [{ legs: [], labels: ['fastest', label], accessibility: { status, reasons: [], stations: {}, elevators: [{ station: 'Penn', at: ['8 Av'] }] } }],
});
test('a saved step-free plan is shown as not verified, with its elevators unchecked (QA3-18)', () => {
  const data = {};
  const store = { getItem: (k) => data[k] ?? null, setItem: (k, v) => { data[k] = v; } };
  const [a, b] = [{ id: '317' }, { id: '338' }];
  savePlan(a, b, stepFreeAnswer('verified', 'step_free'), 1000, store);
  const kept = savedPlan(a, b, 2000, store);
  assert.equal(kept.step_free_status, 'unverified');
  assert.equal(kept.elevator_outages_considered, false);
  assert.deepEqual(kept.options[0].labels, ['fastest', 'step_free_unverified']);
  assert.equal(kept.options[0].accessibility.status, 'unverified');
  assert.equal(kept.options[0].accessibility.elevators[0].outages_unknown, true);
  assert.ok(stepFreeNotes(kept, kept.options[0]).some((n) => n.key === 'a11y.elevatorAtUnchecked'));
  assert.equal(savedPlanSuits(kept, { stepFree: true }), true); // still offered to a step-free search
});
test('"not step-free" is never softened, and a live or ordinary answer is left alone (QA3-18)', () => {
  const bad = savedStepFree({ ...stepFreeAnswer('not_step_free', 'not_step_free'), saved_at: 1 });
  assert.equal(bad.options[0].accessibility.status, 'not_step_free');
  assert.deepEqual(bad.options[0].labels, ['fastest', 'not_step_free']);
  const live = stepFreeAnswer('verified', 'step_free');
  assert.equal(savedStepFree(live), live);
  const ordinary = { saved_at: 1, options: [{ legs: [], labels: ['fastest'] }] };
  assert.equal(savedStepFree(ordinary), ordinary);
});

test('outdated bus schedules label departure as estimated in sourceTag and avoid duplicate card badge (Jan 2 expiry)', async () => {
  const { parseHTML } = await import('linkedom');
  const prevDoc = globalThis.document;
  const { document } = parseHTML('<!doctype html><html><body></body></html>');
  globalThis.document = document;
  try {
    setLang('en');
    const depart = 1800000000;
    const outdatedBusOption = {
      minutes: 18,
      leave_at: depart,
      arrive_at: depart + 1080,
      bus_schedule_outdated: true,
      legs: [{ kind: 'ride', mode: 'bus', route: 'M15', depart, arrive: depart + 1080, schedule_outdated: true, from: { id: '400001', name: '1 Av' }, to: { id: '400002', name: '14 St' } }],
    };
    const tag = sourceTag(outdatedBusOption);
    assert.match(tag.textContent, /Bus around .* \(estimated\)/);
    assert.doesNotMatch(tag.textContent, /\(scheduled\)/);

    const normalBusOption = {
      ...outdatedBusOption,
      bus_schedule_outdated: false,
      legs: [{ ...outdatedBusOption.legs[0], schedule_outdated: false }],
    };
    assert.match(sourceTag(normalBusOption).textContent, /Bus at .* \(scheduled\)/);

    const nowCard = optionCard(outdatedBusOption, { statuses: {}, alerts: [], when: { mode: 'now' } });
    assert.equal(nowCard.querySelectorAll('.freshness-badge[data-freshness="outdated"]').length, 1);
    assert.equal(nowCard.querySelectorAll('.trip-flag.planned').length, 0, 'avoid duplicate Bus times estimated chip beside freshness badge');

    const laterCard = optionCard(outdatedBusOption, { statuses: {}, alerts: [], when: { mode: 'depart', time: new Date(depart * 1000) } });
    assert.equal(laterCard.querySelectorAll('.freshness-badge').length, 0);
    assert.equal(laterCard.querySelectorAll('.trip-flag.planned').length, 1, 'depart-at mode keeps the Bus times estimated chip');

    // Typical-times fallback while timetable loads: no leave_at, so comparisonCard strips .freshness-badge; flag stays.
    const untimedBusOption = {
      minutes: 18,
      bus_schedule_outdated: true,
      legs: [{ kind: 'ride', mode: 'bus', route: 'M15', schedule_outdated: true, from: { id: '400001', name: '1 Av' }, to: { id: '400002', name: '14 St' } }],
    };
    const untimedCard = optionCard(untimedBusOption, { statuses: {}, alerts: [], when: { mode: 'now' } });
    assert.equal(untimedCard.querySelectorAll('.trip-flag.planned').length, 1, 'untimed outdated bus keeps Bus times estimated flag even in now mode');
  } finally {
    globalThis.document = prevDoc;
  }
});
