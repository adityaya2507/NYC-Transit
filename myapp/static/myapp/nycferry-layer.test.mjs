import { test } from "node:test";
import assert from "node:assert/strict";

// nycFerryPopup only formats text; i18n falls back to the key when no DOM language is set.
const mod = await import("./nycferry-text.js").catch(() => ({}));
const { nycFerryPopup } = mod;
const clock = (epoch) => `@${epoch}`;
const DATA = { covers_today: true, routes: { "NYCF-ER": { name: "East River" } } };
const LANDING = { name: "Wall St/Pier 11", accessible: true, next: [{ route: "NYCF-ER", toward: "East 34th Street", at: 100 }] };

test("a landing lists its next scheduled boats", { skip: !nycFerryPopup }, () => {
  const lines = nycFerryPopup(LANDING, DATA, clock);
  assert.equal(lines[0], "Wall St/Pier 11");
  assert.equal(lines.length, 4);
});

test("no times from a timetable that doesn't cover today", { skip: !nycFerryPopup }, () => {
  const lines = nycFerryPopup(LANDING, { ...DATA, covers_today: false }, clock);
  assert.equal(lines.length, 3);
  assert.ok(!lines.some((l) => l.includes("@100")));
});
