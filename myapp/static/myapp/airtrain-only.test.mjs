// CL-70: a JFK trip that is only the AirTrain (airtrain.direct_option) has no ride leg. The route card and the
// navigation stages must still describe it as the AirTrain, never as a street walk.
import test from "node:test";
import assert from "node:assert/strict";
import { summarizeRouteOption } from "./route-cards.js";
import { airtrainStep, navStages } from "./nav-core.js";

const T4 = { id: null, name: null, lat: 40.6441, lon: -73.7822 };
const JAMAICA = { id: "L102", name: "Jamaica", lat: 40.69961, lon: -73.80853 };
const step = (from, to) => ({ kind: "walk", from, to, minutes: 15, how: "airtrain", transfer: true,
  airtrain: { fare: 8.75, every_min: [5, 15], timed: false } });
const option = (legs, note = true) => ({
  legs, minutes: legs.reduce((sum, leg) => sum + leg.minutes, 0), transfers: 0, routes: [], walk_m: 0, stops: 0,
  labels: ["fastest"], disrupted: [], exits: [], airtrain_only: true, times_estimated: true,
  fare: { total: 0, omny_total: 0, rides_paid: 0, notes: [] },
  ...(note ? { airtrain: { fare: 8.75, in_total: false, every_min: [5, 15], direction: "from_airport", timed: false } } : {}),
});

test("terminal to Jamaica: one AirTrain step, a card and a navigation stage", () => {
  const trip = option([step(T4, JAMAICA)]);
  assert.doesNotThrow(() => summarizeRouteOption(trip));
  const stages = navStages(trip);
  assert.ok(stages.some((stage) => stage.airtrain), JSON.stringify(stages));
  assert.ok(!stages.some((stage) => stage.kind === "walk" && stage.leg?.how === "airtrain"));
  assert.deepEqual(airtrainStep(trip.legs[0]).title, ["airtrain.stepFrom", { place: "Jamaica" }]);
});

test("between terminals: the AirTrain to the terminals, no fare note", () => {
  const T8 = { id: null, name: null, lat: 40.6467, lon: -73.789 };
  const trip = option([step(T4, T8)], false);
  assert.doesNotThrow(() => summarizeRouteOption(trip));
  assert.deepEqual(airtrainStep(trip.legs[0]).title, ["airtrain.stepTo", {}]);
  assert.ok(navStages(trip).some((stage) => stage.airtrain));
});
