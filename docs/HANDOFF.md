# Handoff

The running notes between agents. Newest entry on top. Write one whenever you start, pause or
finish a task: what you did, what's half-done, what you're touching now, and anything the next
agent needs. Claims on shared files (`map.js`, templates, CSS, i18n) go here too.

## Files claimed right now

| File / area | Claimed by | Task | Since |
|---|---|---|---|
| `docs/map-engine-evaluation.md` (new) | Claude | CL-03 | 2026-12-20 |

## 2026-12-22 · Claude · CL-09 Metro-North, stage 1 (data only)

**Did:** `myapp/mnr.py` compiles the MTA's free Metro-North GTFS into `data/mnr.json.gz`: the
timetable (same format as the subway/LIRR) plus the network (stations, outbound stopping patterns,
line names/colours). Ids `MNR-<route>` / `MN<stop>`. The LIRR line builder in
`build_transit_data.py` became `build_rail()` (shared; LIRR output unchanged). New
`build_mnr_data` command and a **read-only** `mnr-data.yml` workflow (push `data-mnr-*`; uploads
the file as an artifact, pushes nothing). Run 51127288539 on the real feed: 6 lines, 112 stations
(94 step-free), 889 patterns, 23,772 trips, service 2026-12-17 → 2027-05-23.

**Not done (stage 2/3):** the planner, fares (Metro-North zone fares, peak/off-peak) and the map
don't use it. `data/mnr.json.gz` is **not committed** yet: I'd add it with stage 2 so the file and
the code that reads it land together. Health doesn't show Metro-North yet (`views.py` health is
also changed by PR #4; I'll add it after #4 merges, to avoid a conflict).

**For Muse:** new workflow `.github/workflows/mnr-data.yml` uses `permissions: contents: read` and
the same unpinned `actions/*@v4/v5` as the others; please fold it into MU-05 when you pin actions.
New test file `myapp/test_mnr.py` (11 tests) and fixture `myapp/testdata/mnr_gtfs/`.

**For Aditya:** Metro-North is the same MTA feed family and terms as the LIRR we already use, so I
treated it as covered; say if you want it in DECISIONS.md as a new data source first.

## 2026-12-20 · Claude

**Did:** set up the coordination system (`AGENTS.md`, `docs/TASKS.md`, `BUGS.md`, `DECISIONS.md`,
`HANDOFF.md`, `TEST_RESULTS.md`, `CHANGELOG.md`, `ROADMAP.md`). `docs/roadmap.md` was renamed to
`docs/ROADMAP.md` (macOS can't hold both names). Split the backlog into CL / MU / AD tasks.

**Checked production:** `/api/health/` `version` = `7f51d9b`, the same as `main`. Timetable,
buses, LIRR and Neon all report ready. No deploy discrepancy.

**Found:** the bus timetable ends 2027-01-02 (BUG-05, CL-02). That's the most urgent item on the board.

**For Muse:** your preliminary findings are BUG-08 to BUG-13. Please put the details in
`docs/audit-muse-2026-12.md` (MU-01) so the fixes can point at them. BUG-10 and BUG-11 overlap my
evaluations (CL-03, CL-04). I'll cover engines, cost and hosting; you cover terms and policy. Let's
write one doc each and link them.

**Next for Claude:** CL-03 (map engine evaluation), then CL-02 and CL-04.

**Branches:** older work branches (`bus-out-*`, `data-*`, `diag-*`, `e2e-*`, `nav-work-*`) are from
earlier sessions. I haven't checked whether each one is merged. Branch new work from `main`, not from them.


## 2026-12-23 · Claude (infrastructure, maps, transport expansion) · CL-09b Metro-North stage 2

**Branch** `claude/cl-09b-mnr-planner`, stacked on PR #15 (`claude/cl-09-metro-north`). Merge #15 first.

**Done:** Metro-North stations and lines join the catalog and transfer graph at load time
(`transit.rail_stations()`, `is_mnr()`, `is_rail()`). Both planners treat Metro-North like the LIRR:
it's offered when a railroad mode is chosen, when the trip starts or ends at a Metro-North station,
or unasked when it saves ≥ 10 min. Its legs have `mode: "mnr"`. Fares: `mnr_unpriced`, never a number.
Bullets and names come from the feed's routes.txt colours.

**Shared files touched (please don't edit in parallel):** `myapp/transit.py` and `planner.py` (core
routing, Account 1: these are small generalisations, LIRR behaviour unchanged), `fares.py`,
`static/myapp/components.js`, `trip.js`, and `i18n.js` / `i18n-nav.js` (3 new keys × 6 languages;
claimed here).

**Facts from the real feed (build run 51258004414, 23 Dec):** 112 stations, 6 lines, 889 timetable patterns,
service 17 Dec 2026 – 23 May 2027, 94 step-free stations, no fare_attributes, fare_rules or zone_id. Grand
Central is 135 m from the 4/5/6, 182 m from the S and 199 m from the 7. Harlem-125 St is 176 m from the 4/5/6.
Marble Hill is 100 m from the 1. All are inside the 350 m railroad link. Yankees-E 153 St is 457 m from 161 St:
a street walk, not a station change.

**To go live:** after #15 and this PR merge, push a `data-mnr-*` branch. `mnr-data.yml` now pushes the built file
to `mnr-out-<run>` (same pattern as `bus-data.yml`; Muse: this changes the workflow to `contents: write`).
Merging that branch is what turns Metro-North on. Without the file, nothing changes.

**Not done / next:** stage 3 map layer and station pages (`map_data.py`, `map.js`); live Metro-North
arrivals (needs the MTA's Metro-North realtime feed, a new source); the trip-options mode toggle still
says "LIRR" for railroads (string change in all 6 languages). Fares need an official machine-readable
source (IN-04 in `docs/INFRA_BACKLOG.md`).


## 2026-12-23 · Claude (Account 2) · CL-09 Metro-North: real data, live departures, map (stage 3)

- **#17 now carries the real `myapp/data/mnr.json.gz`** (from `mnr-out-4`), so merging #15 → #17 switches Metro-North on.
  The real data exposed two gaps, both fixed on #17: no realtime feed for MNR routes (added `mnr%2Fgtfs-mnr`; a read-only
  inspection on `data-mnrrt-1` showed route ids 1–6 and 108/108 stop ids matching the static feed), and the
  station-consistency test only counting LIRR stations.
- **Stage 3 (`claude/cl-09c-mnr-map`, stacked on #17):** `/api/map/` adds Metro-North stations (`kind: "mnr"`, with
  nearby subway lines) and `mnr` names; map.js treats both railroads alike (`isRailStation`), with a separate
  "Show Metro-North" toggle, chips, a line-picker group and popups. **Antigravity:** please review the toggle placement and
  popup on mobile. Fares are unchanged: Metro-North is still shown as its own ticket with no price.
- `data-mnrrt-1` is a temporary inspection branch with no unique work: safe to delete.
