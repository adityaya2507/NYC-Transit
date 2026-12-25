// Deleting an account, in an order that can't half-happen.
//
// The server delete goes first and nothing on this device is touched until it
// succeeds: if the sign-in is too old the server says no (401), and the rider
// keeps their account, their alert subscription and the alerts toggle exactly
// as they were. Only a successful delete runs the local cleanup, and that
// cleanup must not call our authenticated API again -- a fresh authenticated
// call would recreate the just-deleted account record.

export const NEEDS_SIGN_IN_STATUS = 401;

/**
 * Run the deletion. `deleteServerAccount` deletes the server record;
 * `cleanup` removes what is left on this device (browser alert subscription,
 * local data, sign-out) and may return details for the caller to report.
 * Resolves { outcome: "deleted", cleanup } or
 * { outcome: "needs-sign-in" | "failed", error }; never throws for a
 * rejected deletion, and cleanup never runs after one.
 */
export async function runAccountDeletion({ deleteServerAccount, cleanup }) {
  try {
    await deleteServerAccount();
  } catch (error) {
    return { outcome: error && error.status === NEEDS_SIGN_IN_STATUS ? "needs-sign-in" : "failed", error };
  }
  let cleanupResult = null;
  try {
    cleanupResult = await cleanup();
  } catch (_) {
    cleanupResult = null; // the account is gone either way; the caller words the result
  }
  return { outcome: "deleted", cleanup: cleanupResult };
}

export const APP_STORAGE_PREFIX = "nyc-transit-"; // every key this app keeps on the device

function clearStorage(storage) {
  if (!storage) return 0;
  const keys = [];
  for (let i = 0; i < storage.length; i += 1) {
    const key = storage.key(i);
    if (key && key.startsWith(APP_STORAGE_PREFIX)) keys.push(key);
  }
  keys.forEach((key) => { try { storage.removeItem(key); } catch (_) {} });
  return keys.length;
}

/**
 * Clear what this app keeps on the device: saved places, commute, trip and
 * search history, preferences (every "nyc-transit-" storage key, local and
 * session) and the service worker's offline caches. Other sites' data and
 * other keys are left alone. Best effort: one failure doesn't stop the rest.
 */
export async function clearLocalData({ local, session, cacheStorage } = {}) {
  const localStore = local === undefined ? globalThis.localStorage : local;
  const sessionStore = session === undefined ? globalThis.sessionStorage : session;
  const cachesStore = cacheStorage === undefined ? globalThis.caches : cacheStorage;
  let removedKeys = 0;
  try { removedKeys += clearStorage(localStore); } catch (_) {}
  try { removedKeys += clearStorage(sessionStore); } catch (_) {}
  let cachesCleared = 0;
  try {
    if (cachesStore) {
      const names = await cachesStore.keys();
      const results = await Promise.allSettled(names.map((name) => cachesStore.delete(name)));
      cachesCleared = results.filter((r) => r.status === "fulfilled" && r.value).length;
    }
  } catch (_) {}
  return { removedKeys, cachesCleared };
}
