// Cross-timezone regression suite verifying New York time display, depart/arrive entry,
// midnight rollover, commute direction, and DST transitions across device time zones.
import test from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";

import {
  NYC_TIME_ZONE,
  addNyIsoDays,
  nextNyAt,
  nyClockText,
  nyDate,
  nyDateText,
  nyDateTimeText,
  nyDayKey,
  nyInputValue,
  nyNoonFromIso,
  nyParts,
} from "./ny-time.js";

const DEVICE_ZONES = ["America/New_York", "UTC", "Asia/Kolkata", "Pacific/Auckland"];
const HERE = fileURLToPath(new URL(".", import.meta.url));
const TRIP_HREF = new URL("./trip.js", import.meta.url).href;
const ASSISTANT_HREF = new URL("./assistant.js", import.meta.url).href;
const LINES_COMMON_HREF = new URL("./lines-common.js", import.meta.url).href;
const SHELL_HREF = new URL("./shell.js", import.meta.url).href;
const NY_TIME_HREF = new URL("./ny-time.js", import.meta.url).href;

const DISPLAY_CASES = [
  ["2026-07-15T13:00:00Z", "9:00 AM", "09:00"], // summer EDT
  ["2026-12-28T14:00:00Z", "9:00 AM", "09:00"], // winter EST
  ["2026-12-28T05:00:00Z", "12:00 AM", "00:00"], // midnight
  ["2026-12-28T04:59:00Z", "11:59 PM", "23:59"], // before midnight
  ["2027-03-14T06:59:00Z", "1:59 AM", "01:59"], // 2027 spring forward before jump
  ["2027-03-14T07:00:00Z", "3:00 AM", "03:00"], // 2027 spring forward after jump
  ["2027-11-07T05:30:00Z", "1:30 AM", "01:30"], // 2027 fall back first 1:30 AM
  ["2027-11-07T06:30:00Z", "1:30 AM", "01:30"], // 2027 fall back second 1:30 AM
];

test("ny-time helpers match New York wall clock across DST transitions and midnight rollover", () => {
  assert.equal(NYC_TIME_ZONE, "America/New_York");

  // 8:00 AM EDT -> depart/arrive 09:00 same day (13:00Z)
  const now8amEDT = new Date("2026-07-15T12:00:00Z");
  assert.equal(nextNyAt(9, 0, now8amEDT).toISOString(), "2026-07-15T13:00:00.000Z");
  // 7:00 AM EDT has passed -> tomorrow 07:00 EDT (11:00Z)
  assert.equal(nextNyAt(7, 0, now8amEDT).toISOString(), "2026-07-16T11:00:00.000Z");

  // 23:30 EDT (= 03:30Z / 09:00 IST next day) asking 00:15 -> 00:15 EDT next NY morning (04:15Z)
  const now1130pmEDT = new Date("2026-07-16T03:30:00Z");
  assert.equal(nyDayKey(now1130pmEDT), "2026-07-15");
  assert.equal(nextNyAt(0, 15, now1130pmEDT).toISOString(), "2026-07-16T04:15:00.000Z");

  // 2026 Spring forward (2026-03-08 02:00 EST -> 03:00 EDT): 09:00 is 13:00Z (-04:00)
  const springBefore = new Date("2026-03-08T05:30:00Z"); // 00:30 EST
  assert.equal(nextNyAt(9, 0, springBefore).toISOString(), "2026-03-08T13:00:00.000Z");
  assert.equal(nyParts(nextNyAt(2, 30, springBefore)).hour, 3); // nonexistent 02:30 jumps to 03:30 EDT

  // 2026 Fall back (2026-11-01 02:00 EDT -> 01:00 EST): 09:00 is 14:00Z (-05:00)
  const fallBefore = new Date("2026-11-01T04:30:00Z"); // 00:30 EDT
  assert.equal(nextNyAt(9, 0, fallBefore).toISOString(), "2026-11-01T14:00:00.000Z");
  // Ambiguous 01:30 resolves to first occurrence (01:30 EDT = 05:30Z)
  assert.equal(nextNyAt(1, 30, fallBefore).toISOString(), "2026-11-01T05:30:00.000Z");

  // Calendar arithmetic never drifts across 23h DST jump
  assert.equal(addNyIsoDays("2026-03-08", 1), "2026-03-09");
  assert.equal(addNyIsoDays("2026-11-01", 1), "2026-11-02");
  assert.equal(nyDayKey(nyNoonFromIso("2026-03-08")), "2026-03-08");
  assert.equal(nyDateText(nyDate(2026, 3, 8, 12, 0), "en-US", { month: "short", day: "numeric" }), "Mar 8");
  assert.equal(nyDateTimeText(new Date("2026-07-15T13:00:00Z"), "en-US", { hour: "numeric", minute: "2-digit" }).replace(/\u202f/g, " "), "9:00 AM");

  // Saturday 23:30 EDT is already Sunday 03:30 UTC / 09:00 IST, but must stay Saturday 23:30 in NYC
  const satLateNY = new Date("2026-12-27T04:30:00Z"); // Sat Dec 26 23:30 EST in NY (Sun in UTC/IST!)
  assert.equal(nyDayKey(satLateNY), "2026-12-26");
  assert.equal(nyParts(satLateNY).weekday, 6);
  assert.equal(nyParts(satLateNY).hour, 23);
});

