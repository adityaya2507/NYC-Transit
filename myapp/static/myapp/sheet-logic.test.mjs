import test from "node:test";
import assert from "node:assert/strict";
import {
  chooseSnapStop,
  clampSheetHeight,
  computeSheetPeekPx,
  computeSheetStops,
  countVisibleTrains,
  createSheetDragState,
  isCoreCityStation,
  nextKeyboardStop,
} from "./sheet-logic.js";

test("dynamic peek height prevents clipping taller headers", () => {
  assert.equal(computeSheetPeekPx(24, 90), 150);
  assert.equal(computeSheetPeekPx(28, 165), 203);
  assert.deepEqual(computeSheetStops(800, 150), [150, 384, 720]);
  assert.equal(clampSheetHeight(900, 800, 150), 720);
  assert.equal(clampSheetHeight(40, 800, 150), 150);
});

test("flick up and flick down advance directly to next/previous detent", () => {
  const stops = [160, 384, 720];
  assert.equal(chooseSnapStop(200, stops, -0.8), 384); // flick up from near peek -> half
  assert.equal(chooseSnapStop(420, stops, -0.6), 720); // flick up from half -> full
  assert.equal(chooseSnapStop(680, stops, 0.7), 384);  // flick down from near full -> half
  assert.equal(chooseSnapStop(350, stops, 0.65), 160); // flick down from half -> peek
  assert.equal(chooseSnapStop(210, stops, -0.1), 160); // gentle release snaps to nearest
});

test("keyboard ArrowUp/ArrowDown steps cleanly through detents", () => {
  const stops = [160, 384, 720];
  assert.equal(nextKeyboardStop(160, stops, "ArrowUp"), 384);
  assert.equal(nextKeyboardStop(384, stops, "ArrowUp"), 720);
  assert.equal(nextKeyboardStop(720, stops, "ArrowUp"), 720);
  assert.equal(nextKeyboardStop(720, stops, "ArrowDown"), 384);
  assert.equal(nextKeyboardStop(160, stops, "ArrowDown"), 160);
  assert.equal(nextKeyboardStop(384, stops, "Enter"), null);
});

test("pointercancel cancels cleanly without flick inertia and ignores later moves", () => {
  const stops = [160, 384, 720];
  const drag = createSheetDragState();
  assert.equal(drag.down({ target: "head", pointerId: 1, clientY: 600, timeStamp: 100, startHeight: 160 }), true);
  // Fast upward swipe
  assert.equal(drag.move({ target: "head", pointerId: 1, clientY: 500, timeStamp: 150 }), 260);
  const cancelled = drag.cancel({ target: "head", pointerId: 1, stops });
  assert.deepEqual(cancelled, { kind: "cancel", targetPx: 160 }); // velocity ignored, settles to nearest
  assert.equal(drag.isDragging(), false);
  assert.equal(drag.move({ target: "head", pointerId: 1, clientY: 200, timeStamp: 170 }), null);
});

test("multi-touch secondary pointer cannot interrupt or steal active drag", () => {
  const stops = [160, 384, 720];
  const drag = createSheetDragState();
  assert.equal(drag.down({ target: "handle", pointerId: 1, clientY: 600, timeStamp: 0, startHeight: 160 }), true);
  // Second finger touches header while first finger drags
  assert.equal(drag.down({ target: "head", pointerId: 2, clientY: 500, timeStamp: 10, startHeight: 160 }), false);
  assert.equal(drag.move({ target: "head", pointerId: 2, clientY: 100, timeStamp: 20 }), null);
  assert.equal(drag.up({ target: "head", pointerId: 2, stops, isHandle: false }), null);
  assert.equal(drag.cancel({ target: "head", pointerId: 2, stops }), null);
  assert.equal(drag.activePointerId(), 1);
  // First finger finishes with an upward flick
  drag.move({ target: "handle", pointerId: 1, clientY: 520, timeStamp: 80 });
  const done = drag.up({ target: "handle", pointerId: 1, stops, isHandle: true });
  assert.equal(done.kind, "snap");
  assert.equal(done.targetPx, 384);
});

test("handle tap cycles detents while non-handle tap is ignored", () => {
  const stops = [160, 384, 720];
  const drag = createSheetDragState();
  drag.down({ target: "head", pointerId: 1, clientY: 500, timeStamp: 0, startHeight: 160 });
  assert.deepEqual(drag.up({ target: "head", pointerId: 1, stops, isHandle: false }), { kind: "ignore" });

  drag.down({ target: "handle", pointerId: 1, clientY: 500, timeStamp: 0, startHeight: 160 });
  assert.deepEqual(drag.up({ target: "handle", pointerId: 1, stops, isHandle: true }), { kind: "cycle", targetPx: 384 });
});

test("isCoreCityStation excludes optional rail modes and SI-only stations", () => {
  assert.equal(isCoreCityStation({ kind: "subway", lines: ["A", "C"] }), true);
  assert.equal(isCoreCityStation({ kind: "subway", lines: ["SI"] }), false);
  assert.equal(isCoreCityStation({ kind: "lirr", lines: ["LIRR"] }), false);
  assert.equal(isCoreCityStation({ kind: "mnr", lines: ["Hudson"] }), false);
  assert.equal(isCoreCityStation({ kind: "metro-north", lines: ["Harlem"] }), false);
  assert.equal(isCoreCityStation({ mode: "ferry", lines: ["ER"] }), false);
  assert.equal(isCoreCityStation({ optional_rail: true, lines: ["X"] }), false);
});

test("countVisibleTrains updates count immediately for active filters", () => {
  const trains = [
    { route: "A" },
    { route: "A" },
    { route: "1" },
    { route: "L" },
  ];
  assert.equal(countVisibleTrains(trains, (r) => r === "A", true, 4), 2);
  assert.equal(countVisibleTrains(trains, () => false, true, 4), 0);
  assert.equal(countVisibleTrains([], () => true, true, 7), 7);
  assert.equal(countVisibleTrains(trains, () => true, false, 4), 0);
});
