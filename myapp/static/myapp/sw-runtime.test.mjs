// Runs sw.js against an in-memory Cache Storage and a scripted network, so the offline rules
// (what is kept, under which key, what a rider sees when the server or network fails) are tested
// without a browser.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import { fileURLToPath } from 'node:url';

const dir = path.dirname(fileURLToPath(import.meta.url));
const SOURCE = fs.readFileSync(path.join(dir, 'sw.js'), 'utf8');
const ORIGIN = 'https://transit.test';

function makeCaches() {
  const stores = new Map();
  const keyOf = (req, ignoreSearch) => {
    const url = new URL(typeof req === 'string' ? req : req.url, ORIGIN);
    return ignoreSearch ? url.origin + url.pathname : url.href;
  };
  const open = async (name) => {
    if (!stores.has(name)) stores.set(name, new Map());
    const store = stores.get(name);
    return {
      async put(req, res) { store.set(keyOf(req), res); },
      async match(req, opts = {}) {
        if (!opts.ignoreSearch) return store.get(keyOf(req))?.clone();
        const want = keyOf(req, true);
        for (const [k, v] of store) if (keyOf(k, true) === want) return v.clone();
        return undefined;
      },
      async keys() { return [...store.keys()].map((url) => ({ url })); },
      async delete(req) { return store.delete(keyOf(req)); },
    };
  };
  return { stores, open, async keys() { return [...stores.keys()]; }, async delete(n) { return stores.delete(n); } };
}

/** Load sw.js with `network(url)` answering its fetches. Returns the worker's handlers and state. */
function loadWorker(network) {
  const listeners = {};
  const caches = makeCaches();
  const fetched = [];
  const self = {
    location: { origin: ORIGIN },
    addEventListener: (type, fn) => { listeners[type] = fn; },
    skipWaiting: async () => {},
    clients: { claim: async () => {} },
    registration: { showNotification: async () => {} },
  };
  const fetch = async (req) => {
    const url = new URL(typeof req === 'string' ? req : req.url, ORIGIN);
    fetched.push(url.pathname + url.search);
    return network(url);
  };
  const context = vm.createContext({ self, caches, fetch, Response, Headers, URL, Promise, setTimeout, clearTimeout, console, Error });
  vm.runInContext(SOURCE, context);
  const run = async (type, extra = {}) => {
    let waited;
    const event = { ...extra, waitUntil: (p) => { waited = p; }, respondWith: (p) => { waited = p; event.responded = true; } };
    listeners[type](event);
    return { event, result: await waited };
  };
  return { caches, fetched, run, cacheName: SOURCE.match(/const CACHE = "([^"]+)"/)[1] };
}

const ok = (body = 'ok', init = {}) => new Response(body, { status: 200, ...init });
const request = (pathAndQuery, mode = 'navigate') => ({ url: ORIGIN + pathAndQuery, method: 'GET', mode });
const redirected = (body) => { const r = ok(body); Object.defineProperty(r, 'redirected', { value: true }); return r; };

test('install keeps every reachable file even when some fail (cache.addAll used to keep none)', async () => {
  const w = loadWorker((url) => (url.pathname === '/map/' ? new Response('down', { status: 503 }) : ok(url.pathname)));
  await w.run('install');
  const store = w.caches.stores.get(w.cacheName);
  assert.ok(store.size > 40, `kept ${store.size}`);
  assert.equal(store.has(ORIGIN + '/map/'), false, 'a 503 is not kept as the offline copy');
  assert.equal(store.has(ORIGIN + '/plan/'), true);
});

test('install survives the network being down entirely', async () => {
  const w = loadWorker(() => { throw new TypeError('offline'); });
  await w.run('install');
  assert.equal(w.caches.stores.get(w.cacheName).size, 0);
});

test('pages are kept under their path, not one copy per query string', async () => {
  const w = loadWorker((url) => ok(`page ${url.search}`));
  for (const q of ['?from=a&to=b', '?from=c&to=d', '?from=e&to=f']) {
    const { result } = await w.run('fetch', { request: request('/plan/' + q) });
    assert.equal(await result.text(), `page ${q}`);
  }
  const keys = [...w.caches.stores.get(w.cacheName).keys()];
  assert.deepEqual(keys, [ORIGIN + '/plan/']);
});

test('offline, a planned-trip link opens the kept planner page, marked as a saved copy', async () => {
  let online = true;
  const w = loadWorker(() => { if (!online) throw new TypeError('offline'); return ok('planner'); });
  await w.run('fetch', { request: request('/plan/') });
  online = false;
  const { result } = await w.run('fetch', { request: request('/plan/?from=x&to=y') });
  assert.equal(await result.text(), 'planner');
  assert.equal(result.headers.get('X-From-Cache'), '1');
});

test('a server error during a deploy or cold start shows the saved copy, not the error page', async () => {
  let status = 200;
  const w = loadWorker(() => new Response(status === 200 ? 'lines page' : 'Bad gateway', { status }));
  await w.run('fetch', { request: request('/lines/') });
  status = 502;
  const { result } = await w.run('fetch', { request: request('/lines/') });
  assert.equal(result.status, 200);
  assert.equal(await result.text(), 'lines page');
  assert.equal(result.headers.get('X-From-Cache'), '1');
  // and the error didn't replace the good copy
  const kept = await w.caches.stores.get(w.cacheName).get(ORIGIN + '/lines/').clone().text();
  assert.equal(kept, 'lines page');
});

test('a server error with nothing saved is passed through as it is', async () => {
  const w = loadWorker(() => new Response('Bad gateway', { status: 502 }));
  const { result } = await w.run('fetch', { request: request('/stations/') });
  assert.equal(result.status, 502);
});

