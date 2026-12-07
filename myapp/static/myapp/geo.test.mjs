import test from 'node:test';
import assert from 'node:assert/strict';
import {distanceKm, elevatorsOutAt, nearest, severity, stationSeverity, walkMinutes, worst} from './geo.js';

const TIMES_SQ = {id: '611', name: 'Times Sq-42 St', lat: 40.7559, lon: -73.9871, lines: ['1', '7', 'N']};
const GRAND_CENTRAL = {id: '610', name: 'Grand Central-42 St', lat: 40.7527, lon: -73.9772, lines: ['4', '7']};
const CONEY = {id: '58', name: 'Coney Island', lat: 40.5774, lon: -73.9812, lines: ['D', 'F', 'N', 'Q']};

test('severity sorts MTA statuses into good, planned, bad and info', () => {
  assert.equal(severity('Good Service'), 'good');
  assert.equal(severity(undefined), 'good');
  assert.equal(severity('Planned - Part Suspended'), 'planned');
  assert.equal(severity('Delays'), 'bad');
  assert.equal(severity('Station Notice'), 'info');
  assert.equal(worst(['good', 'planned', 'good']), 'planned');
  assert.equal(worst(['planned', 'bad']), 'bad');
  assert.equal(worst([]), 'good');
});

test('a station is as bad as its worst line', () => {
  assert.equal(stationSeverity(TIMES_SQ, {N: {status: 'Delays'}, '7': {status: 'Planned - Stations Skipped'}}), 'bad');
  assert.equal(stationSeverity(TIMES_SQ, {'7': {status: 'Planned - Stations Skipped'}}), 'planned');
  assert.equal(stationSeverity(TIMES_SQ, {}), 'good');
});

test('distances and walking times', () => {
  const km = distanceKm(TIMES_SQ, GRAND_CENTRAL);
  assert.ok(km > 0.8 && km < 1.0, `Times Sq to Grand Central is about 0.9 km, got ${km}`);
  assert.equal(walkMinutes(km), 11);
  assert.equal(walkMinutes(0.01), 1);
  const close = nearest([CONEY, GRAND_CENTRAL, TIMES_SQ], TIMES_SQ, 2, TIMES_SQ.id);
  assert.deepEqual(close.map((c) => c.station.id), ['610', '58']);
});

test('elevators out counts only current elevator outages on this station\'s lines', () => {
  const station = {...TIMES_SQ, outage_names: ['Times Sq-42 St', 'Times Square']};
  const outages = [
    {station: 'Times Square', lines: ['7'], type: 'Elevator', upcoming: false},
    {station: 'Times Sq-42 St', lines: ['1'], type: 'Escalator', upcoming: false},
    {station: 'Times Sq-42 St', lines: ['1'], type: 'Elevator', upcoming: true},
    {station: 'Times Sq-42 St', lines: ['A'], type: 'Elevator', upcoming: false},
  ];
  assert.equal(elevatorsOutAt(station, outages), 1);
});
