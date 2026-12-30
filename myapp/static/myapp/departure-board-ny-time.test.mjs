// The departure board's "updated" time is New York time, like every other clock (#220 and #244 together).
process.env.TZ = "Asia/Kolkata"; // a rider's phone set to another time zone
import test from "node:test";
import assert from "node:assert/strict";
const { departureStatusText, formatUpdatedTime } = await import("./departure-board.js");

const NOON_IN_NEW_YORK = Date.UTC(2026, 11, 30, 17, 0, 0) / 1000;

test("a phone in another time zone still sees New York time", () => {
  assert.notEqual(new Date(NOON_IN_NEW_YORK * 1000).getHours(), 12, "the test phone isn't on New York time");
  assert.match(formatUpdatedTime(NOON_IN_NEW_YORK, "en-US"), /^12:00:00\sPM$/);
  const status = departureStatusText({ live: true, updated: NOON_IN_NEW_YORK }, (key, vars) => `${key} ${vars?.time ?? ""}`, "en-US", NOON_IN_NEW_YORK * 1000);
  assert.equal(status.state, "live");
  assert.match(status.text, /12:00:00/);
});
test("a missing or impossible time shows no clock", () => {
  assert.equal(formatUpdatedTime(undefined, "en-US"), "");
  assert.equal(formatUpdatedTime(1.8e12, "en-US"), "");
});
