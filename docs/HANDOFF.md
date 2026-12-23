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

## 2026-12-23 · Claude (Account 1) · CL-17 journey matrix and what it found

**Did:** `python manage.py check_journeys` plans 560 repeatable journeys (five boroughs, overnight, arrive-by, step-free with
elevators out, suspensions, weekend, addresses with buses, LIRR) and checks rules in `journey_checks.problems_with`. New
"Journeys" CI job runs all of them when routing code or data changes; the normal suite runs about 50. It found BUG-41 to BUG-44,
fixed in the same PR. `NEXT_DAY_SECONDS` (CL-15) is now 6 h, so an arrive-by early in the morning sees all its trains.
**Station complexes** now come from `data/complexes.json` (the MTA's station list, data.ny.gov 39hk-dx4f, the same open-data
portal as the entrances), not from the entrance rows. **Muse:** please add it to `docs/licensing.md`.
**Everyone:** when you add a mode or change routing, add a kind to `journey_checks.cases` (Account 2: Metro-North, ferry).
**Limits:** the 2017 test timetable; rules check that answers make sense, not that they're the best possible.
**Shared files:** one line in `map.js`, one key in `i18n-nav.js` (non-English text needs a native check).

## 2026-12-23 · Claude (Account 1) · CL-15 trips across midnight

**Did:** a service day's list (`Timetable.starts_for`, `Buses.starts`, `ferry.routes`, `schedule.departures`) now also
has the next day's trains starting before 04:00 (`NEXT_DAY_SECONDS`), as times past 24:00. The fixed 24 h shifts CL-13
left in buses, ferry and the planner's live cutoff now use the real day length. Live trips count from their own date.
**Account 2:** Metro-North uses the same `Timetable` class, so it gets this without changes.
**Still open in BUG-26:** holidays for the ferry; stop-level planned work.

## 2026-12-23 · Claude (Account 1) · CL-14 cancelled trains and skipped stops

**Did:** `arrivals.parse_feed_full` leaves out cancelled trips and skipped stops, and lists cancelled subway
trips in `cancelled`. The planner drops their timetable copies (`router.build_routes(cancelled=)`), and the
line board (`lines.board`) never shows a timetable row for a trip the live feed tracks or cancels.
**Limits:** only helps when the MTA marks the trip or stop in the feed; I couldn't see the live feed from here, so
how often it does isn't measured. LIRR cancellations leave the station boards, but LIRR trips are planned from
the timetable only. **For Muse (MU-11):** fixtures for BUG-22 can reuse `feed()` in `test_live_cancelled.py`.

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
