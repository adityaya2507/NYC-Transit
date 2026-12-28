import { test } from "node:test";
import assert from "node:assert/strict";
import { compareOrder } from "./compare-routes.js";

const long = { arrive_at: 10000, walk_m: 6200, legs: [{ kind: "walk", minutes: 93 }, { kind: "ride" }] };
const feeder = { arrive_at: 10900, walk_m: 375, legs: [{ kind: "walk", minutes: 5 }, { kind: "ride", mode: "bus", route: "Q43" }] };
test("compare a short feeder walk before a 93-minute walk without losing the fastest route", () => {
  const options = [long, feeder];
  assert.deepEqual(compareOrder(options, true), [feeder, long]);
  assert.deepEqual(options, [long, feeder]);
  assert.equal(compareOrder(options, false), options);
});
test("respect walking limits, the 15-minute bound and missing schedules", () => {
  for (const changes of [{ over_max_walk: true }, { arrive_at: 10901 }, { arrive_at: undefined }, { walk_m: 6300 }]) {
    const options = [long, { ...feeder, ...changes }];
    assert.equal(compareOrder(options, true), options);
  }
  assert.deepEqual(compareOrder([], true), []);
});
