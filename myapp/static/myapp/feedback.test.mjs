import test from 'node:test';
import assert from 'node:assert/strict';
import { feedbackBody, FEEDBACK_KINDS } from './feedback.js';

test('a report carries the trip only with consent, and never the page query string', () => {
  const journey = { from: { lat: 40.7 }, to: { id: '338' }, legs: [] };
  const plain = feedbackBody({ kind: 'route', message: '  wrong  ', journey, page: '/plan/?from_lat=40.7&to=338', lang: 'en' });
  assert.deepEqual(plain, { kind: 'route', message: 'wrong', page: '/plan/', lang: 'en' });
  const shared = feedbackBody({ kind: 'route', message: 'x', journey, consent: true });
  assert.equal(shared.consent, true);
  assert.equal(shared.journey, journey);
  assert.equal(feedbackBody({ kind: 'bug', message: 'y'.repeat(3000) }).message.length, 2000);
  assert.equal(FEEDBACK_KINDS.length, 9);
});
