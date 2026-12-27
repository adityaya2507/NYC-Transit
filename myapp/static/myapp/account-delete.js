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
