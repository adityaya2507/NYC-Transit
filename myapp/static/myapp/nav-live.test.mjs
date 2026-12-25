// nav-live.js: the spoken boarding cue says express or local when the published patterns do (CL-40).
import test from 'node:test';
import assert from 'node:assert/strict';
import { parseHTML } from 'linkedom';

const { document, window } = parseHTML('<html><body></body></html>');
const store = { getItem: () => null, setItem() {}, removeItem() {} };
Object.assign(globalThis, { document, window, localStorage: store, sessionStorage: store });
globalThis.fetch = async () => { throw new Error('offline'); };
const { trainBoardSpeech } = await import('./nav-live.js');

const ride = (extra) => ({ kind: 'ride', route: 'A', direction: 'S', toward: ['Far Rockaway'], from: { id: 'A24', name: '59 St-Columbus Circle' },
  to: { id: 'A32', name: 'W 4 St' }, stops: [{ id: 'A24' }, { id: 'A27' }, { id: 'A28' }, { id: 'A32' }], ...extra });

test('an express ride says it runs express and which line stops at every station', () => {
  const text = trainBoardSpeech(ride({ service: { type: 'express', skips: 6, local: ['B', 'C'] } }));
  assert.match(text, /^Take the A train toward Far Rockaway\./);
  assert.match(text, /runs express here: it skips 6 stations \(B, C stops at every one\)/);
});

test('a local ride says local; with another line that works too, nothing is claimed', () => {
  assert.match(trainBoardSpeech(ride({ route: 'C', service: { type: 'local' } })), /Local: stops at every station/);
  assert.doesNotMatch(trainBoardSpeech(ride({ route: 'C', also: ['A'], service: { type: 'local' } })), /Local/);
});

test('no published difference, or not the subway: the cue is just the line and direction', () => {
  assert.equal(trainBoardSpeech(ride({ service: null })), 'Take the A train toward Far Rockaway.');
  assert.equal(trainBoardSpeech(ride({ mode: 'lirr', route: 'Babylon', service: { type: 'express', skips: 3, local: [] } })),
    'Take the Babylon train toward Far Rockaway.');
});