function probeZone(zone) {
  const script = `
    globalThis.localStorage = { getItem: () => null, setItem() {}, removeItem() {} };
    const { clockText, etaText, commuteDirection, tripTimes } = await import(${JSON.stringify(TRIP_HREF)});
    const { parseRequest } = await import(${JSON.stringify(ASSISTANT_HREF)});
    const { range } = await import(${JSON.stringify(LINES_COMMON_HREF)});
    const { when } = await import(${JSON.stringify(SHELL_HREF)});
    const { nextNyAt, nyClockText, nyInputValue, nyParts } = await import(${JSON.stringify(NY_TIME_HREF)});
    const norm = (s) => s.replace(/\\u202f/g, " ");

    const cases = ${JSON.stringify(DISPLAY_CASES)};
    const displays = cases.map(([iso]) => [norm(clockText(new Date(iso))), nyInputValue(new Date(iso))]);

    const now8amEDT = new Date("2026-07-15T12:00:00Z"); // 08:00 EDT / 17:30 IST
    const now1130pmEDT = new Date("2026-07-16T03:30:00Z"); // 23:30 EDT Jul 15 / 09:00 IST Jul 16
    const springMidnightEST = new Date("2026-03-08T05:30:00Z"); // 00:30 EST
    const fallMidnightEDT = new Date("2026-11-01T04:30:00Z"); // 00:30 EDT

    const timedOpt = { leave_at: 1784120400, arrive_at: 1784122200, minutes: 30, legs: [] };
    const tripDepart = nextNyAt(9, 0, now8amEDT);
    const askDepart = parseRequest("go to Times Sq at 9:00 am", now8amEDT);
    const askArrive = parseRequest("get me to Times Sq before 9:00 am", now8amEDT);
    const askMidnight = parseRequest("go to Times Sq at 12:15 am", now1130pmEDT);
    const commuteMorning = commuteDirection({ from: { id: "101" }, to: { id: "127" } }, now8amEDT, false);

    console.log(JSON.stringify({
      displays,
      eta: norm(etaText(timedOpt, [], now8amEDT)),
      times: tripTimes(timedOpt).leave.toISOString() + ">" + tripTimes(timedOpt).arrive.toISOString(),
      departEpoch: Math.round(tripDepart.getTime() / 1000),
      askDepartEpoch: Math.round(askDepart.departAt.getTime() / 1000),
      askArriveEpoch: Math.round(askArrive.arriveBy.getTime() / 1000),
      midnightEpoch: Math.round(askMidnight.departAt.getTime() / 1000),
      spring9Epoch: Math.round(nextNyAt(9, 0, springMidnightEST).getTime() / 1000),
      fall9Epoch: Math.round(nextNyAt(9, 0, fallMidnightEDT).getTime() / 1000),
      commuteBackMorning: commuteMorning.back,
      rangeSameDay: norm(range("2026-07-16T00:30:00Z", "2026-07-16T03:00:00Z", "en-US")), // 8:30 PM - 11:00 PM Jul 15 NY (Jul 16 in UTC/IST!)
      shellWhen: norm(when("2026-07-16T02:00:00Z", "en-US")),
      clockHelper: norm(nyClockText(new Date("2026-12-28T14:00:00Z"), "en-US")),
      nyHourAt8am: nyParts(now8amEDT).hour,
    }));
  `;
  const out = execFileSync(process.execPath, ["--input-type=module", "-e", script], {
    env: { ...process.env, TZ: zone, LANG: "en_US.UTF-8" },
    cwd: HERE,
    encoding: "utf8",
  });
  return JSON.parse(out.trim().split("\n").at(-1));
}

test("clock displays, depart/arrive entry, rollover, DST, and date ranges match identically across device time zones", () => {
  const baseline = probeZone("America/New_York");
  assert.deepEqual(baseline.displays, DISPLAY_CASES.map(([, c, hm]) => [c, hm]));
  assert.equal(baseline.eta, "9:30 AM");
  assert.equal(baseline.departEpoch, 1784120400);
  assert.equal(baseline.askDepartEpoch, 1784120400);
  assert.equal(baseline.askArriveEpoch, 1784120400);
  assert.equal(baseline.midnightEpoch, 1784175300); // 2026-07-16T04:15:00Z
  assert.equal(baseline.commuteBackMorning, false);
  assert.match(baseline.rangeSameDay, /^Wed, Jul 15, 8:30 PM/); // both times belong to Jul 15 in NYC even though UTC/IST is Jul 16

  for (const zone of DEVICE_ZONES) {
    assert.deepEqual(probeZone(zone), baseline, `mismatch under TZ=${zone}`);
  }
});
