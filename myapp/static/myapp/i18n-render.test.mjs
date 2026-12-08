import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {parseHTML} from 'linkedom';

// The Lines page (lines.html + lines.js) in Spanish, then back to English without a reload.
test('a rider who picked Spanish gets a Spanish Lines page', async () => {
  const template = (name) => readFile(new URL(`../../templates/${name}`, import.meta.url), 'utf8');
  let html = await template('myapp/lines.html');
  for (const [tag, name] of [...html.matchAll(/\{% include "([^"]+)" %\}/g)]) html = html.replace(tag, await template(name));
  const {window, document} = parseHTML(html);
  const store = {'nyc-transit-lang': 'es'};
  Object.assign(globalThis, {window, document, localStorage: {getItem: (k) => store[k] ?? null, setItem: (k, v) => { store[k] = v; }}});
  window.location = {search: '', pathname: '/lines/'};
  window.matchMedia = () => ({matches: false});
  globalThis.setInterval = () => 0;
  globalThis.fetch = async (url) => {
    let body;
    if (String(url).startsWith('/api/status/')) body = {routes: {A: {status: 'Delays', alerts: 1, upcoming: 0}, L: {status: 'Planned - Part Suspended', alerts: 1, upcoming: 2}, G: {status: 'Good Service', alerts: 0, upcoming: 0}, GS: {status: 'Good Service', alerts: 0, upcoming: 0}}};
    else if (String(url).startsWith('/api/alerts/')) body = {alerts: [{id: '1', routes: ['A'], active: true, header: 'A trains are delayed.', type: 'Delays'}]};
    else if (String(url).startsWith('/api/elevators/')) body = {outages: []};
    else if (String(url).startsWith('/api/reliability/')) body = {enough: false, snapshots: 3, collecting_since: '2026-12-07T12:00:00Z', lines: {}, series: []};
    else throw new Error(`Unexpected URL ${url}`);
    return {ok: true, status: 200, json: async () => body};
  };
  const settle = async () => { for (let i = 0; i < 8; i++) await new Promise((r) => setImmediate(r)); };
  await import('./lines.js'); await settle();

  assert.equal(document.querySelector('#lx-title').textContent, 'Red del metro');
  assert.equal(document.querySelector('#lx-board-title').textContent, 'Todas las líneas');
  assert.match(document.querySelector('#lx-headline').textContent, /Problemas en/);
  const trunks = [...document.querySelectorAll('.lx-trunk-name')].map((n) => n.textContent);
  assert.ok(trunks.includes('Lanzaderas'));
  assert.match(document.querySelector('.lx-now-item').textContent, /A trains are delayed/); // MTA text stays English
  assert.match(document.querySelector('#lx-an-body').textContent, /Aún recopilando datos/); // no numbers until there's data

  const picker = document.querySelector('#lang');
  Object.defineProperty(picker, 'value', {get: () => 'en', configurable: true});
  picker.dispatchEvent(new window.Event('change'));
  await settle();
  assert.equal(document.querySelector('#lx-board-title').textContent, 'Every line');
  assert.match(document.querySelector('#lx-headline').textContent, /Problems on/);
});
