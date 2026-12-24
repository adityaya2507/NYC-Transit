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

test('nearby places from OpenStreetMap: named only, nearest first, hours only when listed', async () => {
  const { simplifyOverpass } = await import('./nearby.js');
  const here = { lat: 40.6979, lon: -73.9933 };
  const places = simplifyOverpass({ elements: [
    { type: 'node', lat: 40.6990, lon: -73.9933, tags: { amenity: 'cafe', name: 'Far' } },
    { type: 'way', center: { lat: 40.6980, lon: -73.9933 }, tags: { amenity: 'cafe', name: 'Near', opening_hours: 'Mo-Fr 07:00-18:00', 'addr:housenumber': '1', 'addr:street': 'Clark Street' } },
    { type: 'node', lat: 40.6981, lon: -73.9933, tags: { amenity: 'cafe' } },
  ] }, 'cafe', here);
  assert.deepEqual(places.map((p) => p.name), ['Near', 'Far']);
  assert.equal(places[0].hours, 'Mo-Fr 07:00-18:00');
  assert.equal(places[0].label, '1 Clark Street');
  assert.equal(places[1].hours, undefined);
});

test("suggestions show the kind of place, its area and how far it is", async () => {
  const { categoryOf, placeDetail } = await import("./place-search.js");
  assert.equal(categoryOf("amenity", "restaurant"), "restaurant");
  assert.equal(categoryOf("shop", "hardware"), "shop");
  assert.equal(categoryOf("amenity", "university"), "university");
  const detail = placeDetail({ name: "Joe's Pizza", label: "1 Bedford Avenue, Williamsburg", category: "restaurant", lat: 40.7135, lon: -73.9612 },
    { lat: 40.714, lon: -73.961 });
  assert.match(detail, /Restaurant · 1 Bedford Avenue, Williamsburg · \d+ m/);
  assert.equal(placeDetail({ name: "x", label: "Queens", category: "address", km: 12.4 }), "Queens · 12 km");
});

test("the server search says whether it was offline, slow, down or simply no match", async () => {
  const { searchServer } = await import("./place-search.js");
  const realFetch = globalThis.fetch;
  try {
    globalThis.fetch = async () => ({ ok: true, status: 200, json: async () => ({ results: [], status: "no_match" }) });
    assert.equal((await searchServer("/api/geocode/?q=x")).problem, undefined);
    globalThis.fetch = async () => ({ ok: false, status: 503, json: async () => ({ results: [], status: "outage" }) });
    assert.equal((await searchServer("/api/geocode/?q=x")).problem, "down");
    globalThis.fetch = async () => ({ ok: false, status: 503, json: async () => ({ results: [], status: "timeout" }) });
    assert.equal((await searchServer("/api/geocode/?q=x")).problem, "slow");
    globalThis.fetch = (_, opts) => new Promise((_, reject) => opts.signal.addEventListener("abort", () => reject(Object.assign(new Error("aborted"), { name: "AbortError" }))));
    assert.equal((await searchServer("/api/geocode/?q=x", 20)).problem, "slow");
    globalThis.fetch = async () => { throw new TypeError("Failed to fetch"); };
    assert.equal((await searchServer("/api/geocode/?q=x")).problem, "offline");
  } finally { globalThis.fetch = realFetch; }
});

test("places in New Jersey are left out even inside the box around NYC", async () => {
  const { simplifyPhoton } = await import("./place-search.js");
  const out = simplifyPhoton({ features: [
    { geometry: { coordinates: [-74.1645, 40.7346] }, properties: { name: "Penn Station", state: "New Jersey" } },
    { geometry: { coordinates: [-73.9935, 40.7506] }, properties: { name: "Penn Station", state: "New York" } },
  ] });
  assert.equal(out.length, 1);
  assert.equal(out[0].lon, -73.9935);
});

test('browser Photon is a fallback only, never a duplicate of the server search (MU-03)', async () => {
  const { needsBrowserPhoton, searchPlaces } = await import('./place-search.js');
  assert.equal(needsBrowserPhoton({ results: [{ name: 'x' }], status: 'ok' }), false);
  assert.equal(needsBrowserPhoton({ results: [], status: 'no_match' }), false);
  assert.equal(needsBrowserPhoton({ results: [], degraded: ['photon'] }), true);
  assert.equal(needsBrowserPhoton({ results: [], degraded: ['geosearch'] }), false);
  assert.equal(needsBrowserPhoton({ results: [], problem: 'down' }), true);
  assert.equal(needsBrowserPhoton(null), true);
  assert.equal(needsBrowserPhoton({ problem: 'down' }, true), false); // full search: Nominatim only

  const calls = [];
  const realFetch = globalThis.fetch;
  globalThis.fetch = async (url) => {
    calls.push(String(url));
    if (String(url).startsWith('/api/geocode/')) {
      return { ok: true, status: 200, json: async () => ({ results: [{ name: 'Central Park', label: 'Manhattan', lat: 40.7825, lon: -73.9655 }], status: 'ok' }) };
    }
    return { ok: true, status: 200, json: async () => ({ features: [] }) };
  };
  try {
    const { places } = await searchPlaces('central park');
    assert.deepEqual(places.map((p) => p.name), ['Central Park']);
    assert.equal(calls.filter((u) => u.includes('photon.komoot.io')).length, 0,
      'healthy server answer must not trigger a duplicate browser Photon request');
  } finally { globalThis.fetch = realFetch; }
});
