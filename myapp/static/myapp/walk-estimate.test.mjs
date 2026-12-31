// N5: the walking router's estimate must not outlive the outage. walk.js used to keep it for the life of the page.
import test, { beforeEach } from "node:test";
import assert from "node:assert/strict";

globalThis.window ??= { addEventListener() {}, dispatchEvent() {} };
globalThis.document ??= { documentElement: {}, addEventListener() {}, querySelector: () => null, querySelectorAll: () => [] };
globalThis.localStorage ??= { getItem: () => null, setItem() {}, removeItem() {} };

let answer = null;
let asked = 0;
globalThis.fetch = async () => {
  asked += 1;
  const { status, body } = answer();
  return { ok: status === 200, status, headers: { get: () => null }, json: async () => body };
};
const { fetchWalk } = await import("./walk.js");

const estimate = () => ({ status: 200, body: { estimated: true, geometry: [], steps: [] } });
const street = () => ({ status: 200, body: { estimated: false, geometry: [[40.75, -73.99], [40.76, -73.98]], steps: [] } });
const refused = () => ({ status: 404, body: { no_walk: true } });

let nth = 0; // a new pair of points for each test: street routes are kept
let from, to;
beforeEach(() => {
  nth += 1;
  asked = 0;
  from = { lat: 40.75 + nth / 1000, lon: -73.99 };
  to = { lat: 40.76 + nth / 1000, lon: -73.98 };
});

test("after an estimate, the next request gets the street route", async () => {
  answer = estimate;
  assert.equal((await fetchWalk(from, to)).estimated, true);
  answer = street;
  assert.equal((await fetchWalk(from, to)).estimated, false);
});
test("the router stays down: every request asks again, and none fails", async () => {
  answer = estimate;
  for (let i = 0; i < 3; i += 1) assert.equal((await fetchWalk(from, to)).estimated, true);
  assert.equal(asked, 3);
});
test("a street route is asked for once", async () => {
  answer = street;
  await fetchWalk(from, to);
  await fetchWalk(from, to);
  assert.equal(asked, 1);
});
test("requests made together share one answer, estimate or not", async () => {
  answer = estimate;
  const walks = await Promise.all([fetchWalk(from, to), fetchWalk(from, to), fetchWalk(from, to)]);
  assert.equal(asked, 1);
  assert.ok(walks.every((walk) => walk.estimated));
});
test("a refusal is still asked for again", async () => {
  answer = refused;
  await assert.rejects(fetchWalk(from, to));
  answer = street;
  assert.equal((await fetchWalk(from, to)).estimated, false);
});
