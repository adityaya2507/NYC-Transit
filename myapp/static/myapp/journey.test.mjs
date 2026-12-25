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

test('journey: the AirTrain step at JFK says to take the AirTrain, not to walk or change platforms', () => {
  const howardBeach = { id: 'H03', name: 'Howard Beach-JFK Airport', lat: 40.6604, lon: -73.8302 };
  const terminal = { name: 'Terminal 4', lat: 40.6441, lon: -73.7822 };
  const ride = { kind: 'ride', route: 'A', direction: 'S', toward: ['Far Rockaway'], from: stop('A'), to: howardBeach, depart: NOW - 1800, arrive: NOW - 60, minutes: 29,
    stops: [{ ...stop('A'), time: NOW - 1800 }, { ...howardBeach, time: NOW - 60 }] };
  const airtrain = { kind: 'walk', transfer: true, final: true, how: 'airtrain', from: howardBeach, to: terminal, minutes: 15, walked_minutes: 69,
    airtrain: { fare: 8.75, every_min: [5, 15], timed: false } };
  const option = { leave_at: ride.depart, arrive_at: NOW + 840, times_estimated: true, legs: [ride, airtrain] };
  const box = document.getElementById('box');
  const journey = runJourney(box, { option, to: terminal, index: 2, onReroute() {}, onEnd() {} });
  const card = box.querySelector('.journey-card');
  const text = card.textContent;
  const timeline = box.textContent;
  journey.stop();
  assert.ok(card.classList.contains('change'));
  assert.match(text, /AirTrain/);
  assert.match(text, /every 5–15 min/);
  assert.doesNotMatch(text, /Walk to Terminal 4|other platform/i);
  assert.doesNotMatch(timeline, /Walk 69 min|Walk 15 min/);
});

test('journey: the boarding card says express or local before you board (CL-40), and not during the ride', () => {
  const box = document.getElementById('box');
  const option = trip(-4);
  option.legs[0].service = { type: 'express', skips: 4, local: ['1'] };
  const card = (index) => {
    const journey = runJourney(box, { option, to: stop('C'), index, onReroute() {}, onEnd() {} });
    try { return box.querySelector('.journey-card').textContent; } finally { journey.stop(); }
  };
  assert.match(card(0), /The 2 runs express here: it skips 4 stations \(1 stops at every one\)/);
  assert.doesNotMatch(card(1), /runs express/);
});
