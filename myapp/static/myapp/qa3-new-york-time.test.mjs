// QA3-11: every clock time a rider sees is New York time, whatever time zone the phone is set to.
// Each zone runs in its own process, because Node reads TZ once at start-up.
import test from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const TRIP = new URL("./trip.js", import.meta.url).href;
const DEVICE_ZONES = ["America/New_York", "UTC", "Asia/Kolkata", "Pacific/Auckland"];
// [instant, what a clock in New York says], including both 2027 clock changes and midnight
const CASES = [
  ["2026-12-28T14:00:00Z", "9:00 AM"],
  ["2026-12-28T05:00:00Z", "12:00 AM"],
  ["2026-12-28T04:59:00Z", "11:59 PM"],
  ["2027-03-14T06:59:00Z", "1:59 AM"], // clocks go forward at 2:00
  ["2027-03-14T07:00:00Z", "3:00 AM"],
  ["2027-11-07T05:30:00Z", "1:30 AM"], // the first 1:30
  ["2027-11-07T06:30:00Z", "1:30 AM"], // the second, after clocks go back
  ["2027-07-01T13:00:00Z", "9:00 AM"], // summer time
];

function onDevice(zone) {
  const script = `
    const { clockText } = await import(${JSON.stringify(TRIP)});
    const cases = ${JSON.stringify(CASES)};
    console.log(JSON.stringify(cases.map(([at]) => clockText(new Date(at)))));`;
  const out = execFileSync(process.execPath, ["--input-type=module", "-e", script],
    { env: { ...process.env, TZ: zone, LANG: "en_US.UTF-8" }, cwd: fileURLToPath(new URL(".", import.meta.url)), encoding: "utf8" });
  return JSON.parse(out.trim().split("\n").at(-1)).map((text) => text.replace(/\u202f/g, " "));
}

for (const zone of DEVICE_ZONES) {
  test(`a phone set to ${zone} shows New York clock times`, () => {
    assert.deepEqual(onDevice(zone), CASES.map(([, text]) => text));
  });
}
