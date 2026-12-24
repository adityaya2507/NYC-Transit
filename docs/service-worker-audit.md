# Service-worker audit (IN-60), 23 Dec 2026

Scope: `myapp/static/myapp/sw.js` (served at `/sw.js` by `views.service_worker`, `Cache-Control: no-cache`),
its registration in `net.js` and `push.js`, and the update banner. Audited by Claude (Account 2) on `main`
at 0b8527a. Fixed on `claude/in-60-sw-audit`; each fix has a test in `sw-runtime.test.mjs`, which runs the
real `sw.js` against an in-memory Cache Storage and a scripted network (6 of its 10 tests fail on the old
worker).

## Found and fixed

| # | Finding | Effect on riders | Fix |
|---|---|---|---|
| 1 | Install used `cache.addAll(PRECACHE)`, which is all-or-nothing, and swallowed the error | One slow or failed URL on install (a cold start on the free plan takes 25–40 s; any 404) left **no** offline copy at all, silently | Each URL is fetched and kept on its own (`Promise.allSettled`); a miss is picked up the next time that page is visited |
| 2 | Pages were kept under their full URL | Every planned trip (`/plan/?from=…&to=…`) added another copy of the planner page, so the cache grew without bound | Pages are kept under their path; `activate` deletes the per-trip copies earlier versions kept |
| 3 | A 502/503 from the server was shown even with a saved copy | During a deploy or a cold start a rider saw an error page instead of the last copy | Server errors (≥ 500) with a saved copy answer with that copy, marked `X-From-Cache` (the page says it isn't live). The error doesn't replace the copy |
| 4 | Redirected answers were kept | Safari refuses a page a worker answers with a redirected response ("Response served by service worker has redirections") | Only plain 200s that weren't redirected are kept (`keepable`) |
| 5 | Stale-while-revalidate with no copy and no network resolved to `undefined` | `respondWith(undefined)` throws: a confusing network error in the console | Answers `Response.error()` |

## Checked, no change needed

- **Live data is never served from the worker:** trips, train times, sign-in and anything not listed in
  `STALE_OK` / `FRESH_FIRST` go straight to the network (tested). Saved copies of status, alerts and
  elevators are network-first and marked `X-From-Cache` when used.
- **Updates:** `/sw.js` is `no-cache`; the new worker calls `skipWaiting` and `clients.claim`, and `net.js`
  offers a Reload banner on `controllerchange` only to pages that already had a worker (never forced
  mid-navigation). Code under `/static/` is network-first, so old and new modules aren't mixed.
- **Old caches** are deleted on activate (only the current `CACHE` is kept).
- **Precache list** matches what the kept pages import (`sw.test.mjs`).
- **No personal data** is kept: the kept pages are rendered without the rider's account (sign-in is
  client-side Firebase) and no `/api/account/` or push endpoint is cached.

## Left as is (limits)

- `CACHE` is still bumped by hand. Because code is network-first this only matters for dropping old
  copies, so it isn't urgent; a build-time version (e.g. the commit SHA) would remove the step.
- Rarely-changing data (`/api/map/`, `/api/line/…`, `/api/exits/…`) is shown from the cache at once and
  refreshed in the background, without an "as of" mark. It holds the network and station layout, not
  live times.
- `/api/line/…` and `/api/exits/…` copies are not capped, but they are bounded by the number of lines and
  stations (about 500 entries).
- Real-device checks (iOS standalone, airplane mode, network switch) need a phone: IN-62 / AD-03.
