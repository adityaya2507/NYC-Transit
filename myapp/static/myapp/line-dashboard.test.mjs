// Line dashboards: diagram geometry, train placement, service columns, board labels, comparisons.
import { test } from "node:test";
import assert from "node:assert/strict";
import { ROW_H, columnKind, columnState, laneX, passThrough, rowIndex, rowY, servedNow, trackPaths, trainPoint } from "./line-diagram.js";
import { minutesUntil, punctuality } from "./line-board.js";
import { extremes } from "./line-compare-core.js";
import { setLang } from "./i18n.js";
import "./i18n-line.js";

const rows = [
  { id: "a", lane: 0 }, { id: "b", lane: 0 }, { id: "x", lane: 1 }, { id: "y", lane: 1 }, { id: "c", lane: 0 }, { id: "d", lane: 0 },
];
const diagram = {
  rows, trunk: { first: 0, last: 5 }, lane_count: 2,
  branches: [{ lane: 1, first: 2, last: 3, join_north: 1, join_south: null }],
  columns: [
    { route: "J", stops: ["a", "b", "c", "d"], per_hour: { N: { "weekday:am_rush": 6 }, S: { "weekday:am_rush": 4 } }, express: false, skip_stop: false },
    { route: "J", stops: ["a", "d"], per_hour: { N: { "weekday:pm_rush": 5 } }, express: true, skip_stop: false },
    { route: "Z", stops: ["a", "x", "y"], per_hour: { S: { "weekday:am_rush": 3 } }, express: false, skip_stop: true },
  ],
};

test("rows and lanes map to pixels", () => {
  assert.equal(rowY(0), ROW_H / 2);
  assert.equal(rowY(2), ROW_H * 2.5);
  assert.ok(laneX(1) > laneX(0));
});

test("track: a trunk and a branch that curves off and ends open", () => {
  const paths = trackPaths(diagram);
  assert.equal(paths.length, 2);
  assert.match(paths[0].d, new RegExp(`^M${laneX(0)},${rowY(0)} L${laneX(0)},${rowY(5)}$`));
  assert.match(paths[1].d, /^M\S+ C/); // starts at the join and curves into its lane
  assert.ok(!paths[1].d.includes(`${laneX(0)},${rowY(5)}`)); // no join at the south: open end
});

test("a moving train is between its stations, never past the next one", () => {
  const index = rowIndex(rows);
  const train = { status: "moving", prev: { id: "a" }, next: { id: "b" }, leave: 1000, reach: 1100 };
  assert.deepEqual(trainPoint(train, index, rows, 1050), { x: laneX(0), y: (rowY(0) + rowY(1)) / 2 });
  assert.ok(trainPoint(train, index, rows, 5000).y < rowY(1)); // late: waits just before the station
  assert.equal(trainPoint(train, index, rows, 500).y, rowY(0)); // not left yet
  assert.deepEqual(trainPoint({ ...train, status: "at_station" }, index, rows, 1050), { x: laneX(0), y: rowY(1) });
  assert.equal(trainPoint({ ...train, next: { id: "elsewhere" } }, index, rows, 1050), null);
  const branch = trainPoint({ status: "moving", prev: { id: "b" }, next: { id: "x" }, leave: 0, reach: 100 }, index, rows, 50);
  assert.ok(branch.x > laneX(0) && branch.x < laneX(1)); // moving onto the branch
});

test("columns: when they run, what they serve, how they're named", () => {
  assert.deepEqual(columnState(diagram.columns[0], "weekday", "am_rush"), { running: true, perHour: 6 });
  assert.equal(columnState(diagram.columns[1], "weekday", "am_rush").running, false);
  assert.equal(columnState(diagram.columns[0], "sunday", "midday").running, false);
  const served = servedNow(diagram, "weekday", "pm_rush");
  assert.deepEqual([...served].sort(), ["a", "d"]);
  assert.equal(servedNow({ ...diagram, columns: [] }, "weekday", "pm_rush"), null); // unknown, not "no service"
  assert.equal(columnKind(diagram.columns[0]), "local");
  assert.equal(columnKind(diagram.columns[1]), "express");
  assert.equal(columnKind(diagram.columns[2]), "skip_stop");
});

test("express columns run through the stations between their stops, on their own track only", () => {
  const index = rowIndex(rows);
  assert.deepEqual([...passThrough(diagram.columns[1], index, rows)].sort(), [1, 4]); // b and c, not the branch rows
});

test("departure labels: live trains get on time / late / early; scheduled ones get nothing", () => {
  setLang("en");
  assert.deepEqual(punctuality({ source: "live", delay: 420, punctuality: "late" }), { cls: "late", text: "7 min late" });
  assert.deepEqual(punctuality({ source: "live", delay: -90, punctuality: "early" }), { cls: "early", text: "2 min early" });
  assert.equal(punctuality({ source: "live", delay: 30, punctuality: "on_time" }).text, "On time");
  assert.equal(punctuality({ source: "live", delay: null }), null);
  assert.equal(punctuality({ source: "scheduled", delay: null }), null);
  assert.equal(minutesUntil(1000 + 150, 1000), 3);
  assert.equal(minutesUntil(900, 1000), 0);
});

test("comparison: best and worst ignore missing values and ties", () => {
  assert.deepEqual(extremes([["A", 0.8], ["J", 0.6], ["F", null]], true), { best: "A", worst: "J" });
  assert.deepEqual(extremes([["A", 2], ["J", 1]], false), { best: "J", worst: "A" });
  assert.deepEqual(extremes([["A", 1], ["J", 1]], true), { best: null, worst: null });
  assert.deepEqual(extremes([["A", 1]], true), { best: null, worst: null });
});
