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

test('city answers and OpenStreetMap places merge without repeating a place', async () => {
  const { mergePlaces, simplifyPhoton } = await import('./place-search.js');
  const osm = simplifyPhoton({ features: [
    { geometry: { coordinates: [-73.9656, 40.7826] }, properties: { name: 'Central Park', city: 'New York', osm_value: 'park' } },
    { geometry: { coordinates: [-73.9888, 40.7308] }, properties: { name: "Joe's Pizza", housenumber: '150', street: 'East 14th Street', district: 'Manhattan', osm_value: 'restaurant' } },
    { geometry: { coordinates: [-0.12, 51.5] }, properties: { name: 'Central Park, London' } },
  ] });
  assert.equal(osm.length, 2);
  assert.equal(osm[1].label, '150 East 14th Street, Manhattan');
  const nyc = [{ name: 'Central Park', label: 'Manhattan', lat: 40.7825, lon: -73.9655 }];
  assert.deepEqual(mergePlaces(nyc, osm, 'central park').map((p) => p.name), ['Central Park', "Joe's Pizza"]);
  assert.deepEqual(mergePlaces([], osm, "joe's pizza").map((p) => p.name), ['Central Park', "Joe's Pizza"]);
  const addr = [{ name: '55 Clark Street', label: 'Brooklyn', lat: 40.69785, lon: -73.99333 }];
  assert.equal(mergePlaces(addr, osm, '55 clark')[0].name, '55 Clark Street');
});
