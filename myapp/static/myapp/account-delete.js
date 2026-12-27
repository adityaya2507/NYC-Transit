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
 * `confirmedIdentity` is the account id the rider confirmed deleting and
 * `currentIdentity()` reads the signed-in account id now: every stage stays
 * bound to that one identity, so if the sign-in changes mid-flow nothing is
 * deleted for the new account and no cleanup runs against it. `cleanup`
 * receives `stillConfirmed()` and must re-check it before each of its own
 * awaited stages; a change during cleanup is reported as
 * `identityChanged: true` so the caller never signs the new account out.
 * Resolves { outcome: "deleted", cleanup } or
 * { outcome: "needs-sign-in" | "failed" | "identity-changed", error };
 * never throws for a rejected deletion, and cleanup never runs after one.
 */
export async function runAccountDeletion({ deleteServerAccount, cleanup, confirmedIdentity, currentIdentity }) {
  const identityBound = confirmedIdentity !== undefined && typeof currentIdentity === "function";
  // Before the server delete the signed-in account must be exactly the
  // confirmed one. Afterwards, being signed out is the expected state --
  // deleting the Firebase user signs it out -- and there is no other
  // account to protect, so only a different signed-in account counts as
  // a change; otherwise cleanup would skip its own later stages.
  const identityChanged = async (allowSignedOut = false) => {
    if (!identityBound) return false;
    try {
      const current = await currentIdentity();
      if (allowSignedOut && (current === null || current === undefined)) return false;
      return current !== confirmedIdentity;
    } catch (_) { return true; }
  };
  if (await identityChanged()) return { outcome: "identity-changed", error: null };
  try {
    await deleteServerAccount();
  } catch (error) {
    return { outcome: error && error.status === NEEDS_SIGN_IN_STATUS ? "needs-sign-in" : "failed", error };
  }
  if (await identityChanged(true)) {
    // The confirmed account is deleted; the device now belongs to a
    // different sign-in, so its data and subscription are not ours to clear.
    return { outcome: "deleted", cleanup: null, identityChanged: true };
  }
  let cleanupResult = null;
  try {
    cleanupResult = await cleanup(async () => !(await identityChanged(true)));
  } catch (_) {
    cleanupResult = null; // the account is gone either way; the caller words the result
  }
  // The sign-in may have changed while cleanup was awaiting: say so, so the
  // caller's final sign-out step stays bound to the confirmed identity too.
  if (await identityChanged(true)) return { outcome: "deleted", cleanup: cleanupResult, identityChanged: true };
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
      // Only this app's caches ("nyc-transit-v24" and older versions): the
      // Cache Storage area is shared with anything else on this origin.
      const ours = names.filter((name) => name.startsWith(APP_STORAGE_PREFIX));
      const results = await Promise.allSettled(ours.map((name) => cachesStore.delete(name)));
      cachesCleared = results.filter((r) => r.status === "fulfilled" && r.value).length;
    }
  } catch (_) {}
  return { removedKeys, cachesCleared };
}

/**
 * The profile page's whole delete flow, with its dependencies injected so
 * the integration boundary is testable without the DOM. Cleanup order:
 * Firebase sign-in account, browser alert subscription, on-device data --
 * each stage re-checks the confirmed identity, because a different
 * account signing in mid-cleanup must keep its subscription and data.
 * Deleting the Firebase user signs it out (current identity becomes
 * null); that is success, not an identity change, and the later stages
 * still run. The final sign-out only ever signs out the confirmed
 * identity. Resolves the runAccountDeletion result plus `messageKey`,
 * the i18n key for the outcome wording.
 */
export async function deleteConfirmedAccount({
  confirmedIdentity, currentIdentity, deleteServerAccount,
  deleteFirebaseUser, unsubscribeLocalPush, clearLocalData: clearDeviceData, signOut,
}) {
  const result = await runAccountDeletion({
    confirmedIdentity,
    currentIdentity,
    deleteServerAccount,
    cleanup: async (stillConfirmed) => {
      // No authenticated call to our server from here on: it would
      // recreate the record just deleted.
      const firebaseDeleted = await deleteFirebaseUser(confirmedIdentity).catch(() => false);
      if (await stillConfirmed()) await unsubscribeLocalPush().catch(() => {});
      if (await stillConfirmed()) await clearDeviceData();
      return { firebaseDeleted };
    },
  });
  if (result.outcome !== "deleted") return { ...result, messageKey: null };
  const messageKey = result.cleanup && result.cleanup.firebaseDeleted
    ? "profile.deleted" : "profile.deletedSignInRemains";
  if (!result.identityChanged && (await currentIdentity()) === confirmedIdentity) {
    try { await signOut(); } catch (_) {}
  }
  return { ...result, messageKey };
}
