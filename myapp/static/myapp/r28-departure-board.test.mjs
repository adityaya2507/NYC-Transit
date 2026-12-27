import test from "node:test";
import assert from "node:assert/strict";
import { describeDepartureFreshness, departureStatusText, formatUpdatedTime, STALE_ARRIVALS_MS } from "./departure-board.js";
import { t, locale } from "./i18n.js";
import "./i18n-nav.js";

test("describeDepartureFreshness distinguishes live, scheduled, stale, cached, and unavailable feeds", () => {
  const now = 1_700_000_000_000;
  const freshSec = Math.floor(now / 1000) - 10;
  const staleSec = Math.floor((now - STALE_ARRIVALS_MS - 5000) / 1000);

  assert.equal(describeDepartureFreshness(null, now), "unavailable");
  assert.equal(describeDepartureFreshness({ available: false }, now), "unavailable");
  assert.equal(describeDepartureFreshness({ available: true, updated: freshSec }, now), "live");
  assert.equal(describeDepartureFreshness({ available: true, updated: freshSec, live: false }, now), "scheduled");
  assert.equal(describeDepartureFreshness({ available: true, updated: freshSec, stale: true }, now), "stale");
  assert.equal(describeDepartureFreshness({ available: true, updated: freshSec, _fromCache: true }, now), "stale");
  assert.equal(describeDepartureFreshness({ available: true, updated: freshSec, saved_at: now - 1000 }, now), "stale");
  assert.equal(describeDepartureFreshness({ available: true, updated: staleSec }, now), "stale");
});

test("formatUpdatedTime returns empty string for missing or invalid timestamps (never Invalid Date)", () => {
  assert.equal(formatUpdatedTime(undefined), "");
  assert.equal(formatUpdatedTime(null), "");
  assert.equal(formatUpdatedTime(NaN), "");
  assert.equal(formatUpdatedTime(0), "");
  const formatted = formatUpdatedTime(1_700_000_000, "en-US");
  assert.ok(formatted && !formatted.includes("Invalid"), `valid formatted time: ${formatted}`);
});

test("departureStatusText labels stale and scheduled boards honestly instead of claiming Live from the MTA", () => {
  const now = 1_700_000_000_000;
  const staleSec = Math.floor((now - STALE_ARRIVALS_MS - 10_000) / 1000);
  const freshSec = Math.floor(now / 1000) - 5;

  const stale = departureStatusText({ available: true, updated: staleSec }, t, locale(), now);
  assert.equal(stale.state, "stale");
  assert.ok(stale.text.includes(t("freshness.stale")));
  assert.equal(stale.text.includes("Live from the MTA"), false);

  const sched = departureStatusText({ available: true, updated: freshSec, live: false }, t, locale(), now);
  assert.equal(sched.state, "scheduled");
  assert.ok(sched.text.includes(t("preview.scheduled")));
  assert.equal(sched.text.includes("Live from the MTA"), false);

  const live = departureStatusText({ available: true, updated: freshSec }, t, locale(), now);
  assert.equal(live.state, "live");
  assert.ok(live.text.length > 0);
});
