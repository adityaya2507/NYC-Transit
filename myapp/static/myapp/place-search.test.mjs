import test from 'node:test';
import assert from 'node:assert/strict';
import { matchStations, parseCoordinates } from './place-search.js';

const stations = [
  { id: '1', name: 'Clark St', lines: ['2', '3'] },
  { id: '2', name: 'Times Sq-42 St', lines: ['1', '2', '3'] },
  { id: '3', name: 'Jay St-MetroTech', lines: ['A', 'C', 'F', 'R'] },
  { id: '4', name: 'Court Sq', lines: ['7', 'G'] },
];

test('coordinates typed as text become a place in NYC', () => {
  assert.deepEqual(parseCoordinates('40.69785, -73.99333'), { lat: 40.69785, lon: -73.99333, name: '40.69785, -73.99333' });
  assert.ok(parseCoordinates('40.69785 -73.99333'));
  assert.equal(parseCoordinates('51.5, -0.12'), null); // London
  assert.equal(parseCoordinates('55 Clark Street'), null);
});

test('station matching needs every word, ignores "station", and knows St/Sq abbreviations', () => {
  assert.deepEqual(matchStations(stations, 'clark st station').map((s) => s.id), ['1']);
  assert.deepEqual(matchStations(stations, 'times square').map((s) => s.id), ['2']);
  assert.deepEqual(matchStations(stations, 'jay metrotech').map((s) => s.id), ['3']);
  assert.deepEqual(matchStations(stations, '55 clark street'), []); // an address, not a station
});
