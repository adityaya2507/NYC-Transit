import test from 'node:test';
import assert from 'node:assert/strict';
import { deleteConfirmedAccount, runAccountDeletion } from './account-delete.js';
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

import { clearLocalData } from './account-delete.js';

const fakeStorage = (entries) => {
  const map = new Map(Object.entries(entries));
  return {
    get length() { return map.size; },
    key: (i) => [...map.keys()][i] ?? null,
    removeItem: (k) => map.delete(k),
    keys: () => [...map.keys()],
  };
};

test('clearLocalData removes every app key and cache, nothing else', async () => {
  const local = fakeStorage({
    'nyc-transit-places': '{}', 'nyc-transit-recent': '[]', 'nyc-transit-commute': '{}',
    'nyc-transit-prefs': '{}', 'nyc-transit-line-station-A': 'x', 'other-site': 'keep',
  });
  const session = fakeStorage({ 'nyc-transit-journey': '{}', keep: '1' });
  const deleted = [];
  const cacheStorage = {
    keys: async () => ['nyc-transit-v15', 'nyc-transit-v14'],
    delete: async (name) => { deleted.push(name); return true; },
  };
  const result = await clearLocalData({ local, session, cacheStorage });
  assert.deepEqual(local.keys(), ['other-site']);
  assert.deepEqual(session.keys(), ['keep']);
  assert.deepEqual(deleted, ['nyc-transit-v15', 'nyc-transit-v14']);
  assert.equal(result.removedKeys, 6);
  assert.equal(result.cachesCleared, 2);
});

test('clearLocalData is best effort when storage or caches are unavailable', async () => {
  assert.deepEqual(await clearLocalData({ local: null, session: null, cacheStorage: null }),
    { removedKeys: 0, cachesCleared: 0 });
});

test('a cleanup failure still reports the account deleted, with no details', async () => {
  const result = await runAccountDeletion({
    deleteServerAccount: async () => {},
    cleanup: async () => { throw new Error('firebase said no'); },
  });
  assert.equal(result.outcome, 'deleted');
  assert.equal(result.cleanup, null); // caller shows the honest "sign-in remains" wording
});

test('clearLocalData leaves other caches on this origin alone', async () => {
  const deleted = [];
  const cacheStorage = {
    keys: async () => ['nyc-transit-v24', 'unrelated-cache', 'nyc-transit-v23', 'workbox-precache'],
    delete: async (name) => { deleted.push(name); return true; },
  };
  const result = await clearLocalData({ local: null, session: null, cacheStorage });
  assert.deepEqual(deleted, ['nyc-transit-v24', 'nyc-transit-v23']);
  assert.equal(result.cachesCleared, 2);
});

test('a sign-in change before deletion deletes nothing', async () => {
  let server = 0; let cleaned = 0;
  const result = await runAccountDeletion({
    confirmedIdentity: 'user-a',
    currentIdentity: () => 'user-b', // a different account signed in after confirming
    deleteServerAccount: async () => { server += 1; },
    cleanup: async () => { cleaned += 1; },
  });
  assert.equal(result.outcome, 'identity-changed');
  assert.equal(server, 0);
  assert.equal(cleaned, 0);
});

test('a sign-in change during deletion skips cleanup for the new account', async () => {
  let identity = 'user-a'; let cleaned = 0;
  const result = await runAccountDeletion({
    confirmedIdentity: 'user-a',
    currentIdentity: () => identity,
    deleteServerAccount: async () => { identity = 'user-b'; }, // session swapped mid-flow
    cleanup: async () => { cleaned += 1; },
  });
  assert.equal(result.outcome, 'deleted');
  assert.equal(result.identityChanged, true);
  assert.equal(result.cleanup, null);
  assert.equal(cleaned, 0); // user-b's subscription, data and sign-in stay untouched
});

// The profile-level flow (deleteConfirmedAccount, as profile.js calls it)
// with the Firebase SDK's normal post-success auth state modelled:
// deleting the Firebase user signs it out, so the current identity
// becomes null part-way through cleanup.
const profileFlow = (overrides = {}) => {
  const state = { identity: 'user-a', stages: [] };
  const deps = {
    confirmedIdentity: 'user-a',
    currentIdentity: () => state.identity,
    deleteServerAccount: async () => { state.stages.push('server'); },
    deleteFirebaseUser: async (uid) => {
      state.stages.push(`firebase:${uid}`);
      state.identity = null; // the SDK signs the deleted user out
      return true;
    },
    unsubscribeLocalPush: async () => { state.stages.push('unsubscribe'); },
    clearLocalData: async () => { state.stages.push('clear-local-data'); },
    signOut: async () => { state.stages.push('sign-out'); },
    ...overrides,
  };
  return { state, run: () => deleteConfirmedAccount(deps) };
};

test('ordinary successful deletion runs every cleanup stage and the final message', async () => {
  const { state, run } = profileFlow();
  const result = await run();
  assert.equal(result.outcome, 'deleted');
  assert.equal(result.identityChanged, undefined); // signed out by the deletion itself
  assert.equal(result.messageKey, 'profile.deleted');
  // Firebase deletion signs user-a out; the subscription and on-device
  // data stages must still run, and no extra sign-out is needed.
  assert.deepEqual(state.stages, ['server', 'firebase:user-a', 'unsubscribe', 'clear-local-data']);
});

test('a different account signing in during cleanup keeps its data and sign-in', async () => {
  const { state, run } = profileFlow({
    deleteFirebaseUser: async () => { state.stages.push('firebase'); state.identity = 'user-b'; return true; },
  });
  const result = await run();
  assert.equal(result.outcome, 'deleted');
  assert.equal(result.identityChanged, true);
  assert.deepEqual(state.stages, ['server', 'firebase']); // no unsubscribe, clear or sign-out for user-b
});

test('a rejected deletion at the profile boundary touches nothing', async () => {
  const { state, run } = profileFlow({
    deleteServerAccount: async () => { state.stages.push('server'); throw rejected(401); },
  });
  const result = await run();
  assert.equal(result.outcome, 'needs-sign-in');
  assert.equal(result.messageKey, null);
  assert.deepEqual(state.stages, ['server']);
  assert.equal(state.identity, 'user-a');
});

test('if the Firebase account cannot be removed, cleanup still runs and wording says so', async () => {
  const { state, run } = profileFlow({
    deleteFirebaseUser: async () => { state.stages.push('firebase'); return false; },
  });
  const result = await run();
  assert.equal(result.outcome, 'deleted');
  assert.equal(result.messageKey, 'profile.deletedSignInRemains');
  assert.deepEqual(state.stages,
    ['server', 'firebase', 'unsubscribe', 'clear-local-data', 'sign-out']);
});
