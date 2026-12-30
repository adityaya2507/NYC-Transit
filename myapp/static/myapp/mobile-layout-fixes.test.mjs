import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const dir = path.dirname(new URL(import.meta.url).pathname);
const read = (name) => fs.readFileSync(path.join(dir, name), "utf8");

test("a11y popover and map bottom sheet prevent 320px/390px horizontal overflow", () => {
  const site = read("site.css");
  assert.match(site, /\.a11y-panel\s*\{[\s\S]*?position:\s*fixed;\s*left:\s*12px;\s*right:\s*12px;/);
  assert.match(site, /\.map-panel-body\s*\{[^}]*overflow-x:\s*hidden/);
  assert.match(site, /\.map-panel-body\s*>\s*\*,[\s\S]*\.trip-more-options-body\s*>\s*\*[^}]*min-width:\s*0/);
  assert.match(site, /\.map-panel-body\s+\.trip-prefer\s+select\s*\{[^}]*min-width:\s*0/);
  assert.match(site, /\.map-panel-body\s+\.filter\s+span\s*\{[^}]*overflow-wrap:\s*break-word/);
});

test("line and lines pages wrap mobile CTAs/tabs cleanly and fit 320px grids", () => {
  const lines = read("lines.css");
  const line = read("line.css");
  assert.doesNotMatch(lines, /minmax\(320px,\s*1fr\)/);
  assert.doesNotMatch(line, /minmax\(320px,\s*1fr\)/);
  assert.match(lines, /minmax\(min\(100%,\s*320px\),\s*1fr\)/);
  assert.match(line, /minmax\(min\(100%,\s*320px\),\s*1fr\)/);
  assert.match(line, /\.lh\s+\.lp-actions\s*\{[^}]*flex-wrap:\s*wrap;\s*overflow-x:\s*visible/);
  assert.match(line, /\.lp-tabs\s*\{[^}]*position:\s*static;\s*flex-wrap:\s*wrap;\s*overflow-x:\s*visible/);
});

test("mobile interactive controls and Nav Settings close button meet 44px touch targets", () => {
  const site = read("site.css");
  const lines = read("lines.css");
  const stations = read("stations.css");
  assert.match(site, /dialog\.nav-settings\s+\.icon-btn[^{]*\{[^}]*min-width:\s*44px;\s*min-height:\s*44px/);
  assert.match(site, /\.line-chip\s*\{[^}]*min-width:\s*44px;\s*min-height:\s*44px/);
  assert.match(site, /\.map-toggle-summary\s*\{[^}]*min-height:\s*44px/);
  assert.match(site, /\.map-panel-toggle\s*\{[^}]*min-height:\s*44px/);
  assert.doesNotMatch(site, /\.map-panel-toggle\s*\{[^}]*min-height:\s*36px/);
  assert.doesNotMatch(site, /\.a11y-toggle,\s*\.profile-link\s*\{\s*width:\s*36px/);
  assert.match(site, /\.station-sign\s+\.detail-actions\s+\.btn[^}]*min-height:\s*44px/);
  assert.match(lines, /\.lx-star\s*\{[^}]*min-width:\s*44px;\s*min-height:\s*44px/);
  assert.match(stations, /\.board-chip\s*\{\s*min-height:\s*44px;/);
  assert.match(read("sw.js"), /\/static\/myapp\/line\.css/);
});

test("comparisonCard removes redundant live pill while keeping mixed/stale/outdated badges", () => {
  const mapJs = read("map.js");
  assert.match(
    mapJs,
    /badge\.dataset\.freshness === "scheduled"\s*\|\|\s*badge\.dataset\.freshness === "live"/,
  );
});
