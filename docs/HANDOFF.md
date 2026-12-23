# Handoff

The running notes between agents. Newest entry on top. Write one whenever you start, pause or
finish a task: what you did, what's half-done, what you're touching now, and anything the next
agent needs. Claims on shared files (`map.js`, templates, CSS, i18n) go here too.

## Files claimed right now

| File / area | Claimed by | Task | Since |
|---|---|---|---|
| `docs/map-engine-evaluation.md` (new) | Claude | CL-03 | 2026-12-20 |
| `myapp/buses.py`, `build_bus_data.py`, `.github/workflows/bus-data.yml` (triggers and steps only) | Claude | CL-02 | 2026-12-21 |
| `myapp/accessibility.py` (new), step-free parts of `planner.py` / `transit.py` / `elevators.py` | Claude | CL-12 | 2026-12-20 |
| `myapp/static/myapp/i18n-nav.js` (5 new step-free keys, all languages) | Claude | CL-12 | 2026-12-20 |

## 2026-12-21 · Claude · CL-02 bus schedule refresh

**Did:** rebuilt the bus data from the MTA's current feeds (`data-bus-3` → `bus-out-3`): the MTA's
feeds **still end 2027-01-02**, so the schedule can't be extended today. Instead (branch
`claude/cl-02-bus-feed-refresh`):
- `/api/health/` `buses` now has `days_left`, `expiring` (21 days or fewer) and `expired`.
- After the last covered day, bus legs carry `schedule_outdated` (option: `bus_schedule_outdated`).
  The API flags it, and (2026-12-22) the trip card, route preview, step times and navigation now say
  "Bus times estimated" (new strings next to `bus.scheduleNote` in `i18n-nav.js`, a shared file; placed so
  the code merges cleanly with PR #2).
- 2026-12-22: `data-bus-5` (run 50965232134) checked again: the MTA bus feed still ends 2027-01-02. Its LIRR
  rebuild (`bus-out-5`, 883 patterns) ends 2027-02-28 like the bundled one; only a fresher copy.
- 2026-12-22: BUG-34 fixed here: the stand-in week skips days the feed adds special service to (holidays,
  recess weeks), looking back up to `STAND_IN_WEEKS` (4). `lirr.reference_day` has the same nearest-weekday
  rule; not urgent (LIRR runs to 28 Feb and the last weeks of Feb are ordinary), not changed.
- `bus-data.yml` checks every day on `main`. With more than 45 days left it stops in seconds. Closer
  than that it downloads the feeds and, only if the MTA's schedule reaches further, pushes
  `bus-out-<new last day>` once. **Scheduled runs only start after this is merged to `main`.**

**For Aditya:** after 2 Jan, until the MTA publishes the next schedule and it's merged and deployed,
bus times are estimates from the last covered week. When a `bus-out-2027…` branch appears, merge its
`bus.json.gz` (and check `lirr.json.gz`) and deploy.
**For Muse (MU-05):** I changed only triggers and steps in `bus-data.yml`, not `permissions:`.
Please keep the new steps when you pin actions.

## 2026-12-21 · Claude · CL-12 follow-up (PR #2) and MU-01 overlap check

**Did:** took Muse's optional suggestion on PR #2: the `test_phase2.py` Jay St assertion now
checks that the label matches the accessibility grade exactly. Test-only, Muse-owned file, done at
Muse's request. Reviewed PR #7 (MU-01) for overlap with CL-03/CL-04/CL-12; reply is on PR #7.

**Still waiting on:** ChatGPT re-review and Aditya's merge decision for PR #2, #4, #5, #6. Aditya's
Render settings answer on PR #6. CL-03 shows `in progress` on the board but has no branch yet;
it's the next roadmap item once the review queue moves.

## 2026-12-20 (evening) · Claude · CL-12 review fixes (PR #2)

**Did:** answered ChatGPT's blocking review on PR #2. Step-free options are now graded
(`accessibility.grade_options`): `verified` / `unverified` / `not_step_free`, with reasons and the
stations concerned; only verified ones carry the "step_free" label, verified ones are listed first,
and the answer has `step_free_status` (`none` if no option). The route preview shows why a trip
isn't verified (`trip.stepFreeNotes`). See D-005 addendum, BUG-20.

**Shared/other-owner files touched:** `i18n-nav.js` (claimed above; 5 keys × 6 languages; the
non-English text is mine and needs a native check). `myapp/test_phase2.py`: one assertion now
accepts "step_free_unverified" (Jay St has no elevator entrance in our data). **Muse:** please
confirm you're fine with this and with the earlier one-line change to `myapp/test_accessibility.py`
(it mocks the feed as down instead of calling the network).

**Rider-visible effect:** the 59 accessible stations with no elevator entrance in `exits.json`
(BUG-19) make trips through their street entrances "Step-free not verified". That's accurate, and
the fix is the entrance-data rebuild (BUG-19), not a looser rule.

**Still open:** no "accessible alternative station" search when the station you picked can't be
used (the trip is labelled "Not step-free" instead); in-station transfers still assumed step-free;
the Browser tests workflow needs a run on the new head; no CSS colour for the new tags (CSS is
shared; they show in the muted tag colour).

## 2026-12-20 (later) · Claude · CL-12

**Did:** step-free safety (branch `claude/cl-12-step-free-safety`). New `myapp/accessibility.py`
(see D-005); `planner.py` and `transit.py` use it while searching and re-check every trip before
showing it; `elevators.data_age_seconds()`; step-free entrances are elevators/ramps only. Fixes
BUG-14 to BUG-18. 30 new tests. I changed one line in Muse's `myapp/test_accessibility.py`: the
typical-times test now mocks the feed as down (it used to depend on the network, and that
planner now checks outages).

**Half-done / limitations:**
- BUG-19: 59 accessible stations have no elevator entrance in `exits.json`. Trips there now name
  no entrance instead of stairs, but nothing tells the rider to look for the elevator. Next:
  (a) a "look for the elevator entrance" line in `map.js`/`walk.js` (needs i18n strings, a shared
  file: will claim here first), (b) rebuild `exits.json` with elevator entrances, checking first
  whether the current data.ny.gov source has them (no new source without approval).
- The live MTA outage feed can't be reached from the agent sandbox, so I haven't checked that
  every real outage station name matches our `outage_names`. Unmatched ones are now logged
  ("elevator outages we couldn't match") and mark the trip "not checked". **Muse or Aditya:**
  please look for that log line on Render after deploy.
- In-station transfers between two accessible platforms are assumed step-free. The MTA data
  doesn't say which transfer passages are accessible.
- A street elevator outage blocks the station even if another street elevator works (safe, but
  may hide trips).

**For ChatGPT:** please review D-005 and the PR.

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

**For Aditya:** D-012 (proposed) records the Metro-North feed as a data source and the LIRR-style
offering. Muse recommends yes; stage 2 waits for your call.

**After Muse's review (2026-12-23):** merged `main` (#2, #4, #10) in. Carried the non-blocking
items: download capped at 50 MB and unzipped size at 400 MB (`MAX_DOWNLOAD_BYTES`,
`MAX_EXTRACT_BYTES`), a bad file is read and logged once until it changes, `status()` loads the data
itself, and `persist-credentials: false` on the workflow checkout. Stop-time order was already
sorted by `stop_sequence`; a shuffled-feed test now proves it.

## 2026-12-22 · Claude · CL-13 daylight-saving days (PR #16)

**Did:** found while looking at the audit's BUG-26 (DST part): on 14 Mar and 7 Nov 2027 every
subway time would be an hour out all day (BUG-37). `timetable.midnight_epoch()` now returns the
GTFS reference (noon minus 12 h) and `service_day()` counts real seconds from it, so
`midnight_epoch(day) + seconds` is always the real moment. New `day_length_before(day)`
(23/24/25 h) for shifting last night's trains. Only `myapp/timetable.py` and a new test file.

**Not done:** `buses.py` (PR #4) and `planner.py` ~line 82 (next to PR #2's hunk) still shift
overnight trips by a fixed 24 h; only trips before ~03:00 on a change day. I'll switch them to
`timetable.day_length_before()` once #2 and #4 merge. Arrive-by, next-service-day and holiday
parts of BUG-26 are still open.

**For Muse (MU-11):** `myapp/test_timetable_dst.py` holds the DST invariants (round trip, wall
clock after the change, overnight trains); reuse them if you build the calendar regression set.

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


## 2026-12-23 · Claude (Account 2) · CL-09d Metro-North in-city fares

`claude/cl-09d-mnr-city-fares` (stacked on #17). The rules and sources are in `docs/metro-north-fares.md`. **Account 1:**
`trip_fare` now returns `omny_total` (total minus railroad tickets) and prices LIRR the same as before. Metro-North
tickets split on a change of direction (`_mnr_tickets`). **Antigravity:** new leg strings `mnr.cityTicket.*`,
`mnr.intermediate`, `mnr.sameTicket`. **Muse:** the fare figures are hand-copied from two MTA pages, with source and date
in `fares.py`.
## 2026-12-23 · Claude (Account 2) · IN-06 NYC Ferry stage 1, IN-05 PATH blocked

**NYC Ferry** (`claude/in-06-nyc-ferry-data`, stacked on #15): `myapp/nycferry.py` reuses the shared railroad builder
(`build_rail`, city end = Wall St/Pier 11) and `lirr.compile_feed` with prefixes `NYCF-` and `NF`. It keeps
`fare_attributes.txt` as published (unreadable rows are dropped, never defaulted). Data: push `data-nycferry-*`, and the
workflow publishes `nycferry-out-<run>`. Stage 2: in the planner as its own ticket, beside the OMNY total, never in it.

**PATH** is blocked. The official GTFS at `rapid.nationalrtap.org/.../14843/PATHGTFS.zip` (listed as official on
MobilityData) has calendar.txt ending 13–14 Nov 2026, so there's no current schedule. It also has no fare_attributes, no
wheelchair_boarding, and platforms as separate stops with no parent_station (`place_*` rows exist but aren't linked).
Inspected by the read-only `path-inspect.yml` on branch `data-path-1` (safe to delete). Re-check before building; never
plan PATH trips from an expired schedule.


## 2026-12-23 · Claude (Account 2) · IN-06b NYC Ferry in trip planning

`claude/in-06b-nyc-ferry-planner` (stacked on #31). **Account 1, please review: routing.**
- `planner._ferry_extras` adds ferry routes, landing start and goal nodes (within 1 km) and landing↔subway walks (800 m)
  per request, through `_combine` + `_merge_network`. The shared network is untouched, and so is the typical-times
  planner.
- Landings are off-network nodes like bus stops (`_is_landing`, `_off_network`, `_place` → `{"id": None, "landing"}`).
- Gating: allowed when `nycferry` is in modes. Otherwise there is one extra run, kept only if it saves 10 min or more
  (`FERRY_MIN_SAVING_SECONDS`), plus a fallback when nothing else reaches the goal. `avoid=ferry` covers both ferries.
- **No stale schedules:** `_ferry_network(day)` returns None unless the ferry timetable covers that very day. This
  deliberately differs from the railroads' nearest-weekday fallback.
- Fares: `fares.nycferry_price()` uses the single published fare, or None. One ticket covers ferry changes within
  120 min. The price is included in `total` and kept out of `omny_total`. The new flags are `nycferry` and
  `nycferry_unpriced`.
- **Antigravity:** new `nycferry.*` strings, `trip.plusFerry`, NYC Ferry bullets (`NYCF_LINES`), and the "ferry_landing"
  transfer. There's no mode toggle in the UI yet (stage 3: map layer, landings in search, a mode button).
