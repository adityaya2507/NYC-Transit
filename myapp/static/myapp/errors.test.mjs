import test from "node:test";
import assert from "node:assert/strict";
import { errorStatus, friendlyError, friendlyErrorText } from "./errors.js";

test("offline state takes priority over raw errors", () => {
  const res = friendlyError(new TypeError("Failed to fetch"), { online: false });
  assert.equal(res.kind, "offline");
  assert.equal(res.retryable, true);
  assert.doesNotMatch(res.message, /TypeError|Failed to fetch/i);
});

test("classifies timeout and abort errors clearly", () => {
  const err = new Error("The operation was aborted");
  err.name = "AbortError";
  const res = friendlyError(err, { online: true });
  assert.equal(res.kind, "timeout");
  assert.equal(res.retryable, true);
});

test("classifies Render cold-start / gateway 502-504 distinctly", () => {
  for (const code of [502, 503, 504]) {
    const res = friendlyError(new Error(`HTTP ${code}`), { online: true });
    assert.equal(res.kind, "waking");
    assert.match(res.message, /waking up/i);
  }
});

test("classifies 429 rate limit, 500 server, 404 not found, and 401 auth", () => {
  assert.equal(friendlyError({ status: 429 }, { online: true }).kind, "rate_limit");
  assert.equal(friendlyError({ status: 500 }, { online: true }).kind, "server");
  const nf = friendlyError({ response: { status: 404 } }, { online: true });
  assert.equal(nf.kind, "not_found");
  assert.equal(nf.retryable, false);
  const auth = friendlyError({ status: 401 }, { online: true });
  assert.equal(auth.kind, "auth");
  assert.equal(auth.retryable, false);
});

test("classifies browser fetch network failures without leaking jargon", () => {
  const res = friendlyError(new TypeError("Failed to fetch"), { online: true });
  assert.equal(res.kind, "network");
  assert.match(res.hint, /underground/i);
  assert.doesNotMatch(friendlyErrorText(new TypeError("Failed to fetch"), { online: true }), /TypeError|fetch/i);
});

test("errorStatus extracts status from property, response, or message", () => {
  assert.equal(errorStatus({ status: 503 }), 503);
  assert.equal(errorStatus({ response: { status: 404 } }), 404);
  assert.equal(errorStatus(new Error("Request failed with status 429")), 429);
  assert.equal(errorStatus(new Error("plain failure")), null);
  assert.equal(errorStatus(null), null);
});

test("unknown error falls back to calm generic retry copy", () => {
  const res = friendlyError(new Error("Unexpected token < in JSON at position 0"), { online: true });
  assert.equal(res.kind, "generic");
  assert.equal(res.retryable, true);
  assert.doesNotMatch(res.message, /JSON|Unexpected token/i);
});
