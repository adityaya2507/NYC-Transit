// Lines pages: status categories, and every Lines string has an English text.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { LINES_STRINGS } from "./i18n-lines.js";
import { category, severityClass, TRUNKS } from "./lines-common.js";

test("statuses sort into good, delays, suspended, planned and info", () => {
  assert.equal(category("Good Service"), "good");
  assert.equal(category("Delays"), "delays");
  assert.equal(category("Part Suspended"), "suspended");
  assert.equal(category("Planned - Part Suspended"), "planned");
  assert.equal(category("Station Notice"), "info");
  assert.equal(severityClass("suspended"), "bad");
});

test("every line is on the board exactly once", () => {
  const all = TRUNKS.flatMap((g) => g.lines);
  assert.equal(new Set(all).size, all.length);
  assert.equal(all.length, 26);
});

test("every key the Lines pages use has English text", async () => {
  const { STRINGS } = await import("./i18n.js");
  await import("./i18n-line.js");
  const used = new Set();
  for (const f of ["lines.js", "line-page.js", "line-diagram.js", "line-board.js", "line-analytics.js", "line-compare.js", "planned.js", "lines-common.js"]) {
    const src = readFileSync(new URL(`./${f}`, import.meta.url), "utf8");
    for (const m of src.matchAll(/\bt\("([a-z][\w.]+)"/g)) used.add(m[1]);
    for (const m of src.matchAll(/\btn\("([a-z][\w.]+)"/g)) { used.add(`${m[1]}.one`); used.add(`${m[1]}.other`); }
  }
  const missing = [...used].filter((k) => !(k in STRINGS.en));
  assert.deepEqual(missing, []);
});

test("every language has every line-dashboard key, with the same {placeholders}", async () => {
  const { LINE_STRINGS } = await import("./i18n-line.js");
  const holes = (text) => [...new Set([...text.matchAll(/\{\w+\}/g)].map((m) => m[0]))].sort().join();
  for (const [lang, strings] of Object.entries(LINE_STRINGS)) {
    for (const [key, text] of Object.entries(LINE_STRINGS.en)) {
      assert.ok(key in strings, `${lang} is missing ${key}`);
      if (!key.endsWith(".one")) assert.equal(holes(strings[key]), holes(text), `${lang} ${key}`);
    }
  }
});

test("every language has every Lines key, with the same {placeholders}", () => {
  const holes = (text) => [...text.matchAll(/\{\w+\}/g)].map((m) => m[0]).sort().join();
  for (const [lang, strings] of Object.entries(LINES_STRINGS)) {
    for (const [key, text] of Object.entries(LINES_STRINGS.en)) {
      assert.ok(key in strings, `${lang} is missing ${key}`);
      assert.equal(holes(strings[key]), holes(text), `${lang} ${key}`);
    }
  }
});

test("durations of an hour or more read as hours", async () => {
  const { duration } = await import("./i18n.js");
  assert.equal(duration(45), "45 min");
  assert.equal(duration(60), "1 hr");
  assert.equal(duration(84), "1 hr 24 min");
  assert.equal(duration(119.6), "2 hr");
});
