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
| BUG-06 | Cold start: first request after 15 min idle shows Render's "service waking up" page; home took 27 s on 2026-12-20 | Claude, 2026-12-20 | confirmed (free-plan behaviour) | CL-07, AD-04 |
| BUG-07 | Render auto-deploy doesn't fire after CI passes; every release needs Manual Deploy | Claude, 2026-12-08 | confirmed | CL-08 |
| BUG-08 | Duplicate Photon requests per search | Muse (preliminary audit), 2026-12-20 | new: details in MU-01 | MU-03 |
| BUG-09 | Possible Nominatim usage-policy violation: autocomplete (per-keystroke) requests | Muse (preliminary audit), 2026-12-20 | new: details in MU-01 | MU-03 |
| BUG-10 | Map tiles from tile.openstreetmap.org: not allowed for heavy use, won't scale | Muse (preliminary audit), 2026-12-20 | new | CL-03 (engine), MU-03 (policy) |
| BUG-11 | Walking-routing provider restrictions (public router terms / rate limits) | Muse (preliminary audit), 2026-12-20 | new | CL-04 (alternatives), MU-03 (policy) |
| BUG-12 | GitHub Actions workflows have broader permissions than needed | Muse (preliminary audit), 2026-12-20 | new | MU-05 |
| BUG-13 | Contradictory documentation between files | Muse (preliminary audit), 2026-12-20 | new: list in MU-01 | MU-06 |
| BUG-21 | Step-free entrance/elevator-outage behaviour needs a safety-focused correction and golden tests (public summary in MU-01) | Muse audit, 2026-12-20 | new | Claude (CL-12) |
| BUG-22 | Realtime correctness gaps: cancelled/skipped services, live/scheduled merging, departure-board filtering and freshness labels need fixes/fixtures | Muse audit, 2026-12-20 | new | Claude, MU-11 tests |
| BUG-23 | Transfer allowances and entrance/exit choice can produce unrealistic connections or misleading walks | Muse audit, 2026-12-20 | new | Claude, MU-11 tests |
| BUG-24 | Planner/journey coherence: slow requests need timeout/retry, autocomplete selection must stay stable after reordering, and walk/arrival arithmetic must reconcile | Muse audit, 2026-12-20 | new | Claude/Muse, MU-11 |
| BUG-25 | Search trust: exact address/branch ranking, ambiguity handling, provider degradation and partial-result caching need stronger guarantees | Muse audit, 2026-12-20 | new | MU-02, MU-03, MU-04 |
| BUG-26 | Arrive-by, next-service-day, holiday/DST and stop-level planned-work cases need explicit handling and tests | Muse audit, 2026-12-20 | new | Claude, MU-11 tests |
| BUG-27 | Bus/LIRR coverage, schedule freshness, live-data status and fare completeness should be explicit rather than silent | Muse audit, 2026-12-20 | new | Claude |
| BUG-28 | Walking/map preview: street names, manoeuvre semantics, entrance endpoints, framing and clutter need improvement | Muse audit, 2026-12-20 | new | Claude, MU-11 tests |
| BUG-29 | Offline reliability: precache failures, stale-data labels, saved-plan age and tile limitations must not fail silently | Muse audit, 2026-12-20 | new | MU-11, Claude |
| BUG-30 | Security/privacy hardening programme required; sensitive details intentionally omitted from this public board until remediation is merged/deployed | Muse audit, 2026-12-20 | new | MU-10, MU-12 |
| BUG-31 | Performance/provider ceilings: cold starts, planner CPU, payload/polling bandwidth and donated-endpoint budgets need measurements and thresholds | Muse audit, 2026-12-20 | new | Claude, MU-03, MU-11 |
