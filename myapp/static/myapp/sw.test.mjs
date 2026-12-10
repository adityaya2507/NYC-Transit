import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const dir = path.dirname(fileURLToPath(import.meta.url));
const sw = fs.readFileSync(path.join(dir, 'sw.js'), 'utf8');
const precache = new Set(JSON.parse(sw.match(/const PRECACHE = (\[[\s\S]*?\]);/)[1].replace(/,\s*\]/, ']')));

/** Every module a page script loads, following `import ... from "./x.js"` and `import("./x.js")`. */
function closure(entries) {
  const seen = new Set();
  const walk = (file) => {
    if (seen.has(file)) return;
    seen.add(file);
    const src = fs.readFileSync(path.join(dir, file), 'utf8');
    for (const m of src.matchAll(/(?:import|from)\s*\(?\s*["']\.\/([\w-]+\.js)["']/g)) walk(m[1]);
  };
  entries.forEach(walk);
  return seen;
}

// The scripts of the pages the service worker keeps for offline use (/, /plan/, /map/, /lines/, /stops/, /stations/, /profile/).
const PAGE_SCRIPTS = ['home.js', 'map.js', 'lines.js', 'stops.js', 'stations-page.js', 'profile.js', 'planned.js', 'net.js', 'a11y.js'];

test('offline: every module the kept pages import is precached', () => {
  const missing = [...closure(PAGE_SCRIPTS)].map((f) => `/static/myapp/${f}`).filter((u) => !precache.has(u));
  assert.deepEqual(missing, []);
});
