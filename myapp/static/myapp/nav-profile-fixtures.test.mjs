import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { parseHTML } from "linkedom";
import {
  BAD_ACCURACY_M,
  OFF_ROUTE_FIXES,
  OFF_ROUTE_MAX_ACCURACY_M,
  REROUTE_GAP_MS,
  filterFix,
  guidance,
  offRouteCheck,
  smooth,
  turnList,
} from "./nav-core.js";
import { doorText, stepText } from "./walk.js";

const dir = path.dirname(fileURLToPath(import.meta.url));
const profileTemplate = fs.readFileSync(path.resolve(dir, "../../templates/myapp/profile.html"), "utf8");

// Safe NYC walking fixture: walk east on W 34th St (~185m), then turn left north onto 6th Ave (~155m).
const WALK_FIXTURE = {
  geometry: [
    [40.7498, -73.9918],
    [40.7498, -73.9896],
    [40.7512, -73.9896],
  ],
  distance_m: 340,
  duration_s: 260,
  steps: [
    { type: "depart", modifier: "east", name: "W 34th St", at: [40.7498, -73.9918], distance: 185 },
    { type: "turn", modifier: "left", name: "Avenue of the Americas", at: [40.7498, -73.9896], distance: 155 },
    { type: "arrive", modifier: "straight", name: "Bryant Park", at: [40.7512, -73.9896], distance: 0 },
  ],
};

test("walking navigation fixture: turn instruction, street name, progress, and entrance/exit text", () => {
  const gStart = guidance(WALK_FIXTURE, 40);
  assert.equal(gStart.step.name, "Avenue of the Americas");
  assert.equal(gStart.step.modifier, "left");
  assert.ok(gStart.toNext > 120 && gStart.toNext < 170, `expected ~145m to turn, got ${gStart.toNext}`);
  assert.match(stepText(gStart.step, "Bryant Park"), /left.*Avenue of the Americas/i);

  const afterTurn = turnList(WALK_FIXTURE, 210);
  assert.equal(afterTurn.find((r) => r.index === 1)?.state, "done");
  assert.equal(afterTurn.find((r) => r.index === 2)?.state, "next");

  assert.match(doorText({ name: "34 St-Penn Station", corner: "NE", street: "W 34th St", elevator: true }, true), /W 34th St|NE/);
});

test("weak GPS / underground fixture: poor accuracy fixes never falsely jump or reroute", () => {
  const goodFix = { lat: 40.7498, lon: -73.9915, accuracy: 8, at: 1000 };
  const weakFix = { lat: 40.7530, lon: -73.9850, accuracy: BAD_ACCURACY_M + 40, at: 2000 };
  const state = {};
  const accepted = filterFix(state, goodFix);
  assert.equal(accepted.lat, goodFix.lat);
  const rejected = filterFix(state, weakFix);
  assert.equal(rejected, null);

  // Smoothing must weight the sharp fix heavily over a noisy fix (~42m away, accuracy 100m).
  const noisy = { lat: 40.7501, lon: -73.9912, accuracy: 100, at: 2000 };
  const blended = smooth(goodFix, noisy);
  assert.ok(Math.abs(blended.lat - goodFix.lat) < Math.abs(blended.lat - noisy.lat));

  // Weak GPS (worse than OFF_ROUTE_MAX_ACCURACY_M) must never accumulate toward off-route.
  const offState = { count: 0, lastReroute: 0 };
  for (let i = 0; i < OFF_ROUTE_FIXES + 2; i += 1) {
    const res = offRouteCheck(offState, 200, OFF_ROUTE_MAX_ACCURACY_M + 10, 20000 + i * 1000);
    assert.equal(res.reroute, false);
  }
});

test("off-route fixture: requires sustained accurate drift and honors reroute cooldown", () => {
  const offState = { count: 0, lastReroute: 0 };
  const t0 = 20000;
  // First two accurate off-route fixes should not trigger reroute yet.
  assert.equal(offRouteCheck(offState, 75, 10, t0).reroute, false);
  assert.equal(offRouteCheck(offState, 75, 10, t0 + 1000).reroute, false);
  // Third consecutive fix triggers reroute.
  const hit = offRouteCheck(offState, 75, 10, t0 + 2000);
  assert.equal(hit.reroute, true);

  // Inside cooldown window: must not thrash reroute requests.
  assert.equal(offRouteCheck(offState, 75, 10, t0 + 4000).reroute, false);
  assert.equal(offRouteCheck(offState, 75, 10, t0 + 6000).reroute, false);
  assert.equal(offRouteCheck(offState, 75, 10, t0 + 8000).reroute, false);

  // After cooldown passes with sustained drift: reroute allowed again.
  assert.equal(offRouteCheck(offState, 75, 10, t0 + 2000 + REROUTE_GAP_MS + 1000).reroute, true);
});

test("profile template static DOM/anchor presence (no live OAuth)", () => {
  const { document } = parseHTML(profileTemplate);
  for (const id of [
    "places",
    "alerts-card",
    "data-card",
    "profile-sign-in",
    "profile-sign-out",
    "account-data",
    "data-download",
    "data-delete",
    "pref-step-free",
    "push-toggle",
  ]) {
    assert.ok(document.getElementById(id), `missing #${id} in profile.html`);
  }
});

test("profile auth handler integration: real loadFavorites populates on sign-in and clears on sign-out", async () => {
  const source = fs.readFileSync(path.join(dir, "favorites.js"), "utf8");
  const mod = await import(
    `data:text/javascript;base64,${Buffer.from(
      `${source.replace('import { getIdToken } from "./auth.js";', 'const getIdToken = async () => "fixture-token";')}\n// ${Math.random()}`,
    ).toString("base64")}`
  );
  const prevFetch = globalThis.fetch;
  let changeEvents = 0;
  mod.onFavoritesChange(() => { changeEvents += 1; });
  try {
    globalThis.fetch = async (url) => {
      assert.equal(url, "/api/favorites/");
      return {
        ok: true,
        status: 200,
        json: async () => ({
          favorites: [
            { id: 10, kind: "route", name: "A" },
            { id: 11, kind: "station", station_id: "164" },
          ],
        }),
      };
    };

    // Mirrors profile.js onUser(u) -> loadFavorites(Boolean(u))
    await mod.loadFavorites(true);
    assert.deepEqual(mod.favoriteRoutes(), ["A"]);
    assert.equal(mod.savedStations().length, 1);
    assert.equal(mod.savedStations()[0].station_id, "164");

    // Mirrors profile.js onUser(null) -> loadFavorites(false)
    await mod.loadFavorites(false);
    assert.deepEqual(mod.favoriteRoutes(), []);
    assert.deepEqual(mod.savedStations(), []);
    assert.ok(changeEvents >= 2);
  } finally {
    globalThis.fetch = prevFetch;
  }
});
