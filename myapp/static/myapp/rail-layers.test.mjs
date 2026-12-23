// Railroad layers on the map: a switched-off railroad (LIRR or Metro-North) is not drawn at all,
// and choosing a railroad station as a trip end switches on that station's own railroad.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { railLineHidden, railSwitchFor } from "./components.js";

const MNR = "MNR-1"; // Hudson Line
const LIRR = "LIRR-1";
const SUBWAY = "A";

test("Metro-North lines are hidden while the Metro-North switch is off", () => {
  assert.equal(railLineHidden(MNR, { showLirr: true, showMnr: false }), true);
  assert.equal(railLineHidden(MNR, {}), true);
  assert.equal(railLineHidden(MNR, { showMnr: true }), false);
});

test("a focused Metro-North line or one with a trip on show is drawn even with the switch off", () => {
  assert.equal(railLineHidden(MNR, { showMnr: false, focusLine: MNR }), false);
  assert.equal(railLineHidden(MNR, { showMnr: false, focusLine: "MNR-2" }), true);
  assert.equal(railLineHidden(MNR, { showMnr: false, inTrip: true }), false);
});

test("the LIRR keeps its own switch, independent of Metro-North", () => {
  assert.equal(railLineHidden(LIRR, { showLirr: false, showMnr: true }), true);
  assert.equal(railLineHidden(LIRR, { showLirr: true, showMnr: false }), false);
  assert.equal(railLineHidden(LIRR, { showLirr: false, focusLine: LIRR }), false);
  assert.equal(railLineHidden(LIRR, { showLirr: false, inTrip: true }), false);
});

test("subway lines are never hidden by the railroad switches", () => {
  assert.equal(railLineHidden(SUBWAY, {}), false);
});

test("a Metro-North station turns on the Metro-North switch, an LIRR station the LIRR one", () => {
  assert.equal(railSwitchFor("mnr"), "show-mnr");
  assert.equal(railSwitchFor("lirr"), "show-lirr");
  assert.equal(railSwitchFor(undefined), null);
  assert.equal(railSwitchFor("subway"), null);
});

test("the map uses these rules for drawing, visibility and trip ends (no LIRR-only checks left)", () => {
  const src = readFileSync(new URL("./map.js", import.meta.url), "utf8");
  const body = (name) => {
    const start = src.indexOf(`function ${name}(`);
    assert.ok(start >= 0, `${name} not found in map.js`);
    return src.slice(start, src.indexOf("\n}\n", start));
  };
  assert.match(body("drawLines"), /railHidden\(route/);
  assert.match(body("lineVisible"), /railHidden\(route/);
  assert.doesNotMatch(src, /isLirr\(route\) && !showLirr\(\)/);
  assert.match(body("maybePlan"), /showRailroads\(/);
  assert.match(body("showRailroads"), /railSwitchFor\(kind\)/);
  assert.doesNotMatch(body("setMode"), /show-lirr/);
});
