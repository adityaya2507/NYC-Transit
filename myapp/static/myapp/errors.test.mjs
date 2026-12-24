import test from "node:test";
import assert from "node:assert/strict";
import { canShowInstallBanner, errorStatus, friendlyError, friendlyErrorText } from "./errors.js";
import { STRINGS } from "./i18n.js";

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

test("502-504 waking copy does not promise a 20-30 second recovery", () => {
  for (const code of [502, 503, 504]) {
    const res = friendlyError(new Error(`HTTP ${code}`), { online: true });
    assert.doesNotMatch(`${res.message} ${res.hint}`, /20\s*[–-]\s*30|seconds?/i);
  }
});

test("offline copy does not claim offline maps or call saved data live", () => {
  const res = friendlyError(new TypeError("Failed to fetch"), { online: false });
  assert.doesNotMatch(`${res.message} ${res.hint}`, /offline maps/i);
  assert.match(res.hint, /saved transit information/i);
  assert.match(res.hint, /reconnect for live/i);
});

test("canShowInstallBanner suppresses during navigation, overlap, standalone, or dismissal", () => {
  const base = { hasPrompt: true, standalone: false, dismissed: false, updateVisible: false, installVisible: false, navigating: false };
  assert.equal(canShowInstallBanner(base), true);
  assert.equal(canShowInstallBanner({ ...base, hasPrompt: false }), false);
  assert.equal(canShowInstallBanner({ ...base, navigating: true }), false);
  assert.equal(canShowInstallBanner({ ...base, updateVisible: true }), false);
  assert.equal(canShowInstallBanner({ ...base, installVisible: true }), false);
  assert.equal(canShowInstallBanner({ ...base, standalone: true }), false);
  assert.equal(canShowInstallBanner({ ...base, dismissed: true }), false);
});

test("new PWA update/install strings are localized in all 6 languages without offline-maps claim", () => {
  const keys = ["net.updatedHint", "net.installTitle", "net.installHint", "net.installAction", "net.installDismiss"];
  for (const lang of ["en", "es", "zh", "bn", "ht", "ru"]) {
    for (const key of keys) {
      assert.ok(STRINGS[lang]?.[key], `missing ${lang}.${key}`);
    }
    assert.doesNotMatch(STRINGS[lang]["net.installHint"], /offline maps|mapas sin conexión|离线地图/i);
  }
});
