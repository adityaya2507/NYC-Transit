import test from 'node:test';
import assert from 'node:assert/strict';
import { parseHTML } from 'linkedom';

const { document, window } = parseHTML('<html><body><div id="box"></div></body></html>');
const store = { getItem: () => null, setItem() {}, removeItem() {} };
Object.assign(globalThis, { document, window, localStorage: store, sessionStorage: store });
globalThis.fetch = async () => { throw new Error('offline'); };
const { runJourney } = await import('./journey.js');

const NOW = Math.floor(Date.now() / 1000);
const stop = (name) => ({ id: name, name });
/** A ride that was due to leave `ago` minutes ago, then a change to a train 5 minutes after it gets in. */
function trip(ago) {
  const ride = (route, from, to, depart) => ({ kind: 'ride', route, direction: 'N', toward: ['X'], from: stop(from), to: stop(to), depart, arrive: depart + 600, minutes: 10,
    stops: [{ ...stop(from), time: depart }, { ...stop(to), time: depart + 600 }] });
  const first = ride('2', 'A', 'B', NOW - ago * 60);
  const second = ride('R', 'B', 'C', first.arrive + 300);
  return { leave_at: first.depart, arrive_at: second.arrive, legs: [first, { kind: 'transfer', at: stop('B'), minutes: 5, change_minutes: 2 }, second] };
}
function show(ago) {
  const box = document.getElementById('box');
  const journey = runJourney(box, { option: trip(ago), to: stop('C'), index: 0, onReroute() {}, onEnd() {} });
  const text = box.querySelector('.journey-card').textContent;
  journey.stop();
  return text;
}

test('waiting: on time shows the planned arrival', () => {
  const text = show(-4);
  assert.match(text, /4 min/);
  assert.match(text, /Arrive/);
  assert.doesNotMatch(text, /has left|too late/);
});

test('waiting: long after the planned train it says so, with no arrival time', () => {
  const text = show(12);
  assert.match(text, /has left/);
  assert.doesNotMatch(text, /Arrive \d/);
});
