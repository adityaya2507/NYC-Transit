import test from 'node:test';
import assert from 'node:assert/strict';
import { runAccountDeletion } from './account-delete.js';
import { unsubscribeLocalPush } from './push.js';

const rejected = (status) => Object.assign(new Error('no'), { status });

test('a rejected deletion (sign-in too old) touches nothing on the device', async () => {
  let cleaned = 0;
  const result = await runAccountDeletion({
    deleteServerAccount: async () => { throw rejected(401); },
    cleanup: async () => { cleaned += 1; },
  });
  assert.equal(result.outcome, 'needs-sign-in');
  assert.equal(cleaned, 0); // alert subscription and toggle stay as they were
});

test('any other failure also leaves the device untouched', async () => {
  let cleaned = 0;
  const result = await runAccountDeletion({
    deleteServerAccount: async () => { throw rejected(500); },
    cleanup: async () => { cleaned += 1; },
  });
  assert.equal(result.outcome, 'failed');
  assert.equal(cleaned, 0);
});

test('cleanup runs once, after the server delete succeeds', async () => {
  const order = [];
  const result = await runAccountDeletion({
    deleteServerAccount: async () => { order.push('server'); },
    cleanup: async () => { order.push('device'); return { done: true }; },
  });
  assert.equal(result.outcome, 'deleted');
  assert.deepEqual(order, ['server', 'device']);
  assert.deepEqual(result.cleanup, { done: true });
});

test('local unsubscribe makes no server call (one would recreate the account)', async () => {
  const realFetch = globalThis.fetch;
  globalThis.fetch = async () => { throw new Error('must not call the server'); };
  try {
    let unsubscribed = 0;
    const registration = {
      pushManager: { getSubscription: async () => ({ unsubscribe: async () => { unsubscribed += 1; return true; } }) },
    };
    await unsubscribeLocalPush(registration);
    assert.equal(unsubscribed, 1);
    await unsubscribeLocalPush({ pushManager: { getSubscription: async () => null } }); // no subscription: quiet
  } finally {
    globalThis.fetch = realFetch;
  }
});
