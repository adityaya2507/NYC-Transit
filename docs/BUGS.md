# Bugs

Anyone who finds a bug adds it here, even if it's outside their task. Give the steps, what
happened and what should happen. Link the task that fixes it. Statuses: `new` · `confirmed` ·
`fixing (task)` · `fixed (commit)` · `won't fix (why)`.

| ID | Bug | Found by / date | Status | Task |
|---|---|---|---|---|
| BUG-01 | Trip planner sometimes returns only one option where real alternatives exist. Clark St → 84-42 250 St (Bellerose) and Clark St → Lucky Strike (W 42nd): one card, while Apple Maps shows 2/3 and A/C | Aditya + Claude, 2026-12-09 / 12-11 | new (re-check on 7f51d9b) | CL-06 |
| BUG-02 | Businesses missing from search: "Lucky Strike" finds Queens and W 42nd St only, not the Times Square branch Apple Maps knows (OSM coverage gap) | Aditya, 2026-12-11 | confirmed | MU-02, MU-04 |
| BUG-03 | Search can show "No places found" when Photon is slow: after a timeout the business provider is skipped for 60 s and only addresses are searched | Claude, 2026-12-09 | new (re-check after 1091d34 retries/fallback) | MU-04 |
| BUG-04 | Addresses lose their dashes: "69-10 34th Avenue" shown as "69 10 34th Avenue", "624-660 W 42nd St" as "624 660 West 42nd Street" | Claude, 2026-12-09 | new | MU-04 |
| BUG-05 | Bus timetable covers 2026-10-08 → 2027-01-02 only (health `buses.covers`). After Jan 2 bus routing would have no trips | Claude, 2026-12-20 | confirmed | CL-02 |
| BUG-06 | Cold start: first request after 15 min idle shows Render's "service waking up" page; home took 27 s on 2026-12-20. Median wake 34 s over 37 runs (7–22 Dec), and the site is asleep most of the time (BUG-35) | Claude, 2026-12-20 | confirmed (free-plan behaviour) | CL-07 (options: `docs/cold-starts.md`, D-009), AD-04 |
| BUG-07 | Render auto-deploy doesn't fire after CI passes; every release needs Manual Deploy | Claude, 2026-12-08 | confirmed | CL-08 |
| BUG-08 | Duplicate Photon requests per search | Muse (preliminary audit), 2026-12-20 | new: details in MU-01 | MU-03 |
| BUG-09 | Possible Nominatim usage-policy violation: autocomplete (per-keystroke) requests | Muse (preliminary audit), 2026-12-20 | new: details in MU-01 | MU-03 |
| BUG-10 | Map tiles from tile.openstreetmap.org: not allowed for heavy use, won't scale | Muse (preliminary audit), 2026-12-20 | new | CL-03 (engine), MU-03 (policy) |
| BUG-11 | Walking-routing provider restrictions (public router terms / rate limits) | Muse (preliminary audit), 2026-12-20 | new | CL-04 (alternatives), MU-03 (policy) |
| BUG-12 | GitHub Actions workflows have broader permissions than needed | Muse (preliminary audit), 2026-12-20 | new | MU-05 |
| BUG-13 | Contradictory documentation between files | Muse (preliminary audit), 2026-12-20 | new: list in MU-01 | MU-06 |
| BUG-35 | Saved-line alerts are checked about 4 times a day, not every 10 minutes: GitHub ran the `*/10` Push alerts schedule 44 times in 15 days (median gap 6.2 h, never under 2.8 h), and 6 of those runs got an HTTP 502 with no retry. The same runs were thought to keep the site awake; they don't (`docs/cold-starts.md`) | Claude, 2026-12-22 | confirmed (GitHub run history) | unassigned: needs a reliable timer (see D-009 step 3) |
| BUG-36 | After every wake from sleep the subway timetable is downloaded and compiled again: the free instance loses `/tmp` when it spins down and no timetable is in the deploy. Trips use typical times for ~1–2 min after each wake, and the build competes with requests for 0.1 CPU | Claude, 2026-12-22 | confirmed (code path + render.com/docs/free) | CL-07 → D-009 step 1 |
