import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const ROOT = path.resolve(import.meta.dirname);
const readCss = (name) => fs.readFileSync(path.join(ROOT, name), "utf8");

test("mobile route cards keep display hierarchy, clean wrapped timing rows, and 44px detail targets", () => {
  const nav = readCss("nav.css");
  assert.match(nav, /\.trip-option \.trip-minutes,\s*\.alt-option \.trip-minutes,\s*\.route-card-time\s*\{[\s\S]*?font-size:\s*var\(--fs-title3\)/);
  assert.match(nav, /font-variant-numeric:\s*tabular-nums/);
  assert.match(nav, /\.trip-option \.trip-when-line \.trip-sep\s*\{\s*display:\s*none;\s*\}/);
  assert.match(nav, /\.trip-option \.trip-when-line \.trip-eta\s*\{[\s\S]*?flex-basis:\s*100%/);
  assert.match(nav, /@media \(max-width:\s*760px\)[\s\S]*?\.trip-details-toggle\s*\{\s*min-height:\s*44px;\s*\}/);
  assert.match(nav, /@media \(max-width:\s*380px\)[\s\S]*?\.trip-option \.trip-minutes,\s*\.alt-option \.trip-minutes,\s*\.route-card-time\s*\{\s*font-size:\s*1\.125rem;\s*\}/);
});

test("autocomplete dropdowns share accent selection indicators and avoid mobile overlap across pages", () => {
  const nav = readCss("nav.css");
  const home = readCss("home.css");
  const profile = readCss("profile.css");
  for (const css of [nav, home, profile]) {
    assert.match(css, /\.place-option\[aria-selected="true"\]\s*\{[\s\S]*?box-shadow:\s*inset 3px 0 0 var\(--accent\)/);
    assert.match(css, /\.place-option\[aria-selected="true"\]\s*>\s*\.icon/);
  }
  assert.match(home, /\.hub-hero-inner\s*\{[\s\S]*?z-index:\s*3;/);
  assert.match(home, /@media \(max-width:\s*760px\) and \(max-height:\s*660px\)[\s\S]*?\.hub-results\s*\{[\s\S]*?max-height:\s*min\(28dvh,\s*160px\)/);
});
