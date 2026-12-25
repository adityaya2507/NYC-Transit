// Reusable rider-friendly error classification for NYC Transit Hub.
// Never surface raw fetch/TypeError/HTTP jargon directly to riders.

const STATUS_RE = /\b(?:HTTP|status)\s*(\d{3})\b/i;

/**
 * Extract an HTTP status code if present on an Error object or message.
 * @param {unknown} err
 * @returns {number|null}
 */
export function errorStatus(err) {
  if (!err || typeof err !== "object") return null;
  if (typeof err.status === "number" && err.status >= 100 && err.status <= 599) return err.status;
  if (err.response && typeof err.response.status === "number") return err.response.status;
  const msg = typeof err.message === "string" ? err.message : "";
  const match = msg.match(STATUS_RE);
  return match ? Number(match[1]) : null;
}

/**
 * Convert an Error, string, or HTTP failure into plain, calm rider guidance.
 * Callers may pass `{ online: false }` in tests or override the default browser check.
 *
 * @param {unknown} err
 * @param {{ online?: boolean }} [options]
 * @returns {{ kind: string, message: string, hint: string, retryable: boolean }}
 */
export function friendlyError(err, options = {}) {
  const online = typeof options.online === "boolean"
    ? options.online
    : (typeof navigator !== "undefined" ? navigator.onLine !== false : true);

  if (!online) {
    return {
      kind: "offline",
      message: "You're offline right now.",
      hint: "Saved transit information remains available. Reconnect for live arrivals and routing.",
      retryable: true,
    };
  }

  const name = err && typeof err === "object" && typeof err.name === "string" ? err.name : "";
  const raw = typeof err === "string"
    ? err
    : (err && typeof err === "object" && typeof err.message === "string" ? err.message : "");
  const lower = raw.toLowerCase();
  const status = errorStatus(err);

  if (name === "AbortError" || name === "TimeoutError" || lower.includes("timed out") || lower.includes("timeout") || status === 408) {
    return {
      kind: "timeout",
      message: "The transit feed is taking longer than usual.",
      hint: "Give it a moment and try again.",
      retryable: true,
    };
  }

  if (status === 429 || lower.includes("too many requests") || lower.includes("rate limit")) {
    return {
      kind: "rate_limit",
      message: "Too many requests right now.",
      hint: "Wait a few seconds before trying again.",
      retryable: true,
    };
  }

  if (status === 502 || status === 503 || status === 504 || lower.includes("bad gateway") || lower.includes("service unavailable")) {
    return {
      kind: "waking",
      message: "The service is waking up or temporarily unavailable.",
      hint: "Please try again shortly.",
      retryable: true,
    };
  }

  if (status && status >= 500) {
    return {
      kind: "server",
      message: "Live transit data isn't available right now.",
      hint: "Try again in a moment.",
      retryable: true,
    };
  }

  if (status === 404) {
    return {
      kind: "not_found",
      message: "We couldn't find that information.",
      hint: "Check your selection and try another station or route.",
      retryable: false,
    };
  }

  if (status === 401 || status === 403) {
    return {
      kind: "auth",
      message: "This action needs permission or sign-in.",
      hint: "Sign in again and retry.",
      retryable: false,
    };
  }

  if (name === "TypeError" && (lower.includes("failed to fetch") || lower.includes("networkerror") || lower.includes("load failed"))) {
    return {
      kind: "network",
      message: "We couldn't reach NYC Transit Hub.",
      hint: "Check your signal and try again — cell reception can drop underground.",
      retryable: true,
    };
  }

  return {
    kind: "generic",
    message: "Something went wrong loading this.",
    hint: "Try again in a moment.",
    retryable: true,
  };
}

/**
 * Pure guard for PWA install prompt suppression rules.
 * @param {{ hasPrompt?: boolean, standalone?: boolean, dismissed?: boolean, updateVisible?: boolean, installVisible?: boolean, navigating?: boolean }} state
 * @returns {boolean}
 */
export function canShowInstallBanner(state = {}) {
  return Boolean(state.hasPrompt)
    && !state.standalone
    && !state.dismissed
    && !state.updateVisible
    && !state.installVisible
    && !state.navigating;
}

/**
 * Single-line text suitable for compact toasts or card error headings.
 * @param {unknown} err
 * @param {{ online?: boolean }} [options]
 * @returns {string}
 */
export function friendlyErrorText(err, options = {}) {
  const info = friendlyError(err, options);
  return `${info.message} ${info.hint}`;
}
