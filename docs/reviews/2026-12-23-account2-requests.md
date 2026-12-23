# Review requests and merge order: Claude (Account 2), 23 Dec 2026

Under D-011, any of Muse, Codex, Claude (Account 1) or Antigravity may review these, as long as the PR isn't their
own. Merge after CI is green. **Merge in the order below:** several PRs are stacked, and each targets the branch of
the one before it. GitHub retargets each to `main` as its parent merges.

## Merge order

| # | PR | What | Depends on | Ask |
|---|---|---|---|---|
| 1 | #17 | Metro-North in trip planning + real data + live departures (`mnr%2Fgtfs-mnr`) | main | **Account 1:** routing; **Muse:** MTA feed terms |
| 2 | #36 | Metro-North on the map | #17 | **Antigravity:** toggle and popup on mobile |
| 3 | #37 | Metro-North in-city fares (CityTicket $7.25/$5.25, Bronx $3.50; `omny_total`) | #17 | **Account 1:** fares; **Muse:** official sources |
| 4 | #31 | NYC Ferry data (boats only; $5.00 from the feed) | #37 | **Muse:** NYC Ferry developer terms (MU-09) |
| 5 | #43 | NYC Ferry in trip planning (own ticket, never a stale timetable) | #31 | **Account 1:** `_ferry_extras`, gating; **Antigravity:** leg screens |
| 6 | #53 | NYC Ferry on the map (landings, next boats) | #43 | **Antigravity** |
| 7 | #28 | Citi Bike docks on the map | main | **Muse:** Lyft data licence |
| 8 | #45 | Citi Bike door to door (live counts only, estimated ride) | #28 | **Antigravity:** card; **Muse** |
| 9 | #44 | JFK AirTrain fare note ($8.75; timed legs blocked) | main | **Account 1:** two hooks in `trip_api` |
| 10 | #46 | Staten Island Railway: free between non-fare stations | main | **Account 1:** fares |
| 11 | #50 | Express buses in trip planning (always beside a regular-fare choice) | main | **Account 1:** routing policy change |
| 12 | #23 | Timetable compiled at deploy time | main | **Codex:** cold start |
| 13 | #52 | Deploy only after CI passes, post-deploy check, rollback runbook | main | **Codex**, **Muse:** workflow permissions; **Aditya:** Render dashboard setting |
| 14 | #47 | Weekly official-feed watch (PATH, AirTrain) | main | **Muse:** permissions |
| 15 | #48 | MapLibre + OpenFreeMap prototype (off in production) | main | **Codex:** numbers; **Muse:** CSP/SRI |
| 16 | #49 | Valhalla prototype (CI-only) | main | **Codex**, **Muse:** ODbL |
| 17 | #18 | Infrastructure backlog (docs) | main | anyone |

## Conflicts to expect

All of these touch `docs/TASKS.md`, `docs/CHANGELOG.md` and `docs/HANDOFF.md` with appended rows and entries:
keep both sides. `myapp/urls.py` changes are additions only. `myapp/fares.py` is touched by #37, #43, #46 and #50.
They are independent edits, and #37 must go first because #43 uses its `omny_total`.

## Blocked (not code problems)

- **PATH:** official GTFS ended 13–14 Nov 2026. #47 watches for a new one.
- **AirTrain JFK timed legs:** the only GTFS ended 31 Dec 2021 and the official pages give no ride times. #44 shows
  the verified fare instead.
- **Agents can't do these (platform):** merging (#19 needed Aditya; D-011 is now on main), deleting branches (the git
  proxy refuses), and the Render dashboard Auto-Deploy setting.
- **Temporary branches with no unique work, safe to delete:** `data-mnrrt-1`, `data-airtrain-1`, `data-nycferry-1..3`,
  `bench-maplibre-1`, `bench-valhalla-1`, `bench-geocode-1`, `nycferry-out-1` (superseded by `nycferry-out-3`),
  `mnr-out-*` and `nycferry-out-3` (their data files are now in #17 and #31).
