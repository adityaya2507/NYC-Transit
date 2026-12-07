import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {parseHTML} from 'linkedom';

test('a rider who picked Spanish gets a Spanish page and headline', async () => {
  const template = (name) => readFile(new URL(`../../templates/${name}`, import.meta.url), 'utf8');
  let html = await template('myapp/dashboard.html');
  for (const [tag, name] of [...html.matchAll(/\{% include "([^"]+)" %\}/g)]) html = html.replace(tag, await template(name));
  const {window, document} = parseHTML(html);
  const store = {'nyc-transit-lang': 'es'};
  Object.assign(globalThis, {window, document, localStorage: {getItem: (k) => store[k] ?? null, setItem: (k, v) => { store[k] = v; }}});
  document.body.dataset.page = 'lines';
  window.location = {search: ''};
  window.matchMedia = () => ({matches: false});
  globalThis.setInterval = () => 0;
  globalThis.fetch = async (url) => {
    let body;
    if (String(url).startsWith('/api/status/')) body = {routes: {A: {status: 'Delays'}, L: {status: 'Planned - Part Suspended'}, G: {status: 'Good Service'}, GS: {status: 'Good Service'}, H: {status: 'Good Service'}}};
    else if (String(url).startsWith('/api/alerts/')) body = {alerts: [{id: '1', routes: ['A'], active: true, header: 'A trains are delayed.', type: 'Delays'}]};
    else if (String(url).startsWith('/api/elevators/')) body = {outages: []};
    else throw new Error(`Unexpected URL ${url}`);
    return {ok: true, json: async () => body};
  };
  const settle = async () => { for (let i = 0; i < 6; i++) await new Promise((r) => setImmediate(r)); };
  await import('./dashboard.js'); await settle();

  assert.equal(document.querySelector('#problems-title').textContent, 'Qué está pasando ahora');
  assert.equal(document.querySelector('#all-title').textContent, 'Todas las líneas');
  const headline = document.querySelector('#headline').textContent.replace(/\s+/g, ' ');
  assert.match(headline, /Retrasos en/);
  assert.match(headline, /Obras programadas en/);
  assert.match(headline, /Buen servicio en el resto/);
  assert.match(document.querySelector('.problem').textContent, /A trains are delayed/); // MTA text stays English
  const subs = [...document.querySelectorAll('.tile-sub')].map((n) => n.textContent);
  assert.deepEqual(subs, ['Calle 42', 'Rockaway']); // shuttles can be told apart
  // (which option the picker shows is checked in a real browser; linkedom doesn't track <select> state)

  // switching back to English updates the page without a reload
  const picker = document.querySelector('#lang');
  picker.querySelector('option[value="en"]').selected = true;
  Object.defineProperty(picker, 'value', {get: () => 'en', configurable: true});
  picker.dispatchEvent(new window.Event('change'));
  assert.equal(document.querySelector('#problems-title').textContent, "What's wrong right now");
  assert.match(document.querySelector('#headline').textContent, /Delays on/);
});
