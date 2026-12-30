// CL-70: a JFK trip that is only the AirTrain (airtrain.direct_option) has no ride leg. The route card and the
// navigation stages must still describe it as the AirTrain, never as a street walk.
import test from "node:test";
import assert from "node:assert/strict";
import { describeOptionFare, summarizeRouteOption } from "./route-cards.js";
import { airtrainStep, navStages } from "./nav-core.js";

const T4 = { id: null, name: null, lat: 40.6441, lon: -73.7822 };
const JAMAICA = { id: "L102", name: "Jamaica", lat: 40.69961, lon: -73.80853 };
const step = (from, to, fare = 8.75) => ({ kind: "walk", from, to, minutes: 15, how: "airtrain", transfer: true,
  airtrain: { fare, every_min: [5, 15], timed: false } });
// As airtrain.direct_option serves it: the AirTrain's fare is the total (outside OMNY), with no option-level note.
const option = (legs, fare = 8.75) => ({
  legs, minutes: legs.reduce((sum, leg) => sum + leg.minutes, 0), transfers: 0, routes: [], walk_m: 0, stops: 0,
  labels: ["fastest"], disrupted: [], exits: [], airtrain_only: true, times_estimated: true,
  fare: { total: fare, omny_total: 0, rides_paid: 0, airtrain: fare, notes: fare ? ["airtrain_fare"] : [] },
});

test("terminal to Jamaica: one AirTrain step, a card and a navigation stage", () => {
  const trip = option([step(T4, JAMAICA)]);
  assert.doesNotThrow(() => summarizeRouteOption(trip));
  const stages = navStages(trip);
  assert.ok(stages.some((stage) => stage.airtrain), JSON.stringify(stages));
  assert.ok(!stages.some((stage) => stage.kind === "walk" && stage.leg?.how === "airtrain"));
  assert.deepEqual(airtrainStep(trip.legs[0]).title, ["airtrain.stepFrom", { place: "Jamaica" }]);
  assert.deepEqual(describeOptionFare(trip), { kind: "known", amount: 8.75 }); // never "free" (Codex on #273)
});

test("between terminals: the AirTrain to the terminals, no fare note", () => {
  const T8 = { id: null, name: null, lat: 40.6467, lon: -73.789 };
  const trip = option([step(T4, T8, 0)], 0);
  assert.doesNotThrow(() => summarizeRouteOption(trip));
  assert.deepEqual(describeOptionFare(trip), { kind: "free", amount: 0 });
  assert.deepEqual(airtrainStep(trip.legs[0]).title, ["airtrain.stepTo", {}]);
  assert.ok(navStages(trip).some((stage) => stage.airtrain));
});
