import assert from "node:assert/strict";
import { describe, it, beforeEach } from "node:test";

// Minimal localStorage + browser globals before importing modules.
const store = new Map();
globalThis.localStorage = {
  getItem: (k) => (store.has(k) ? store.get(k) : null),
  setItem: (k, v) => { store.set(k, String(v)); },
  removeItem: (k) => { store.delete(k); },
  clear: () => { store.clear(); },
};

const {
  clearCommute,
  commuteDirection,
  loadCommute,
  missingCommuteStations,
  saveCommute,
} = await import("./trip.js");
const { planUrl } = await import("./places.js");
const { NAV_STRINGS } = await import("./i18n-nav.js");

describe("R25 saved commute helpers & recovery", () => {
  beforeEach(() => {
    store.clear();
  });

  it("supports save -> reload -> open (outbound & swapped) -> remove -> reload", () => {
    const home = { id: "101", name: "Van Cortlandt Park-242 St", lat: 40.889, lon: -73.899, lines: ["1"] };
    const work = { id: "127", name: "Times Sq-42 St", lat: 40.755, lon: -73.987, lines: ["1", "2", "3"] };

    assert.equal(saveCommute(home, work), true);

    // Reload: loadCommute reads normalized endpoints from localStorage.
    const reloaded = loadCommute();
    assert.deepEqual(reloaded, {
      from: { id: "101", name: "Van Cortlandt Park-242 St", lat: 40.889, lon: -73.899 },
      to: { id: "127", name: "Times Sq-42 St", lat: 40.755, lon: -73.987 },
    });

    // Outbound (8 AM) and swapped ("Other way") URLs for Home & Profile.
    const morningOut = commuteDirection(reloaded, new Date("2026-12-28T08:30:00-05:00"), false);
    assert.equal(morningOut.back, false);
    assert.equal(morningOut.from.id, "101");
    assert.equal(morningOut.to.id, "127");
    assert.match(planUrl(morningOut.from, morningOut.to), /from=101&to=127/);

    const morningSwapped = commuteDirection(reloaded, new Date("2026-12-28T08:30:00-05:00"), true);
    assert.equal(morningSwapped.back, true);
    assert.equal(morningSwapped.from.id, "127");
    assert.equal(morningSwapped.to.id, "101");
    assert.match(planUrl(morningSwapped.from, morningSwapped.to), /from=127&to=101/);

    // Evening (5 PM) defaults to return trip and flips back to outbound when swapped.
    const eveningBack = commuteDirection(reloaded, new Date("2026-12-28T17:15:00-05:00"), false);
    assert.equal(eveningBack.back, true);
    assert.equal(eveningBack.from.id, "127");
    const eveningSwapped = commuteDirection(reloaded, new Date("2026-12-28T17:15:00-05:00"), true);
    assert.equal(eveningSwapped.back, false);
    assert.equal(eveningSwapped.from.id, "101");

    // Remove -> reload: cleared.
    clearCommute();
    assert.equal(loadCommute(), null);
  });

  it("rejects invalid, incomplete, or same-endpoint commutes safely", () => {
    const validFrom = { id: "101", name: "242 St" };
    const validTo = { id: "127", name: "Times Sq" };
    assert.equal(saveCommute(validFrom, validFrom), false);
    assert.equal(saveCommute({ id: "", name: "Blank" }, validTo), false);
    assert.equal(saveCommute(validFrom, { id: "127", name: "  " }), false);
    assert.equal(loadCommute(), null);

    // Malformed payloads in localStorage return null without throwing.
    store.set("nyc-transit-commute", "{not json");
    assert.equal(loadCommute(), null);
    store.set("nyc-transit-commute", JSON.stringify({ from: { id: "101", name: "A" }, to: { id: "101", name: "A" } }));
    assert.equal(loadCommute(), null);
    store.set("nyc-transit-commute", JSON.stringify({ from: null, to: validTo }));
    assert.equal(loadCommute(), null);
    assert.equal(commuteDirection(null), null);
  });

  it("detects missing stations only after the station directory has loaded", () => {
    const saved = {
      from: { id: "101", name: "242 St" },
      to: { id: "999", name: "Closed Station" },
    };

    // Before /api/stations/ loads, do not falsely flag missing stations.
    assert.deepEqual(missingCommuteStations(saved, []), []);

    const stations = [
      { id: "101", name: "Van Cortlandt Park-242 St" },
      { id: "127", name: "Times Sq-42 St" },
    ];
    assert.deepEqual(missingCommuteStations(saved, stations), [{ id: "999", name: "Closed Station" }]);
    assert.deepEqual(missingCommuteStations({ from: stations[0], to: stations[1] }, stations), []);
  });

  it("provides commute.missingStation with {stations} in all 6 languages", () => {
    for (const lang of ["en", "es", "zh", "bn", "ht", "ru"]) {
      const text = NAV_STRINGS[lang]?.["commute.missingStation"];
      assert.equal(typeof text, "string", `missing commute.missingStation for ${lang}`);
      assert.ok(text.includes("{stations}"), `missing {stations} placeholder for ${lang}`);
    }
  });
});
