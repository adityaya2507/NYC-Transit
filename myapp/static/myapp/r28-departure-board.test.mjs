import test from "node:test";
import assert from "node:assert/strict";
import {
  describeDepartureFreshness,
  departureStatusText,
  formatUpdatedTime,
  MAX_FUTURE_SKEW_MS,
  STALE_ARRIVALS_MS,
} from "./departure-board.js";
import { LANGUAGES, STRINGS, t, locale } from "./i18n.js";
import "./i18n-nav.js";

test("describeDepartureFreshness validates timestamps, skew boundaries, partial feeds, and source provenance", () => {
  const now = 1_800_000_000_000;
  const freshSec = Math.floor(now / 1000) - 10;

  assert.equal(describeDepartureFreshness(null, now), "unavailable");
  assert.equal(describeDepartureFreshness({ available: false }, now), "unavailable");
  assert.equal(describeDepartureFreshness({ available: true, source_updated: freshSec }, now), "live");
  assert.equal(describeDepartureFreshness({ available: true, updated: freshSec, live: true }, now), "live");

  // Response-assembly `updated` alone (arrivals.py) must not claim "live"
  assert.equal(describeDepartureFreshness({ available: true, updated: freshSec }, now), "unknown");

  // Missing, null, NaN, and millisecond timestamps must not claim "live"
  assert.equal(describeDepartureFreshness({ available: true }, now), "unknown");
  assert.equal(describeDepartureFreshness({ available: true, updated: null, live: true }, now), "unknown");
  assert.equal(describeDepartureFreshness({ available: true, updated: NaN, live: true }, now), "unknown");
  assert.equal(describeDepartureFreshness({ available: true, updated: 1_800_000_000_000, live: true }, now), "unknown");

  // Past age boundary: 120s live vs 121s stale
  assert.equal(describeDepartureFreshness({ available: true, source_updated: Math.floor((now - STALE_ARRIVALS_MS) / 1000) }, now), "live");
  assert.equal(describeDepartureFreshness({ available: true, source_updated: Math.floor((now - STALE_ARRIVALS_MS - 1000) / 1000) }, now), "stale");

  // Future skew boundary: +60s allowed vs +61s / +3600s rejected as unknown
  assert.equal(describeDepartureFreshness({ available: true, source_updated: Math.floor((now + MAX_FUTURE_SKEW_MS) / 1000) }, now), "live");
  assert.equal(describeDepartureFreshness({ available: true, source_updated: Math.floor((now + MAX_FUTURE_SKEW_MS + 1000) / 1000) }, now), "unknown");
  assert.equal(describeDepartureFreshness({ available: true, source_updated: Math.floor(now / 1000) + 3600 }, now), "unknown");

  // Explicit scheduled, stale, cached, and partial cases
  assert.equal(describeDepartureFreshness({ available: true, updated: freshSec, live: false }, now), "scheduled");
  assert.equal(describeDepartureFreshness({ available: true, updated: freshSec, stale: true }, now), "stale");
  assert.equal(describeDepartureFreshness({ available: true, updated: freshSec, _fromCache: true }, now), "stale");
  assert.equal(describeDepartureFreshness({ available: true, updated: freshSec, saved_at: now - 1000 }, now), "stale");
  assert.equal(describeDepartureFreshness({ available: true, updated: freshSec, complete: false }, now), "partial");
});

test("formatUpdatedTime rejects missing, millisecond, and Invalid Date (1e15) timestamps", () => {
  assert.equal(formatUpdatedTime(undefined), "");
  assert.equal(formatUpdatedTime(null), "");
  assert.equal(formatUpdatedTime(NaN), "");
  assert.equal(formatUpdatedTime(0), "");
  assert.equal(formatUpdatedTime(1_800_000_000_000), "");
  assert.equal(formatUpdatedTime(1e15), "");
  const formatted = formatUpdatedTime(1_800_000_000, "en-US");
  assert.ok(formatted && !formatted.includes("Invalid"), `valid formatted time: ${formatted}`);
});

test("departureStatusText uses neutral/partial wording when source freshness is unknown or incomplete", () => {
  const now = 1_800_000_000_000;
  const freshSec = Math.floor(now / 1000) - 5;

  const neutral = departureStatusText({ available: true, updated: freshSec }, t, locale(), now);
  assert.equal(neutral.state, "unknown");
  assert.equal(neutral.text.includes("Live from the MTA"), false);
  assert.ok(neutral.text.includes("Updated"));

  const implausible = departureStatusText({ available: true, updated: 1e15 }, t, locale(), now);
  assert.equal(implausible.state, "unknown");
  assert.equal(implausible.text.includes("Invalid"), false);
  assert.equal(implausible.text, t("arrivals.updated"));

  const futureSkewed = departureStatusText({ available: true, updated: Math.floor(now / 1000) + 3600 }, t, locale(), now);
  assert.equal(futureSkewed.state, "unknown");
  assert.equal(futureSkewed.text, t("arrivals.updated"));

  const partial = departureStatusText({ available: true, updated: freshSec, complete: false }, t, locale(), now);
  assert.equal(partial.state, "partial");
  assert.ok(partial.text.includes(t("arrivals.partial")));

  for (const lang of Object.keys(LANGUAGES)) {
    assert.ok(STRINGS[lang]["arrivals.updatedAt"], `${lang} has arrivals.updatedAt`);
    assert.ok(STRINGS[lang]["arrivals.updated"], `${lang} has arrivals.updated`);
    assert.ok(STRINGS[lang]["arrivals.partial"], `${lang} has arrivals.partial`);
  }
});