test('a redirected answer (e.g. a sign-in bounce) is never kept for offline use', async () => {
  const w = loadWorker(() => redirected('after redirect'));
  const { result } = await w.run('fetch', { request: request('/profile/') });
  assert.equal(await result.text(), 'after redirect');
  assert.equal(w.caches.stores.get(w.cacheName)?.size || 0, 0);
});

test('rarely-changing data with no copy and no network fails cleanly instead of answering nothing', async () => {
  const w = loadWorker(() => { throw new TypeError('offline'); });
  const { result } = await w.run('fetch', { request: request('/api/map/', 'cors') });
  assert.equal(result.type, 'error');
});

test('live data (trips, train times) is never answered from the worker', async () => {
  const w = loadWorker(() => ok('live'));
  for (const p of ['/api/trip/?from=a&to=b', '/api/arrivals/123/', '/api/trains/']) {
    const { event } = await w.run('fetch', { request: request(p, 'cors') });
    assert.equal(event.responded, undefined, p);
  }
});

test('activate drops old caches and old per-trip page copies, keeps the rest', async () => {
  const w = loadWorker(() => ok());
  const old = await w.caches.open('nyc-transit-v1');
  await old.put(ORIGIN + '/', ok());
  const current = await w.caches.open(w.cacheName);
  await current.put(ORIGIN + '/plan/?from=a&to=b', ok());
  await current.put(ORIGIN + '/plan/', ok());
  await current.put(ORIGIN + '/api/line/A?x=1', ok());
  await w.run('activate');
  assert.deepEqual([...w.caches.stores.keys()], [w.cacheName]);
  assert.deepEqual([...w.caches.stores.get(w.cacheName).keys()].sort(), [ORIGIN + '/api/line/A?x=1', ORIGIN + '/plan/']);
});

// ---------- street-map tiles (IN-14 offline stage 1) ----------
const TILE = 'https://tile.openstreetmap.org/15/9650/12318.png';
const tileRequest = (url = TILE) => ({ url, method: 'GET', mode: 'no-cors' });
const settle = () => new Promise((resolve) => setTimeout(resolve, 0));
const tileStore = (w) => w.caches.stores.get(SOURCE.match(/const TILE_CACHE = "([^"]+)"/)[1]);

test('a tile the map has shown is kept, and shown again when the network is down', async () => {
  let online = true;
  const w = loadWorker(() => { if (!online) throw new TypeError('offline'); return ok('png'); });
  const first = await w.run('fetch', { request: tileRequest() });
  assert.equal(await first.result.text(), 'png');
  await settle();
  online = false;
  const { result } = await w.run('fetch', { request: tileRequest() });
  assert.equal(await result.text(), 'png');
});

test('tiles are never fetched ahead: one network request per tile the map asked for', async () => {
  const w = loadWorker(() => ok('png'));
  await w.run('fetch', { request: tileRequest() });
  await settle();
  assert.equal(w.fetched.length, 1);
});

test('online, the map always gets the network tile, not the kept copy', async () => {
  let body = 'old';
  const w = loadWorker(() => ok(body));
  await w.run('fetch', { request: tileRequest() });
  await settle();
  body = 'new';
  const { result } = await w.run('fetch', { request: tileRequest() });
  assert.equal(await result.text(), 'new');
});

test('an opaque tile answer is passed on but not kept', async () => {
  const opaque = () => { const r = new Response(null, { status: 200 }); Object.defineProperty(r, 'type', { value: 'opaque' }); return r; };
  const w = loadWorker(opaque);
  await w.run('fetch', { request: tileRequest() });
  await settle();
  assert.equal(tileStore(w)?.size || 0, 0);
});

test('a kept tile older than a week is not shown offline', async () => {
  let online = true;
  const w = loadWorker(() => { if (!online) throw new TypeError('offline'); return ok('png'); });
  await w.run('fetch', { request: tileRequest() });
  await settle();
  const store = tileStore(w);
  const old = new Headers({ 'X-Kept-At': String(Date.now() - 8 * 24 * 3600 * 1000) });
  store.set(TILE, new Response('png', { status: 200, headers: old }));
  online = false;
  const { result } = await w.run('fetch', { request: tileRequest() });
  assert.equal(result.type, 'error');
});

test('kept tiles stay under the limit, oldest dropped first', async () => {
  const limit = Number(SOURCE.match(/const TILE_LIMIT = (\d+)/)[1]);
  const w = loadWorker(() => ok('png'));
  for (let i = 0; i < limit + 40; i += 1) {
    await w.run('fetch', { request: tileRequest(`https://tile.openstreetmap.org/16/${i}/1.png`) });
    await settle();
  }
  const keys = [...tileStore(w).keys()];
  assert.ok(keys.length <= limit, `kept ${keys.length}`);
  assert.equal(keys.includes('https://tile.openstreetmap.org/16/0/1.png'), false);
  assert.equal(keys.includes(`https://tile.openstreetmap.org/16/${limit + 39}/1.png`), true);
});

test('other sites are left alone, and tiles never go into the app cache', async () => {
  const w = loadWorker(() => ok('x'));
  const { event } = await w.run('fetch', { request: tileRequest('https://photon.komoot.io/api/?q=x') });
  assert.equal(event.responded, undefined);
  await w.run('fetch', { request: tileRequest() });
  await settle();
  assert.equal(w.caches.stores.get(w.cacheName)?.size || 0, 0);
});

test('activate keeps the tile cache', async () => {
  const w = loadWorker(() => ok('png'));
  await w.run('fetch', { request: tileRequest() });
  await settle();
  await w.run('activate');
  assert.equal(tileStore(w).size, 1);
});
