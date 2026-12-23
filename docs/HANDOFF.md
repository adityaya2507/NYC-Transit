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
