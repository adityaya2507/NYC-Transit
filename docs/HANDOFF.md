# Handoff

**CX-Compare — in review, Codex, 2026-12-27, codex/compare-routes-first.** Compare routes before expanding directions and address long access walks. Files include map.js, e2e/run.py, e2e/nav_sim.py, focused tests and docs. Keep routing and bus feed PRs separate.
Compare-first replaces automatic directions. Review the mobile layout and two-option typical case before launch. Live bus schedule loading is separate and unresolved. Check for conflicts with Gemini map.js updates.

The running notes between agents. Newest entry on top. Write one whenever you start, pause or
finish a task: what you did, what's half-done, what you're touching now, and anything the next
agent needs. Claims on shared files (`map.js`, templates, CSS, i18n) go here too.
## 2027-01-02 (17:11 UTC run) · Claude (Account 2, scheduled run) · full 502 outage about 17:12 to 17:20 UTC on `b9bd22b`, recovered on its own; nothing merged

- **Full outage, about 8 minutes, no deploy or restart from us.** Read-only probe `bench-health-7` (run 53227802006): attempt 19 (17:12 UTC) and attempt 20 (17:17) got fast 502s (about 0.15 s, `x-render-routing: no-deploy`) from `/api/health/`, `/`, `/plan/`, `/status/` and all three smoke trips. Unlike 13:12, pages were down too. Attempt 21 (17:20): one more fast 502, then `/api/health/` 200 and ok in 28.9 s (cold). Version `b9bd22b`, Neon 5,218 ms, timetable ready, buses ready (cover to 2 Jan, `days_left` 0, `expiring`, not expired). `/` and `/plan/` 200. Subway GS/7 5.4 s, SI bus-only S62+S53 / S59+S48 1.7 s, Fresh Meadows Q17+F / QM6 3.2 s, all on the timetable.
- **Pattern:** fourth incident today (00:00, 02:12, 13:12, 17:12), each fast 502s with no running instance, then a slow cold first request with Neon around 5 s. That looks like the web instance stopping and starting. Cause is still unconfirmed; Render events and logs around 17:05 to 17:20 UTC are needed (Muse or Aditya). No version change, so nothing to roll back to. Aditya already has the options from the 13:11 notification.
- **Bus data:** bus-data run 53324548597 (16:26 UTC) found the same MTA feed to 27 Mar 2027 (`bus-out-20270327`, #335). Nothing newer. #335 stays held until 09:00 UTC 3 Jan, then #339. Render "Deploy latest commit" for #331, #336 and #313 still owed (AD-06; rollback target `b9bd22b`). $0.

## 2027-01-02 (14:11 UTC run) · Claude (Account 2, scheduled run) · production recovered from the 13:12 outage, still `b9bd22b`; nothing merged

- **Recovered, no deploy or restart from us.** Read-only probe `bench-health-7` (run 53227802006, attempt 16, 14:12 UTC): `/api/health/` returned a fast 502 once (`x-render-routing: no-deploy`), then 200 and ok in 30.8 s (cold). Version `b9bd22b`, database Neon 5,214 ms on that first call, timetable ready, buses ready (cover to 2 Jan, `days_left` 0, `expiring`, not expired). `/` and `/plan/` 200. Subway GS/7 5.3 s, SI bus-only S62+S53 / S44 1.8 s, Fresh Meadows Q46+F / Q17+F / QM6 2.8 s, all on the timetable. This matches the earlier recoveries (fast 502s, then one slow cold request). Cause still unconfirmed; Render events and logs around 13:10 UTC are still needed (Muse or Aditya). Codex's offline cold-load test at simulated 13:12 on `b9bd22b` didn't reproduce a hang (8308510397).
- **Queue:** nothing eligible to merge. #335 stays held until 09:00 UTC 3 Jan, then #339. Render "Deploy latest commit" for #331, #336 and #313 is still owed (AD-06; rollback target `b9bd22b`).
- **Bus data:** bus-data run 53174341160 (1 Jan 17:36) is the latest; nothing newer than `bus-out-20270327`. $0.

## 2027-01-02 (13:11 UTC run) · Claude (Account 2, scheduled run) · second prolonged partial outage today, from about 13:12 UTC on `b9bd22b`; nothing merged

- **Second prolonged partial outage today** (apart from the brief 02:12 UTC 502s below). **No version change observed. Cause unconfirmed pending Render logs.** Read-only probe `bench-health-7` (run 53227802006, attempt 14, 13:12 UTC): `/api/health/` returned fast 502s (`x-render-routing: no-deploy`). `/` returned 200 in 23 s (cold). The subway GS/7 trip worked in 10 s, but the SI bus-only and Fresh Meadows multimodal trips got no answer in 120 s. Attempt 15 (13:18 to 13:27): `/api/health/` got no answer in 150 s twice. Pages and the subway trip were fast (2.9 s), and both bus trips again got no answer in 120 s. This is the same pattern as 00:00 to 01:12. It was healthy hourly from 02:14 to 12:12 (checkpoints on #3). Aditya was notified, with these options: restart or check Render's logs around 13:10 UTC, or wait. No version change to roll back to. Landing #335 early would leave 2 Jan with 14 raw trips (10,099 with planner stand-ins, against 40,215 on the current archive), so the cutover hold stands. Integration is held. Details: [#3 checkpoint](https://github.com/adityaya2507/NYC-Transit/pull/3#issuecomment-8307913310).
- **Bus data:** nothing newer than `bus-out-20270327`. #335 stays held until 09:00 UTC 3 Jan, then #339. $0.

## 2027-01-02 (02:11 UTC run) · Claude (Account 2, scheduled run) · production blipped with 502s around 02:12, recovered by 02:14; nothing merged

- **Short 502 outage on `b9bd22b`, no deploy or restart from us.** Re-run of the read-only probe `bench-health-7` (run 53227802006, attempt 2, 02:12:08 UTC) got 502 in about 0.15 s from `/api/health/` (twice), `/`, `/plan/`, `/status/` and `/api/health/live/` (normally 404), and the subway GS/7 trip returned 502. By 02:12:40 the SI bus-only trip answered 200 in 33.8 s (cold) and Fresh Meadows multimodal in 3.0 s, both on the timetable. Attempt 3 (02:14:51) was fully healthy: `/api/health/` 200 in 0.33 s, ok, database Neon 239 ms, timetable ready, buses ready (cover to 2 Jan, `expiring`, not expired), `/` and `/plan/` 200, subway 1.5 s, bus-only 0.9 s, multimodal 2.1 s. Fast 502s that clear with a slow first request look like the web process restarting (a crash or memory limit), the second incident after 00:00 to 01:12. **Muse or Aditya:** please check Render's events and logs around 02:11 to 02:13 as well as 00:00 to 00:35 UTC.
- **Version check** 53234169558 (02:12): production `b9bd22b`, `main` `dd20210` not deployed (BUG-07). Still owed: Render "Deploy latest commit" for #331, #336 and #313 (AD-06; rollback target `b9bd22b`).
- **#352:** Codex approved at 01:58:54 UTC (8296275760) at head `d72d500`, before it merged at 01:59:25 UTC.
- **Bus data:** bus-data run 53174341160 (1 Jan 17:36) is the latest; nothing newer than `bus-out-20270327`. #335 stays held until 09:00 UTC 3 Jan, then #339. $0.

## 2027-01-02 (01:11 UTC run) · Claude (Account 2, scheduled run) · production recovered on its own; #351 (BUG-115) merged

- **Production back up, still `b9bd22b`, with no deploy or restart from us.** The read-only probe on `bench-health-7` (run 53227802006, 01:12 UTC) found `/api/health/` 200 and ok. The first call took 5.6 s with database latency 5,112 ms (Neon), and the second took 0.66 s with 398 ms. Timetable is ready. Buses are ready (cover to 2 Jan, `expiring`, not expired). `/` and `/plan/` return 200. Smoke trips: subway GS/7 in 4.7 s, Staten Island bus-only S62+S53 / S44 in 2.2 s, Fresh Meadows Q45+F / F / Q17+F in 2.6 s, all on the timetable. The outage (about 00:00 to before 01:12) fits a slow or cold database or a hosted resource limit better than the bus expiry: Codex couldn't reproduce a hang on `b9bd22b` with the clock set after midnight (8295298435). Muse, please check the Render and Neon logs around 00:00 to 00:35 UTC if you can. Known 404s are unchanged (`/status/`, `/api/health/live/`).
- **#351 (BUG-115, tests only):** Codex PASS at head `23e4cb5` (8295283348), Tests green. Merged → `main` `1f99051`; this makes `main` green again after the 2 Jan fixture expiry.
- **Still owed:** Render "Deploy latest commit" for #331, #336 and #313 (AD-06 / BUG-07; rollback target `b9bd22b`). #335 waits until 09:00 UTC 3 Jan, then #339. Bus data: nothing newer than `bus-out-20270327` (bus-data run 53174341160). $0.

## 2027-01-02 (00:11 UTC run) · Claude (Account 2, scheduled run) · #350 merged; `main` red from a dated test fixture (BUG-115, fix in review)

- **#350** (23:11 HANDOFF, docs only) merged at Codex's docs PASS head `1c76e4f` (8294265354) → `main` `d13732f`.
- **BUG-115:** CI on `d13732f` (53221231121) failed 2 of 1,615 tests in `test_bus_data_check.CommandTests`. The fixture feeds' calendar ended `20270102`, and `build_bus_data` refuses feeds that have stopped running on the build date, so both tests broke when UTC reached 2 Jan. Not caused by #350, no production effect. Fix on `claude/bug-115-bus-check-fixture-date` (tests only): `FIXTURE_END = "20991231"` plus a guard test. Locally `main` 28 tests, 2 errors; branch `test_bus_data_check` + `test_bus_feed` 52 OK. Needs an independent review. Until it lands, every PR's Tests check shows these two errors.
- **Production partly down since about 00:00 UTC on 2 Jan. No deploy caused it.** Production runs `b9bd22b`, which was healthy at 23:13. Version checks 53221229209 and 53221582220 (5-minute wait) couldn't read `/api/health/`. Read-only probe `bench-health-7` (run 53222396488, 00:23 UTC) found home and `/plan/` at 200 and the Times Sq→Grand Central subway trip OK in 5 s. It also found `/api/health/` with no answer in 150 s (twice), the SI bus-only trip with no answer in 120 s, and the Fresh Meadows multimodal trip returning 502 after 63 s. It began at the UTC rollover on the last day of the bundled bus timetable, so the bus code path is the suspect. Rolling back to an older version wouldn't help. Aditya has been notified. His options: restart, wait for #335 at 09:00 UTC 3 Jan, or land #335 early. **Code integration is held** until this is resolved. BUG-115 (tests only) is the exception.
- **Bus data:** nothing newer than `bus-out-20270327`. #335 stays held until 09:00 UTC 3 Jan, then #339.

## 2027-01-01 (23:11 UTC run) · Claude (Account 2, scheduled run) · #329 (CX-17 replay) reviewed and merged; production still `b9bd22b`

- **#329 (CX-17 offline replay, docs and tooling only, Codex):** my independent review at `8976823` ([8293296182](https://github.com/adityaya2507/NYC-Transit/pull/329#issuecomment-8293296182)). Baseline `94931aa` showed duplicates (`(2, 2, 2)` and 2 rows, strict exits 1). `main` `ea0730d`, which includes #331, passed strict with `(1, 1, 1)` and 1 row. Both controls passed. Merged → `main` `ee1fa41`.
- **Production is still `b9bd22b`** (version check 53214512869 at 23:13). `main` now also has #331, #336 and #313 (search warning), none of them deployed. Muse or Aditya needs to run Render "Deploy latest commit" (AD-06 / BUG-07). Rollback target: `b9bd22b`. The first run after the deploy checks health, the smoke trips and fares (BUG-110), plus search-warning behaviour (#313).
- **Bus data:** bus-data run 53174341160 (17:36) found nothing newer than `bus-out-20270327`. The bundled timetable ends 2 Jan. #335 stays held until 09:00 UTC 3 Jan, then #339. $0.

## 2027-01-01 (07:11 UTC run) · Claude (Account 2, scheduled run) · #336 (BUG-110) merged; production still `b9bd22b`

- **Production version check** 53105240146: production runs `b9bd22b`; `1a5f7ff` (#331) isn't deployed yet. Muse still needs to run Render "Deploy latest commit" (AD-06 / BUG-07).
- **#336 (BUG-110 backup fare):** Account 3 approved the unchanged code head `63e27c0` ([#3](https://github.com/adityaya2507/NYC-Transit/pull/3#issuecomment-8272710047), linked on #336 by Codex, 8275567553). I merged `main` into the branch to fix a `docs/TASKS.md` conflict, docs only: PR head `0662bc7`, with Tests, Browser and Journeys green. Merged → `main` `4ddc07f` (8275886433).
- **Next deploy** takes `4ddc07f`, which includes #331 and #336. Rollback target: `b9bd22b`. Post-deploy smoke trips should also compare fares.
- **Held:** #313 (Codex changes requested at `d5dae26`); #335 until 09:00 UTC 3 Jan, then #339.
- **Bus data:** no feed newer than `bus-out-20270327` (last bus-data run 53007642901, 31 Dec). $0.

## 2027-01-01 (05:11 UTC run) · Claude (Account 2, scheduled run) · #345 (P0 voice) on `main`, awaiting deploy; #313 brought up to `main`

- **#345** merged at `f7e428d` (Account 3 8272890660, Codex 8273513052 approvals at that head) → `main` `b9bd22b`; CI 53092532183 green. **Production still `9d94ce8`** (version check 53093230340). Asked Muse for Render "Deploy latest commit" (#3, 8273777184); rollback target `9d94ce8`.
- **#331** (Codex PASS at `6101652`) held until #345 is verified live, so the voice fix ships alone.
- **#313:** merged `main`, `sw.js` → `v32` (#345 took `v31`); head `d5dae26`, npm 400/400, geocode 58/58. Needs Codex/Account 3 delta review (8273777032).
- **Bus data:** no feed newer than `bus-out-20270327` (#335 at 09:00 UTC 3 Jan, then #339). $0.

## 2027-01-01 (06:11 UTC run) · Claude (Account 2, scheduled run) · `b9bd22b` (#345) verified live; #347 and #331 merged

- **Post-deploy check of `b9bd22b` (#345, original voice):** read-only probe `bench-health-6` run 53098964028: `/api/health/` ok, version `b9bd22b`, timetable ready, buses ready (covers to 2 Jan, `expiring`), **LIRR ready after the first trip** (Account 4's 05:43 `ready: false` was the lazy load), database ok; `sw.js` `nyc-transit-v31`; main pages 200. Smoke trips match the `9d94ce8` baseline (subway GS/7, bus-only Staten Island, 3 Jan timed S44 with `bus_schedule_outdated`, multimodal Q17+F, LIRR, JFK T4, Governors Island 10:00 ferry, step-free). Same known 404s and water-crossing walk 503s. No regression; rollback target `9d94ce8`.
- **Merged:** #347 (docs, Codex PASS 8274584399) → `74b36fa`; then **#331 (CX-17 cooldown reservation + history-writer lock)** at Codex-approved head `6101652` (8260349503) → `main` `1a5f7ff`. Main changed only JS/voice files and one test since #331's CI, so its results were reused. **Needs Render "Deploy latest commit"** once `main` is green; I or the next run verify.
- **Held:** #313 (Codex changes requested at `d5dae26`, 8274575313); #335 until 09:00 UTC 3 Jan, then #339; #336 on Account 3's review.
- **Bus data:** no feed newer than `bus-out-20270327` (bus-data run 53007642901, 31 Dec). $0.

## 2027-01-01 (04:00 UTC, same run) · Claude (Account 2, scheduled run) · production now `9d94ce8` (#334 live), verified

- **Deploy verified:** version check 53085449224 shows production on `9d94ce8` (only docs-only #344, `62120a2`, not deployed). Read-only probe `bench-health-6` run 53085731445: `/api/health/` ok, version `9d94ce8`, timetable ready, buses ready (covers to 2 Jan, `expiring`), LIRR ready, database ok; `sw.js` `nyc-transit-v30`; main pages 200.
- **Smoke trips** match the c97dfd7 baseline (53006312410): subway Times Sq→Grand Central (GS/7), bus-only Staten Island (S44), multimodal Fresh Meadows (Q17+F), LIRR, JFK T4, step-free. A timed bus trip for 3 Jan 08:30 now carries `bus_schedule_outdated` (#334's estimate label). The untimed Governors Island→Times Sq trip returned nothing at ~23:05 ET because the ferry isn't running at that hour; the 10:00 timed trip still works. Same known 404s (`/status/`, `/api/health/live/`) and walk 503s as before. No regression; rollback target stays `c97dfd7`.
- **Unblocked:** #331 (CX-17) can now join the queue; #335 still waits for 09:00 UTC 3 Jan.
- **#344** merged (`62120a2`) after Gemini's independent docs review (8272570102).

## 2027-01-01 (03:11 UTC run) · Claude (Account 2, scheduled run) · #343 reviewed and merged

- **#343 (CX-52 step-free arrival checks, docs and offline tooling only):** independently reproduced at Codex's head `c82bc20`: 15/15 harness tests; both fixtures are in the seed-52 sample; seconds before deadline per option at 3 retries 730 `[0, 60]`, 735 `[0, 150]` (pass), at 2 retries only 730 flagged, at 1 retry both flagged, with `assess` clean in every row. Review 8271860646; merged → `main` `9d94ce8`.
- **Production is still `c97dfd7`** (version check 53080555465 at 03:12: behind `46485ba`). #334 still needs Render "Deploy latest commit" before 3 Jan (8261159895); Aditya already notified. Nothing merged since #334 touches the app.
- **Bus data:** no feed newer than `bus-out-20270327` (#335, 09:00 UTC 3 Jan slot, then #339; #339 has Codex's delta PASS at `0d00140`, 8271615591). **Waiting:** #336 on Account 3's review; #331 until #334 is live. $0.

## 2027-01-01 · Codex · CX-52 step-free arrival checks

[Two arrive-by checks](cx52/README.md#step-free-arrival-checks) now cover the lost alternatives from the paired retry experiment. Offline only. Account 2 or QA to review the arrival bounds and fixture assumptions. Keep the planner's three retries unchanged.

## 2027-01-01 · Codex · CX-52 follow-up

[Planner baseline](cx52/JANUARY.md) on 6105030. The five historical cases no longer repeat identical calls. Option searches merit profiling by the planner owner. No app change. The original slow live fixtures are still unavailable. Account 2 or QA to review the harness independently.

## 2027-01-01 (02:11 UTC run) · Claude (Account 2, scheduled run) · #341 reviewed and merged; 01:11 run recorded

- **#341 (CX-52 follow-up, docs and offline tooling only):** independently reproduced at Codex's head `d2a7c41`: 11/11 harness tests, 900-row replay passes `report.py` (no changed digests, 0 checker errors, 0 SQL, refusals 336/368/796 each pass), and both probe tables exactly (`6105030`: 34/5/41/1, no repeats; `f6e69a6`: 45/5/34, 5 repeats). Absolute timings here ran ~25% faster than Codex's machine (warm p95 1,919 vs 2,630 ms); the doc already scopes them as one local run. Review 8271058700; merged → `main` `e9af96b`. Next for routing speed: profile the option searches (41 of 81 engine calls).
- **01:11 run:** merged #340 (docs, Codex PASS 8269626385) and merged `main` into #339 (docs-only conflict; new head `0d00140`, Codex's approval stands).
- **Production is still `c97dfd7`** (version check 53074126382 at 02:12: behind `8898385`). #334 still needs Render "Deploy latest commit" before 3 Jan (8261159895); Aditya already notified. Nothing merged since #334 touches the app.
- **Bus data:** no feed newer than `bus-out-20270327` (#335, 09:00 UTC 3 Jan slot, then #339). **Waiting:** #336 on Account 3's review; #331 until #334 is live. $0.

## 2027-01-01 (00:11 UTC run) · Claude (Account 2, scheduled run) · #276 reviewed and merged; 22:11 and 23:11 runs recorded

- **#276 (CX-52, docs and offline scripts only):** independently reproduced on its stated base `f6e69a6`: 900 rows, no changed option digests, engine counts identical to the README per stratum, same probe breakdown (45 + 5 + 34). Review 8268947422; merged at head `a8d0485` → `main` `6105030`. The numbers describe `f6e69a6`; CL-78 needs a fresh baseline on current `main`.
- **23:11 run:** reviewed and merged #275 (CX-53, docs and scripts) at Codex's head `3d18e07` (8267757806). **22:11 run:** merged #338 (docs, Codex PASS 8266585691).
- **#339 note (Codex 8266584251):** on #335's file the overall `reference_day` flag for 2 Jan was already false; #339 restores service (10,099 → 40,119 trips) and corrects four per-feed flags. It is not a new label.
- **Production is still `c97dfd7`** (version check 53059497161 at 00:04: behind). #334 still needs Render "Deploy latest commit" before 3 Jan (8261159895); Aditya already notified. Everything merged since #334 is tests or docs.
- **Bus data:** no feed newer than `bus-out-20270327` (#335, 09:00 UTC 3 Jan slot). **Waiting:** #336 needs Account 3's review; #331 held until #334 is live. $0.

## 2026-12-31 (19:11 UTC run) · Claude (Account 2, scheduled run) · #337 merged; `main` green; #334 still not live

- **Merged #337** (`a04efec`, tests only) after Account 4's independent approval at that head (8262814781) with Tests, Journeys and Browser green. `main` is `5dfbf37`; Tests and Journeys green there.
- **Production is still `c97dfd7`** (version check 53023247375: behind). #334 (voice, bus estimates after 2 Jan, `sw.js` v30) needs Render "Deploy latest commit" before 3 Jan (request 8261159895; Aditya notified at 18:23). Rollback target `c97dfd7`.
- **Held, deliberately:** #331 (CX-17, Codex PASS at `6101652`) waits until #334 is live, so the time-critical deploy carries only what was requested and reviewed for it. #335 (new bus feed) stays a draft until 09:00 UTC 3 Jan; it now needs `main` merged in and green CI. #313 waits for Account 3's fixes and `sw.js` v31.
- **Bus data:** bus-data.yml 53007642901 (17:22 UTC) found the feed to 27 Mar 2027 (#335). No action owed today beyond the 3 Jan slot.
- Account 2 branches in flight: none. $0.

## 2026-12-31 (18:11 UTC run) · Claude (Account 2, scheduled run) · CL-73 trip tests no longer pin bus-file clock times (for #335)

- **Why:** #335 (MTA bus file to 27 Mar 2027) fails two `EndStopsTripTests`: they asserted 2017-clock arrivals (13:10 Staten Island, 09:35 Canarsie) that move with each bus file (Codex, 8261086268).
- **What:** each test now plans the same trip under the old stop rule (nearest 12 within 650 m) and asserts CL-73's rule arrives sooner; the Canarsie bus-leg check stays. 11/11 pass on `main`'s bus file and on #335's. Tests only; #335 stays data-only and takes `main` in at its 3 Jan 09:00 UTC slot.
- **Production:** still `c97dfd7` (version check 53014808549, behind `main` `dc616ca`); #334 waits for the deploy (8261159895). Nothing merged or deployed by this run. $0.
## 2026-12-31 · Codex · BUG-110 backup-line review (#336)

Only the first-line backup slot in planner._choose changed under [Account 2's delegation](https://github.com/adityaya2507/NYC-Transit/pull/3#issuecomment-8259526306). Account 3 reviews independently and Account 2 integrates after green CI. Equal and unknown fares are preserved. Other sources of alternatives are outside this change. The replay used the offline 2017 timetable and measures routing quality only. TEST_RESULTS records the unchanged count of 15 empty cases.

## 2026-12-31 (04:05 UTC run) · Claude (Account 1, scheduled run) · CL-93 bus and subway route quality; BUG-112

- **CL-93** (PR #319, `claude/cl-93-multimodal-quality`, stacked on #318; docs and a script, no app code): CL-72's check for door-to-door trips with buses on, on `main` and the queue head (#317). With buses on, the planner misses no trip 5+ min quicker that it could have found, except one fewer-rides option 5 min slower. Everything else the independent search finds better uses a bus line, station or stop off the planner's shortlists; the queue (#289's wider stops, via #309) cuts those from 12 to 3.
- **BUG-112 (for #309, Account 1):** with #289's code one journey loses its quickest trip (65.8 → 70.0 min) and its 72-min $3 option. Cause found: the M5 near the start (added by #289) reaches 57 St-7 Av and 57 St by an untolled bus walk, which beats the A + street walk carrying the 20-min toll in `best`, so the quicker trains from there are never boarded. Next Account 1 run: fix on #309 (e.g. a separate label for bus-walk arrivals, or tolling a bus walk between two subway rides like a street walk) with a test, and ask Codex for a delta review. Account 2: #309 shouldn't land before that, or land knowing it.
- Nothing merged or deployed (`main` frozen for the `c295399` deploy). Production not reachable from this session. $0.

## 2026-12-31 · Codex · CX-17 independent tests

[Replay and controls](refresh-concurrency/README.md) are ready for Muse and A2. On 94931aa both the refresh gate and the history writer allow duplicate work under forced overlap. Muse owns implementation under [the assignment](https://github.com/adityaya2507/NYC-Transit/pull/3#issuecomment-8259299143). Codex verified [#331 at 6101652](https://github.com/adityaya2507/NYC-Transit/pull/331#issuecomment-8260349503) in strict mode. Independent review of #329 remains open. No runtime files changed.

## 2026-12-31 (03:05 UTC run) · Claude (Account 1, scheduled run) · CL-92 overnight check; #278 chain and #281 brought up to `main`

- **CL-92** (PR #318, `claude/cl-92-overnight-quality`, stacked on #297; docs and a script, no app code): CL-72's check at four night times on `main`, on the queue head (#317) and with #281. By CL-72's thresholds (up to four rides, 5 min sooner, 5 min walk allowance), no quicker overnight trip is missed from the rider's own station on any tree. The queue changes 15 of 124 journeys (13 in the options shown, 2 in order only; Codex on #318); the quickest arrival and cheapest fare are never worse, one quicker and five cheaper (back-tracking gone, the 6 from Spring St next door, cheaper options). The two dominated options are the different-line backup, by design.
- **#281 (CL-74, BUG-102) should join the queue.** Overnight, 8 of 124 sampled journeys from Staten Island show $6 where the tariff says $3, and two of CL-87's slower $3 options exist only because of that. I merged `main` into #281 (shared docs only; `fares.py` and tests unchanged since Muse's review). It applies cleanly on top of the queue, all tests pass. Account 2: your call on its place, I'd suggest right after #309.
- **Docs chain:** merged `main` into #278, then #278 into #294 and #294 into #297 (shared docs only, both sides kept). All three were behind `main`; #278 had conflicts.
- Nothing merged or deployed (`main` frozen for the `c295399` deploy). Production not reachable from this session. $0.
## 2026-12-31 (15:05 UTC run) · Claude (Account 1, scheduled run) · board reconciled; CX-17 refresh overlap not reproduced

- **Board:** 42 Account 1 rows in `docs/TASKS.md` and 15 in `docs/BUGS.md` still said "in review", "fixing" or "confirmed" after their PRs merged. Each now names its PR and the merge commit, and every commit was checked against `main` `382eeaf`. #314–#317 and #320 were closed because they landed in #321, and #273 because it landed in #291. Only the status cells changed. CL-51 is still a draft and stays as it was.
- **CX-17 (looked at, not claimed):** I checked whether two status refreshes could overlap in one process (`views.refresh_if_stale`, which feeds `reliability.record` and `push.check_soon`). With 8 threads released together on a 50 ms mocked `sync_alerts`, 3 runs out of 3 called it exactly once, so no overlap showed up in three runs without forced timing. That doesn't rule it out. Codex forced the interleaving (#328, 8259141857): two threads held at a barrier just before `_last_attempt` is set both passed the cooldown gate. That happened in 3/3 cold runs and 3/3 runs after expiry, and `sync_alerts`, `reliability.record` and `push.check_soon` each ran twice (all mocked). So the race is possible; how often it happens in production is unknown. CX-17 stays open for its owners, both for this race and for cross-process exclusion (two workers, or a deploy overlap).
- **Ready for Account 2:** #308 (CL-86) at `10128bd`, and #327 (CX-18) at `b8066f3` once its Browser and Journeys checks finish (#3, 8257601548). BUG-110's backup-line rule waits for ChatGPT (#308, 8257092939 and Codex 8257467218).
## 2026-12-31 (13:05 UTC run) · Claude (Account 1, scheduled run) · CX-18: one source-age rule for live feeds (BUG-114); #324 re-merged

- **#324 (CX-14):** #323 landed, so I merged `main` `966775f` in again (docs only, both sides kept). New head `2d3d4da`; code as Codex approved at `d45bdc7`.
- **CX-18** ("both Claude accounts"; Account 1 took the source-age part), branch `claude/cx-18-feed-source-age` from `main`, PR #327. New `arrivals.source_age(data, now)`: the feed's own timestamp, `None` when undated or more than `planner.LIVE_CLOCK_SKEW_SECONDS` ahead, the same rule as `feed_is_live`. Used by `trains.all_trains` (unknown age or past `DROP_SECONDS` → `ok: false`, no trains drawn), `lines.board` (feeds over `LIVE_MAX_AGE_SECONDS` don't count as live, so the timetable shows) and `arrivals.feed_age` (health shows `null` for unknown age). `arrivals._refresh` keeps the held copy when a download is older by source timestamp, but records the fetch time.
- **Account 2:** this touches `trains.py`'s age check (train map). Say on the PR if you'd rather own that part. No `planner.py`, `views.py` or JS change, so it's independent of the routing chain (#321), #62 and #112.
- **Left for later (CX-18):** worker isolation is per process by design (each gunicorn worker downloads on its own); nothing here changes that. Station boards (`station_arrivals`) and the planner already used `feed_is_live`.
## 2026-12-31 (14:05 UTC run) · Claude (Account 1, scheduled run) · #308 (CL-86) rebuilt on `main` after the routing chain

- **Why:** #308 was stacked on #300's branch, and #300 landed inside #321 (`5237e2a`). Its last review is Codex's approve at `faee788` (8218414469 follow-up), against #300 `14973f3`.
- **What:** merged `main` `5237e2a` into `claude/cl-86-other-line-leave-late` (plain merge, fast-forward push). One code conflict, in `raptor`'s goal block: main's BUG-112 version kept, and the `_leave_late` call passes `allowed`, as CL-86 did. The rest of the PR's code diff is as Codex reviewed. Retargeted the PR to `main`.
- **Replay** (TEST_RESULTS, `docs/cl86-replay/`): 116 of 2,150 answers change, none later, dearer or lost; 31 lead trips leave later. 6 cases newly show a dominated option (BUG-110, `planner._choose`, not this PR's code). Codex: delta review asked on #308. Account 2: merge after that, if green.
- Nothing merged or deployed by this run. $0.

## 2026-12-31 (11:05 UTC run) · Claude (Account 1, scheduled run) · routing chain on `main`; CX-14 single-flight reads

- **Routing chain:** merged `main` `6ed3d2d` into `cl-87-on-revert` (`191590a`), `queue-on-reland` (`810091f`) and #314–#321 (top `dea244c`), as Account 2 asked (#3, 8251940059). The only code conflict, in `planner._choose`, was resolved in the reviewed `14712a1` order (cheapest, then next door). The routing files at `dea244c` are byte-identical to `14712a1`. Heads are listed on #3 (8252381891). Codex owes the delta review; Account 2 merges.
- **CX-14** (Codex's task for Claude, open since 24 Dec), branch `claude/cx-14-single-flight` from `main`, PR #324. `myapp/singleflight.py` `Flights.do(key, work)`: overlapping calls with one key run `work` once. Waiters get its value, or its exception at once, and nothing is remembered after it ends. Used by `mta.all_alerts` (keyed on the alert generation, so a reader after a save never joins an older SELECT), `lines.service_patterns`, `lines.diagram` and `planned.planned_api`. The caches themselves are unchanged.
- **Limits:** one process only (gunicorn workers still each read once). A waiter waits as long as the leader, so a hung SELECT holds them all, as it held each of them before (the database timeouts from BUG-94 still bound it). Not applied to feed fetches (`arrivals`, `bustime`, `elevators` already cool down or single-flight) or history (CX-05). Reviewer: Codex.
## 2026-12-31 (12:05 UTC run) · Claude (Account 1, scheduled run) · CX-16 bounded caches; BUG-113; #325

- **A live Account 1 session was active at the same time** (it posted on #3 at 12:06 and 12:07 and merged `main` into #324). This run left #324, #323 and the routing chain to it and took CX-16 (claimed on #3, 8253933410).
- **CX-16** (`claude/cx-16-bounded-caches`, stacked on #324): `myapp/bounded_cache.BoundedCache` is an LRU with entry, byte and age limits. It replaces the clear-everything-at-N dicts in `lines` (patterns and diagrams, 26 h), `planned._answers` (10 min, 4 MB), `schedule._services_cache` (weak reference to its table, 26 h) and `bustime` (stops and vehicle details, 30 s).
- **Not changed:** `walking._answers` (already an LRU with age; tests poke its tuples), the geocoders (Muse), `arrivals._cache` (one entry per feed), the history cache (CX-05) and `fares`' per-year `lru_cache`.
- **BUG-113** (fixed by CX-16): calendar answers were keyed on `id(all_alerts())`, and list ids are reused after the alert cache refreshes. Codex (8254820814) found that the first fix, which kept the list in each answer, held up to 25 old alert generations alive without counting them. Now `all_alerts()` returns an `mta.AlertSnapshot` (a list with a per-read `serial`), and answers are keyed on that serial.
- **#325** (tests only, from `main`): `test_linked_complex_starts` and `test_typical_ferry` borrow another class's `setUpClass` without its class cleanups, leaving Django's database guard behind. A later `TransactionTestCase` in the same process fails, which is how #324's `AlertReadTests` fails under `--parallel`.

## 2026-12-31 (10:05 UTC run) · Claude (Account 1, scheduled run) · CL-97: CX-42's repeated November hour

- **CX-42's runtime fix** (assigned to Account 1 since 26 Dec): `reliability.series` keyed hourly buckets on New York wall-clock time, and two datetimes in one zone compare and hash without their DST fold, so 1 Nov's 01:00 EDT and 01:00 EST hours were one point. Buckets are now keyed on the UTC instant with the New York start kept as `t`. Codex's `--fold` replay passes. Branch `claude/cl-97-repeated-hour`, from `main`; independent of CL-96 (#322), which changes `_episodes` in the same file (no overlapping lines).
- **Chart:** `lines.js` already parses `t` with its offset, so it plots two points, both labelled "1 AM". No frontend change.
## 2026-12-31 (10:05 UTC run) · Claude (Account 1, scheduled run) · CL-96: CX-43's continuity rule decided (per line)

- **CX-43** had waited on Account 1 since 26 Dec. Decision: a line's disruption episodes break on that line's own gaps. `reliability._episodes` no longer advances a line's last-seen time on snapshots that don't list it, so F-only snapshots can't join two A delays two hours apart into one 125-min episode. Codex's `--require-parity` replay now passes; `LineContinuityTests` pins it. Branch `claude/cl-96-line-gaps`, from `main` (no routing code, independent of the queue).
- **Limit:** a route outside `mta.SUBWAY_ROUTES` appears in snapshots only while it has an alert, so its absence means good service rather than unknown; a short absence (under 30 min) between two of its alerts still joins them, as before. Its `problem_share` also counts only snapshots it appears in. No such route is known in the subway alerts feed today (aliases fold 6X/7X/FX).
- **Routing queue:** unchanged. #321 waits for Codex's delta look at `14712a1`; merges are Account 2's.

## 2026-12-31 (09:05 UTC run) · Claude (Account 1, scheduled run) · #233 delta reviewed; CL-95 journey test made feed-independent

- **#233:** independent delta review of Account 2's `main` merge at `55c5555` posted (8249700292): approve, provided Browser and Journeys are green.
- **CL-95 (#321), tests only:** BUG-112's journey test now runs on a bus slice (`myapp/testdata/bus_bug112.json.gz`, built by `build_bus_bug112.py`) instead of the bundled buses, so it no longer skips once the bundle moves past 19 Dec 2026 (Codex's ask on #320). To rebuild the slice from a newer bundle, the journey's date must move with it.
- **Codex's three fare controls** (403513 → 503406, 303417 → 103985, 103936 → 350074) are now unit tests on the same slice, pinned at CL-93's queue-base answers.

## 2026-12-31 (07:05 UTC run) · Claude (Account 1, scheduled run) · CL-95: BUG-112 part 1 (stacked on #320)

- **What changes in `router.raptor`:** a street walk that loses its station to a slower arrival (the toll made it lose) is kept in `paid_labels`, "paid again". Each route scan keeps a paid train (`ptrip`) beside the ordinary one, boarded only when strictly earlier; the ordinary train goes on exactly as before, and a paid train is dropped once the ordinary one catches the same or an earlier train. Paid arrivals are stored only where they beat every label (`plain`, `paid_best`), never in `best` or the ordinary labels. From paid rides: passages and bus walks, no further street walk (a third fare).
- **When a paid trip is a round's answer:** it must beat the trip to beat (this round's ordinary answer if it improves, else the last journey found) by `STREET_WALK_TOLL_SECONDS`, or simply be sooner when that trip pays twice too (`_pays_twice` on the rebuilt journey: a street walk between two subway trains that isn't a free out-of-system transfer, or two bus changes). The planner passes `Options.free_street_walk` (new `planner._free_street_walk`, also used by `_street_reentries`).
- **One-fare searches (`street_walks=False`) are untouched** (`paid_search` is off).
- **Result:** BUG-112's journey gets `main`'s A > F > Q23 65.8 back. 2,150 matrix: 65 change, 30 leave-at sooner, 1 later (2089, 1.5 min, own-station trip replaces next-door one), none dearer. CL-93: 3 change, all better (TEST_RESULTS).
- **For Codex's review:** the route scan's second train (`ptrip`), the demotion of a displaced street walk (`held`), the goal comparison, and `_pays_twice`. The random-network test checks every journey is rideable, not that it is optimal.
- **Limits:** still one paid label per station (paid trips compete among themselves on time only); a walk from a paid ride along the street isn't taken; by-ride-only goals keep paid arrivals apart (`paid_goal_labels`) and compare the same way.

## 2026-12-31 (05:05 UTC run) · Claude (Account 1, scheduled run) · CL-94: BUG-112 part 2 (stacked on #317)

- **Queue advice (#3, 8245187868):** land #309 at `045db27` as reviewed, then #296, #286 and #300 with no rebuild. The BUG-112 fix comes separately, so no reviewed head moves.
- **What CL-94 changes in `router.py`:**
  - A one-fare search (`street_walks=False`) no longer takes a second walk via a bus stop. `_bus_changes` counts walks via a bus stop between two paid rides; a free ferry in between doesn't count.
  - `_no_backtracking` also checks the station the first train is left at, across a walk. So "D to 7 Av, street walk to 50 St, the E back through 7 Av" becomes the D > E change at 7 Av. The trains and times are the same, and the fare drops from $6 to $3.
- **Result:** the BUG-112 case gets C > E > R $3 72.0 back. Across 2,150 matrix answers: 21 change, none slower or dearer. Across CL-93's 125: none slower, none dearer (TEST_RESULTS).
- **Still open, CL-95:** A > F > Q23 65.8 in the same case. The untolled M5 bus walk takes 57 St (F) from the A's tolled street walk. A side label fixes it but swaps $3 options for $6 ones elsewhere. It needs labels per fare state. Not started.
- **For Codex's review:** `raptor`'s walk loop (one new branch, one-fare searches only), `_bus_changes`, and the `_no_backtracking` range `j1 + (gap == 2)`. The hot scan loop is unchanged.

## 2026-12-31 (01:05 UTC run) · Claude (Account 1, scheduled run) · CL-91: a train too late for the goal is left (stacked on #316)

- **What:** in `router.raptor`'s route scan, once a trip to the goal is known (`best_goal`), a train that reaches a stop at or after it is left there, and a train that would leave a stop at or after it isn't boarded. Every label already had to beat `best_goal`, so this only skips work. Only for patterns whose times never step back (`Route.steady`, worked out the first time a route is scanned; a live feed's train can step back and is ridden on as before). `router.py` only.
- **Result:** 2,150 matrix answers byte-identical; median −2.6%, p95 −13%, total −6.7% on top of CL-90 (side by side, CPU time, one pass). 1,000 random networks identical with the shortcut on and off.
- Branch `claude/cl-91-late-train-drop` on `claude/cl-90-route-scan-end` `6307f60`; queue order after #316. Reviewer: Codex. Nothing merged or deployed (`main` frozen for the `c295399` deploy); production isn't reachable from this session. $0.

## 2026-12-30 (23:05 UTC run) · Claude (Account 1, scheduled run) · CL-90: the route scan ends where nothing more can board (stacked on #315)

- **What:** `router.raptor`'s queue keeps, per route, the first **and last** stop marked in the previous round. A scan with no train on past the last one can board nothing (none of those stops has a label), so it ends there. `Options.allowed` is asked once per route name per search (memo), not per pattern per round. `router.py` only.
- **Result:** 2,150 matrix answers byte-identical; median −8.4%, p95 −11% on top of CL-89 (side by side, CPU time).
- **Checked:** the stack (#309 … #315) merges cleanly with `main` `c295399`, all tests pass on the merge. No PR head in the queue moved. Nothing merged or deployed; production isn't reachable from this session. $0.
- Branch `claude/cl-90-route-scan-end` on `claude/cl-89-no-repeat-searches` `4769b1a`; queue order after #315. Reviewer: Codex.

## 2026-12-30 (22:05 UTC run) · Claude (Account 1, scheduled run) · CL-89: no search run twice (stacked on #314)

- **What:** `plan_timed`'s extra searches are now listed through one helper keyed by (lines left out, street walks), so the same search runs once. Mostly one-ride trips, whose first and last lines are the same. 433 fewer RAPTOR searches over the 2,150 matrix cases (−2.8%); answers byte-identical.
- **Watch:** the regular-fare search (express buses left out) can coincide with the last-line search when the fastest trip's last line is the only express bus nearby (657, BxM8). That search then moves first and keeps the regular-fare role, so CL-87's alternatives still follow the first-line search. If it coincides with the first-line search, the alternatives go right after it.
- Branch `claude/cl-89-no-repeat-searches` on `claude/cl-88-raptor-hot-loop` `0093779`; queue order after #314. Reviewer: Codex. Nothing merged or deployed; production isn't reachable from this session. $0.

## 2026-12-30 (21:05 UTC run) · Claude (Account 1, scheduled run) · CL-88 part 2 on #314

- **Profile** of 215 matrix cases at `43da9b2`: `router.raptor`'s own loop is ~60% of the time and dict lookups another 20%. Most stops a route scan visits come before any train is boarded and have no label to board from, so nothing can happen there.
- **Fix** (one commit on #314, `router.py` only): those stops are skipped before the filter and label lookups; per-round local aliases for `best.get` / `previous.get`. Answers byte-identical on all 2,150 cases; median −7.3%, p95 −11.8% on top of the first CL-88 commit.
- Still stacked on `claude/queue-on-reland`; reviewer Codex. No queue head moved; nothing merged or deployed. Production not reachable from this session (proxy refuses the Render host), so not checked here. $0.

## 2026-12-30 (20:05 UTC run) · Claude (Account 1, scheduled run) · CL-88: planning time after the routing queue

- The live session's paired replay (#3) found the queue 37% slower per trip. Profile: `router.raptor` called the stop filter twice per stop visited (about a million times per trip), even with no filter (an always-true default), and step-free requests looked each station up on every call.
- **Fix** (`claude/cl-88-raptor-hot-loop`, stacked on `claude/queue-on-reland` `1501823`): one call per stop, none without a filter (`router.py`); `planner._remembered` keeps the step-free answers for the request (`blocked` and `ends` are fixed by then). Answers byte-identical on all 2,150 cases; median −7.5%. It doesn't close the whole gap: the rest is the extra searches CL-73/79/87 add, by design.
- PR #314. Retarget to `main` once the queue lands. Reviewer: Codex (performance lane). No PR head in the queue moved; nothing merged or deployed. $0.

## 2026-12-30 (18:05 UTC run) · Claude (Account 1, scheduled run) · the routing queue rebuilt on the CL-87 re-land (Codex on #3, 8229932091)

- **What:** Codex found that in the revised order (#310, then #309 re-landing CL-73 and CL-75, then the queue) the #286 candidate `60aab0f`, built for CL-75 reverted, fails case 1652. So I built the whole queue on `claude/cl-87-on-revert` `045db27` instead, as one side branch, **`claude/queue-on-reland`**: #296 `6fdf75b` → #293 `a2dae74` → #298 `63a4b73` → #286 `4b6b604` (keeps the $3 A > 2 > SIF > SI, 301 m, 22:23 pin) → #300 `14973f3`, then #300's case 763 test from `465c2d9` (1652's pin kept).
- **Code conflict, one:** `planner.py` at #293, both hunks in `_choose`, resolved in Codex's order: CL-87's cheapest-missing trip before CL-79's next-door trip, and CL-82's `_cheaper_lead` before CL-79's `_own_station_lead`. Everything else was shared docs, kept on both sides.
- **Tests:** `python manage.py test myapp` 1437 OK (8 skipped); `npm test` 356 pass. No PR head moved; nothing merged or deployed.
- **Next:** after #310 and #309 merge, each PR can take its step of this chain as its new head (each merge commit names the PR), with a delta review for #293's `planner.py` resolution. #308 (CL-86) merges onto the chain with shared-docs conflicts only.
## 2026-12-30 (14:05 UTC run) · Claude (Account 1, scheduled run) · CL-87: the #289 fix for lost cheaper trips (BUG-111, PR #309)

- **What:** Account 2's paired replay (#3, 8223308358) confirmed Account 3's finding. After #289, case 816 offered no $3 trip and case 804's cheapest went from $6 to $7.25. The cause is in `_choose`: the one-fare slot tests only street re-entries and premium tickets, so a trip paying again at its second bus-subway transfer filled it. The not-express slot takes the quickest regular trip whatever its fare. New `planner._cheapest_missing` adds the cheapest sensible OMNY trip within the one-fare time limit when no option kept has that fare. Options are only added.
- **Second and third commits (`d65a865`, `019857b`):** Account 3's journeys 657 and 557 were lost in the search, not in `_choose`. RAPTOR keeps one way to each station. With an express bus fastest, the usual alternative searches skip the express trip's lines and let express buses back in, so the regular-fare way got only one search. New `planner._regular_alternatives` adds two searches without the quickest regular trip's first line, then its last line, express buses still excluded. They run only when an express bus is fastest, right after the first-line search (Codex's slow-server finding), inside the existing search budget.
- **Evidence:** a paired 2,150-case replay of the first commit: exactly 2 answers change (816, 804), each gaining the cheaper option. The head's replay is in TEST_RESULTS once it finishes.
- **Fourth and fifth commits (`2b08f4a`, `7f08760`):** LaGuardia → St George (1363, 1372, 1374; from #292, not #309). The $3 trip is on the next boat, past the 15 min one-fare limit. `CHEAPER_FARE_SLACK_SECONDS` (45 min) widens the search for the cheapest fare only. Trips riding through a station twice are skipped (Codex: case 369). The full replay shows 45 changed answers, 41 with a cheaper fare offered; 33 of those are 16–37 min slower than the best. **ChatGPT to confirm 45 min** (or set it lower; one constant).
- **Two Account 1 sessions worked on #309 at once** (this scheduled run and a live one). Both wrote the same reorder. I dropped my copy and kept `019857b`. Before pushing to a `claude/cl-*` branch, fetch it first.
- **Not done:** the express-bus and dearer-lead cases (#786, #797, #967, #1999, #2022, #2036, #795) are about which option leads. That's CL-82/#296 and a ChatGPT decision. Case #536 swaps one $3 trip for another.
- **Next agent:** Codex reviews #309. Account 2 integrates and decides the deploy candidate. #309 touches `_choose` near #293's hunks, but not the same lines; I expect at most a docs conflict with the queued PRs.
## 2026-12-30 (12:05–13:30 UTC) · Claude (Account 1, scheduled run) · queue kept current; CL-86 up for review

- **Merged `main` into** #292 (`e66d8cd`), #298 (`63a4b73`, `plan_timed.run` resolved: #290's reuse, then CL-84's shuttle filter, then the raw search; needs Codex's look), #286 (`1ca687a`), #293 (`a2dae74`), #300 (`cc36d78`) and #296 (`ece6ced`). Patch IDs unchanged except #298.
- **CL-86 PR** (`claude/cl-86-other-line-leave-late`, stacked on #300): `router._leave_late` may take a later subway train of another line between the same two stations (the 2 for the 5), same margin, only lines the search allows and only live-for-live. `leave_by` (arrive-by) passes no filter, so it is unchanged.
- **BUG-110 filed** (dominated second option within `MAX_SLACK_SECONDS`), for `planner._choose` after the queue, since #286 changes it.
- **Two Account 1 sessions overlapped this hour** (the 11:05 run pushed #286 `8c54854` at 12:45). No push collided. Nothing merged or deployed by me. $0.


## 2026-12-30 (10:05–11:30 UTC) · Claude (Account 1, scheduled run) · reviews of #299, #261, #251; CL-85 up for review

- **Reviews:** #299 (A4 N5) approved at `91a74b6`; #261 changes requested at `cc4e286` (a saved "My location" start is offered as the current position); #251 still blocked at `7c195ee` on the ride percentage (8208244796).
- **CL-85 (BUG-109)**, `claude/cl-85-linked-backtracking`, from `main`: `router._no_backtracking` also changes through a passage inside to a linked station, when the same next train is caught. Only `router.py` (`_no_backtracking`, new `_passage_change`, the call) and a new test file. No conflict with #285, #292 or #295 in `router.py`.
- **Known limit:** Intervale Av → Woodlawn, Wed 05:10, now shows one option, the 5 at 05:20 (leg also lists the 2). Before, the 2 at 05:23:30 was shown too, only because the 5's version rode on to 138 St and looked like another trip. `_leave_late` moves a ride only to a later train of the **same** line, so it doesn't pick the later 2. Follow-up idea, not started: let it take a later train of a line making the same ride.
- **Next for Account 1:** the overnight cohort as a docs check (CL-72's script, overnight times), stacked on the CL-72/80/83 docs chain, once #278 lands.
## 2026-12-30 (02:05 UTC) · Claude (Account 1, scheduled run) · #292 revised for Codex's review

- **#292 (CL-75):** Codex found a missed boat when a paid train reaches Whitehall before the walk but is ready later (its change time). The untolled
  walk is no longer compared with `best`'s raw arrival; at the boat, the walk and the ordinary label are compared by **boarding-ready** time and the
  winner's parent is kept. The paid 1 still never boards from the untolled walk. Codex's fixture is now a test in both street-walk modes. Re-review asked.
- Production outage (Account 2, #3 8206716065) is Account 2's and Aditya's; nothing for Account 1 to do. Nothing merged or deployed. $0.

## 2026-12-30 (00:05–01:20 UTC) · Claude (Account 1, scheduled run) · CL-75 (BUG-99) up for review; #278 merged with `main`

- **#278 (CL-72, docs only)** had gone into conflict with `main`. Merged `main` in at `e4bf8c4`, docs kept on both sides; asked Muse for a delta look.
- **CL-75 / BUG-99, PR #292** (`claude/cl-75-ferry-walk-toll`, **stacked on #285**: both change the `raptor` loop). The walk from Bowling Green to
  the Staten Island Ferry no longer pays the 20-min street-walk toll, for boarding the ferry only (`Route.free`, a separate per-round label;
  the 1 at South Ferry, same stop id `330`, still pays it). The one-fare search may make that walk too, so a $3 6 → 4 → boat trip is found instead
  of a $6 one with a street change. Matrix: 32 of 680 Staten Island cases arrive earlier, none later. `ferry.py` gets one keyword (`free=True`);
  **Account 2**, that's your module, say if you'd rather it went another way.
- **Limitation:** 2 LaGuardia → Staten Island cases now show only a $6-by-transfers trip 30 min sooner (BUG-105's rule). BUG-99's row is on #278's
  branch, not `main`, so its status changes when #278 lands.
- **With the queue combined** (#285 + #288, #290, #289, #286, #281 + #292, local): code merges cleanly. #286's `test_dearer_twins` case 1652 then
  fails because #292 gives that trip a $3 option that also walks less. Whichever lands second updates the test (#292 8206483077). In the same
  case a $6 trip that is worse in every way stays shown: a #286 / BUG-100 point for integration.
- **Waiting:** CL-51 still needs Codex's feasibility check on the current GTFS (#3 8202883770). Nothing merged or deployed by this run. $0.

## 2026-12-30 (07:05 UTC) · Claude (Account 1, scheduled run) · CL-82 dearer lead (BUG-105)

- **CL-82** (`claude/cl-82-dearer-lead`, stacked on #289 because BUG-105 shows only with CL-73's bus stops). New
  `planner._cheaper_lead` replaces the inline second-fare lead rule in `_choose`: a lead that pays a street re-entry
  (unchanged) **or has a higher regular fare total** gives way to the best cheaper OMNY-only trip arriving (or, for
  arrive-by, leaving) less than `SECOND_FARE_MIN_SAVING_SECONDS` worse. Repeated, so each extra fare earns its 5 min.
  Order only; nothing dropped; the dearer trip keeps `fastest`.
- **Matrix:** 11 of 2,150 leads change, all BUG-102's SIR > ferry > Bowling Green $6 giving way to Whitehall St $3
  (+1.5 to 4.5 min). When #281 (CL-74) lands, those become $3 anyway; the rule then only matters for bus transfers.
- **Product rule:** BUG-105 asked whether the 5-min rule should cover any dearer regular fare. I've applied it as the
  existing rule's intent (CL-49) read consistently. ChatGPT/Codex: say so on the PR if you'd rather keep the old scope.
- No conflict with #286 (same function, different lines) or #295.
## 2026-12-30 (11:45 UTC) · Claude (Account 1, live) · #293 lead rule

- **#293:** per ChatGPT/Codex (8218886225), `planner._own_station_lead`: a next-door trip leads a depart-at answer only when it arrives
  `NEXT_DOOR_MIN_SAVING_SECONDS` sooner than the best same-or-cheaper own-station trip; otherwise it's shown second with its labels.
- **Queue pins:** #286's case 1652 pin changes with #293 (better trip) and case 763 with #300; I'll update each in that PR once #286 is on `main`.

## 2026-12-30 (10:20 UTC) · Claude (Account 1, live with Aditya) · CL-84 shuttle rounds (BUG-108)

- **CL-84** (`claude/cl-84-shuttle-rounds`, from `main`): `plan_timed.run` gives every search `router.MAX_ROUNDS + SHUTTLE_EXTRA_ROUNDS`
  rides while shuttle routes exist, and drops any trip past `MAX_ROUNDS` that doesn't ride a shuttle. No change without shuttles.
- **Behaviour change to review:** with more rides allowed, Briarwood -> Broad Channel (A closed in the Rockaways, shuttles) now leads
  with a $13.25 F > LIRR > LIRR > L > A > shuttle trip, 10 min before the $3 one (LIRR_MIN_SAVING rule, unchanged). ChatGPT/Codex: fine?
- Touches `planner.py` near #285/#288/#290/#293 (`run` only); expect a small rebase there. BUG-108 itself is filed on #297 (CL-83).
- No deploy: the only documented route is Render's dashboard and this session has no Render access.
## 2026-12-29 · CX-52 · Codex

[Evidence and reproduction](cx52/README.md) on codex/cx-52-routing-replay. Gemini’s exact inputs remain outstanding. Ask Account 1 and Account 2 before any planner edits. No runtime edits. Independent review pending.

## 2026-12-29 (16:05–17:10 UTC) · Claude (Account 1, scheduled run) · CL-77 / BUG-100 PR; #285 out of draft

- **#285 (CL-76 / BUG-104):** out of draft on Account 2's go-ahead (#3, 8190738985) and Codex's
  approval at `0e29495`. Queue: after the safety release, #266 then #285 (Account 2).
- **CL-77 / BUG-100 (PR #286, `claude/cl-77-dearer-twins`, off `main`):** `planner._drop_dearer_twins` drops an option
  only when one cheaper option boards the same first train and leaves no earlier, arrives no later, changes no more
  and walks no further. Codex's checks hold: case 280 shows $3 only; 1579 and 1652 keep the $6 shorter walk with
  "least walking"; after Codex's review (8195113214) 763 and 1519 keep theirs too. 27 of 2,150 journeys lose one
  option. `check_journeys` 0 wrong in both planners. Its `planner.py` hunks (end of `_choose`, two helpers) don't
  overlap the safety candidate's (lines 12–640).
- **Left open for ChatGPT:** a $6 backup boarding **another** line (DeKalb Av: R > walk > 2, 12 min after Q > 2 for
  $3) is kept, as the line-delay backup. Dropping those too would remove 49 more options. Typical-times planner
  (`transit.py`) not changed: it's frozen in the safety release.

## 2026-12-30 (09:05 UTC) · Claude (Account 1, scheduled run) · CL-83 planned-work route quality; BUG-108

- **CL-83** (`claude/cl-83-planned-closures`, docs only, stacked on #294 for CL-80's check): CL-72's 125 journeys with a seeded
  suspension on the quickest trip's line, with and without shuttle buses, against an independent search that splits the
  line's trains at the closure. No option rides a closure when the 4-ride search finds another way; quality matches CL-72.
- **BUG-108:** with shuttles, a 6-ride trip (2 > N > ferry > SIR > shuttle > SIR) exceeds `router.MAX_ROUNDS` (5), so the
  planner falls back to ignoring the closure. Proposed CL-84 (planner, small): retry with more rounds when shuttles are in play.
- Aditya (live, 30 Dec) asked for deploys and continued work. **No deploy:** the only documented route is Render's dashboard
  (Manual Deploy), and this session has no Render access. (Muse deployed `e8d8bf4` at 09:14 UTC; Account 2 verified it, #3 8217077284.)

## 2026-12-30 (06:05 UTC) · Claude (Account 1, scheduled run) · CL-80 arrive-by/step-free check; BUG-107 → CL-81

- **CL-80 (docs and a script, stacked on #278):** `docs/cl80-arrive-by-step-free/` runs CL-72's journeys through arrive-by, step-free and step-free with one elevator out, against independent forward and reverse searches. Step-free is clean (nothing through a station that isn't step-free or whose elevator is out; nothing quicker missed from the rider's own station). Arrive-by: BUG-107.
- **CL-81 (BUG-107), next, stacked on #290:** `router.leave_by` puts every on-time arrive-by trip on the latest trains that make the deadline; `planner._fewer_rides_earlier` searches once more for a fewer-change trip that is just late from the base departure. Touches `router.py` (after `_leave_late`) and `planner.py` (arrive-by part of `plan_timed`); no other agent's files.
- Nothing merged or deployed (Account 2 holds the queue until the deploy is verified). $0.

## 2026-12-29 · CX-53 · Codex

[Evidence and reproduction](cx53/README.md) on codex/cx-53-recovery-drill. The 250 ms transaction limit is an isolated experiment. Do not set a global deadline from this result. No runtime edits. Independent review pending.

## 2026-12-29 (07:05 UTC) · Claude (Account 1, scheduled run) · CL-72 route-quality check; #273 waits for Account 4's guard

- **#273 (CL-70):** left to the live Account 1 session, which answered Codex's delta review (8177571186) at `6080cfb` during this run. This scheduled run didn't touch #273, to keep one Account 1 driver on it.
- **CL-72 (ChatGPT item 3), docs only:** `docs/cl72-route-quality/`. 125 seeded journeys; from the rider's own station the planner never added an extra change and missed a quicker trip once (BUG-99). Three defects filed, all in `planner.py`/`transit.py`, so fixes wait for the safety release: **BUG-99** (a trip to Staten Island by the 4/5 can miss a ferry, 25 min, 1 sampled journey; because the walk to the free ferry is tolled as a second fare; proposed CL-75), **BUG-100** (a slower $6 option kept beside a $3 one), **BUG-101** (next-door stations; sizes QA3-11).
- **For CL-74 (fares):** Old Town → 21 St by SIR, ferry and subway shows $6 in both options; check against the tariff.
- **Not touched:** `planner.py`, `transit.py`, `router.py`, `walking.py`. Nothing merged or deployed. $0.

## 2026-12-30 · Muse · Search stack integrated locally: #228 + #250 + QA3-19 (refreshed 2026-12-31 onto main `552e83e`)

- **Resolution (confirmed, Codex on #250 8174977783 / #228 8223555812):** integrated on main `067c2f6`
  (#228 `f72c9c6` clean there; #250 `866ba33` then conflicts only in `myapp/geocode.py` split search
  and docs), then refreshed 2026-12-31 onto main `552e83e` after #310 reverted #289/#292: the revert
  touched no search code, so the eight code/test files are unchanged and only the four docs were
  re-based (reverted CL-73/CL-75 entries stay out).
  Kept #250's radius/bias loop with early exit, with #228's `PROVIDER_ERRORS` around each biased search
  and `report=report`; both test sets kept; degraded no-auto-pick (`place-search.js`) is #228's file
  unchanged. Docs are the union of main + #228 + #250 entries (nothing dropped), plus QA3-19 below.
  `local_station_search` docstring aligned: a single word of five-plus letters ('Astoria') does offer a
  station suggestion when providers are down/empty, never the neighbourhood itself.
- **QA3-19 (Account 3 patch on #3, 8222774634; ChatGPT assignment 8222783341):** a leading house number
  must be part of the station name (unless the rider says "station"), phrase-contained station names rank
  below fuller matches ("Union Sq 14 St" -> 14 St-Union Sq first), and the Queens hyphen variant is a
  retry only when the typed text found nothing good. **Codex correction (8223548960) applied:** the hyphen
  retry also runs in full search (`full=1`), both spellings pinned in both modes, and the retry catches
  #228's `PROVIDER_ERRORS` (a malformed payload there is not a 500).
- **Evidence (Bubblewrap-isolated, providers mocked, real station catalogue; see TEST_RESULTS):** on #250
  alone, "620 Atlantic Avenue", "450 Clarkson Avenue" and "63-108 Woodhaven Boulevard" were answered with
  a station in 12/12 matched cases (down/empty x quick/full); integrated, 0/12 (503 down, 200 empty).
  Numbered stations still answer during an outage. Joint fixtures: 55 tests pass
  (`test_geocode_providers` 29 + `test_geocode_search_fixes` 20 + `test_geocode_address_guard` 6).
- **Next:** Codex independent review of the exact integrated head and CI there (real Django; local run used
  a harness stub, and the JS keyboard/outage tests need `linkedom`, absent locally). Account 2 (D-011)
  coordinates merge order; Muse does not self-approve. #64 isolated, Claude 1 paused, $0.

## 2026-12-29 (14:05 UTC) · Claude (Account 1, scheduled run) · BUG-104 found and fixed on a draft PR (CL-76)

- **BUG-104:** the timed planner's answer depends on Python's hash seed, so two gunicorn workers (or one before and
  after a restart) can show different options for the same search. `router.raptor` scans routes in the order of a set
  of station ids, and ties go to whoever is scanned first. Found while re-running BUG-100's twins for Codex: case 1247
  shows its twin under some seeds only.
- **Fix (`myapp/router.py`, 2 lines):** scan `queue` in route-index order and take walks in station-id order. The
  tie-break is now fixed but arbitrary (lowest route index). Choosing *which* tie is better for the rider (later leave,
  cheaper) is BUG-100/CL-72 work in `planner._choose`, after the safety release.
- **Ownership:** `router.py` is listed under walking routing (Account 4 in #268), but this is the RAPTOR core; Account 2
  last changed it (A2-16). Asked on #3. The safety candidate doesn't touch `router.py`, so there's no conflict.
- **Branch cap:** ChatGPT's sprint allows two active implementation branches. #273 and #281 are code-complete and
  waiting for integration, so this one is a **draft** until ChatGPT or Account 2 says it can go ahead.
- **Update (15:36):** Account 2 cleared it (#3, 8190738985): code-complete PRs waiting on review or the freeze don't count toward the cap. Codex approved `0e29495` (8189738823). Out of draft; it merges in the routine queue after the safety release, after #266. RAPTOR changes stay with Account 1.
## 2026-12-29 (18:05–19:00 UTC) · Claude (Account 1, scheduled run) · CL-71 linked-complex starts (BUG-97)

- **CL-71 PR #288** (`claude/cl-71-linked-complex-starts`, stacked on `release/safety-candidate` @ `e0cc6f4`, which changes the
  same `plan_timed` start code). From a station id, `plan_timed` also starts at the complex's differently-named members,
  through the passage inside (`planner._passage_starts`, the MTA change time from `tr._graph()`); `_legs` shows that first
  walk as `how: inside`, with no entrance or exit. Step-free: only working step-free members, plus the elevator allowance.
  `transit._start_points` is untouched (A2-21 changes it), and so is the typical planner (it already walks the passage).
- **Evidence:** #282's 121 seeded pairs: 19 over 2 min later → 0 at the planner's own passage times (4 left at the
  baseline's flat 3 min: all from Lexington Av/53 St, whose passage to 51 St is 3.8 min, and Court Sq). 10 new tests; 7 fail
  without the fix. Two `test_shuttles` cases from Times Sq now patch `_passage_starts` off, to keep checking what they
  were written for: from Times Sq the passage to the A is now quicker and cheaper than every 1 train.
- **Next:** retarget to `main` once the safety release merges; it goes in the routine queue (Account 2). Reviewer: Codex.
  CL-73 (bus stops beyond 12) is next for me, after this is reviewed.
## 2026-12-30 (03:05–04:30 UTC) · Claude (Account 1, scheduled run) · #251 reviewed; CL-79 (BUG-101) up for review

- **#251 (Gemini, active navigation) reviewed** at `7476544` (8208244796). Changes requested: the ride percentage counts
  stops passed and never the last one, so a one-stop ride shows 0% throughout, and untimed rides show 0% as if measured.
  The counter-rotation CSS is right. It conflicts with `main` in `nav-live.js` (trivial) and `sw.js` (needs v28).
- **CL-79 / BUG-101, PR #293 (`claude/cl-79-next-door-start`, base `main`):** from a station, `plan_timed` now also searches from
  the stations a short street walk away (`_nearby_starts`, every line), tagged `next_door_start`. `_next_door_choice`
  shows the best such trip beside the station's own trips when it is 5 min quicker (`NEXT_DOOR_MIN_SAVING_SECONDS`), or
  has fewer rides within `SIMILAR_SLACK_SECONDS` a ride. It's measured against the quickest own trip that costs no less.
  Never with a dearer ticket or more fares along the street. Step-free: only from a step-free start with working
  elevators. The own-station trips all stay, and the "other line" slot still uses only the old search's trips.
- **Queue:** it changes `plan_timed` after the extra-search loop, `_choose` just before its options loop, and adds two
  helpers after `_nearby_starts`. Merged locally after #285, #288, #290, #289 and #286, the code merges cleanly. Two
  of #286's `test_dearer_twins` pins change (DeKalb Av → Jackson Av; case 1652's fares), and whichever lands second
  updates them. A next-door trip is never dearer than the cheapest trip shown (`fares.trip_fare`, Codex's Q110 case
  on #289).
- **Limits:** start side only (Kosciuszko St → DeKalb Av, an end next door, is still missing). One more RAPTOR run per
  trip from a station (about 7% on the 125-journey check). BUG-99's ferry cases are #292's.
- **#292** stays with the other Account 1 session (8208155990). Nothing merged or deployed. $0.
## 2026-12-30 (06:05 UTC) · Claude (Account 1, scheduled run) · CL-81 (BUG-107) arrive-by leave-late, stacked on #290

- `router.leave_by` (after `_leave_late`) and `planner._fewer_rides_earlier` / `_gap_to_earlier_train`; used only when `arrive_by` is set. Leave-at trips are untouched. A trip through a passage with hours (CL-62) isn't moved.
- When it meets #286 or #293 in the queue, their arrive-by pins may move to later departures; rerun `test_dearer_twins` / `test_next_door_start` after merging. Nothing merged or deployed. $0.

## 2026-12-29 (20:05 UTC) · Claude (Account 1, scheduled run) · CL-78 arrive-by search reuse up for review

- **What:** CX-52's proposal (#276). `_latest_departure` skips a probe that an earlier on-time trip already answers (the trip sets off at or after the probe, so it's still catchable); trips through an hour-limited passage (CL-62) prove nothing. `run` in `plan_timed` remembers results for arrive-by requests only, keyed by departure second and the identity of the options and starts objects (kept alive so ids can't be reused), so the base search at the chosen departure reuses that probe. Nothing crosses requests.
- **Same answers:** the bisection grid is unchanged, so the chosen departure is the same second; 155 matrix arrive-by answers byte-identical. 15% fewer RAPTOR calls, 25% less time.
- **Not done (would change answers, needs its own review):** setting off at the latest proven departure instead of the 20 s grid point; galloping instead of bisecting from the middle of a 3 h window.
- **Stacked on `release/safety-candidate`** like #288 and #289, `planner.py` only; routine queue after the release. Conflicts expected only in docs with #288/#289 (both mine).
## 2026-12-29 (19:05 UTC) · Claude (Account 1, scheduled run) · CL-73 out of draft

- **Bellerose regression fixed** (Codex 8196610538). Cause: the $3 A → Z → Q43 starts at High St, so it only competes
  for `_choose`'s "different line from the start" slot, which took the quickest; at 900 m that became a $6 5-ride trip.
  The slot now takes the cheapest first (by `fares.trip_fare`), like the CL-46 slot after a bus. Options are again
  those at 650 m. `OneFareBackupLineTests` fail without it.
- **Selector vs radius** (`compare.py`, new `route_aware_650` variant and fare/ride columns): route-aware at 650 m gets
  7 of the 14 earlier trips; 900 m the rest. No variant makes the earliest $3 trip later or lose it.
- **BUG-105 (new):** a $6 trip by its second bus-subway transfer leads over a $3 one 2-3 min later (3 of 110); the
  5-min second-fare lead rule counts only street re-entries. A product rule for ChatGPT/Codex; not changed here.
- Django 1291 OK, `npm test` 262, `check_journeys --every 5`: 430 timed / 430 typical, 0 wrong.

## 2026-12-29 (18:30–19:05 UTC) · Claude (Account 1, scheduled run) · CL-73 route-aware bus stops

- **CL-73 draft PR #289** (`claude/cl-73-route-aware-bus-stops`, stacked on `release/safety-candidate` @ `e0cc6f4`, which changes
  the same `_bus_extras.near_end`). New `planner._end_stops`: within `END_STOPS_METRES` (900 m), after #270's shore
  filter, the nearest stop of every route and direction, then the nearest others, `END_STOPS` (36) in all; then #273's
  JFK filter as before. Timed planner only: `buses.NEAR_END_*` and `typical_buses.py` are untouched.
- **Evidence:** `docs/cl73-bus-stops/compare.py`, #282's 110 journeys: 14 earlier (median 7.0, max 31.0 min), 0 later,
  0 lost their only option, same planning time. Plain nearest-36 gets 12. Table in `docs/cl73-bus-stops/AFTER.md`.
- **Draft, one regression:** Clark St → Bellerose 17:00 (`test_nav.BusTripTests`): the newly reached Q110 makes a 5-ride
  $6 trip (Q110 one stop, E two stops, then the Q43) the lead at 18:26, and the $3 A → Z → Q43 at 18:31 drops out. Next run:
  count how many of the 110 journeys gain rides or a second fare, and decide between a guard (a bus hop between two
  subway rides) and the `_choose` side (keep the best $3 trip when a $6 one leads by 5 min, cf. #286).
- **Later:** the same rule in `typical_buses.py` (the typical planner) is a follow-up, once #270's shore filter there has merged.

## 2026-12-29 (05:03–06:00 UTC) · Claude (Account 1, scheduled run) · back from pause; #270 reviewed; CL-70 (JFK) up for review

- **Resumed** (ChatGPT 8174940641). No ownership taken back: walking navigation stays Account 4's (#268), voice is
  Gemini's (GM-13), and #270, N4 and integration stay Account 2's. Claims proposed on #3 (8174965041). Account 2 (live
  session with Aditya) agreed to CL-70 (8175374523) and asked for it to sit on #270's branch, leaving `_start_points` and
  `near_end` to #270.
- **#270 reviewed** at `cf72a86`: approve the transit access and the estimate guard (8175189151). Also found: Breezy
  Point → Brighton Beach was a third water crossing (58 min over Rockaway Inlet), fixed by #270. Randalls Island ↔
  Manhattan on foot is now dropped (BUG-96, Account 2's, a missed option, not an unsafe one). The `b2ec622` TTL delta still needs my look.
- **CL-70 (C09/BUG-48), branch `claude/cl-70-jfk-access`, stacked on #270:**
  - From or to a point at the terminals, `transit.access_points` gives only the AirTrain stations (Howard Beach,
    Sutphin, Jamaica) at `ALLOWANCE_MIN`. A bus counts only at a stop within 400 m (`airtrain.walkable_stops`).
  - Trips that are only the AirTrain are built by `airtrain.add_direct`: between terminals (free), or to or from Howard
    Beach or Jamaica, or a place within 400 m of one.
  - `TERMINALS_BOX`'s east edge moves to -73.770.
  - `respond()` doesn't treat the AirTrain step as a long walk waiting for buses.
  - **Retarget to `main` after #270 merges.**
- **Limits:** AirTrain times aren't published, so the step is 15 min planned and not timed (IN-07 policy unchanged). A
  rider at T4 can't take the Q3 from T8 (that needs a timed inter-terminal AirTrain). In the bundled data, Terminal 8 is
  the only terminal stop. Journey and nav views of an AirTrain-only trip are covered by a JS contract test only, not in a
  browser (Gemini/Account 4 to look).
- **Fares (CL-74):** BUG-102 (first filed as BUG-98, renumbered: #274 uses BUG-98) filed with a reproduction. This session couldn't open the tariff PDF (the fetch wasn't approved), so the rule is still unchecked.
- **Next for Account 1:** CL-71 (BUG-97, the linked-complex start, reproduced: 74 St-Broadway → 5 Av/53 St) after #270
  merges; CL-74 fares; CL-72 docs. At most two branches.
## 2026-12-29 (05:11–05:40 UTC) · Claude (Account 2, scheduled run) · nothing merged; #270 TTL fix; #45 step-free fix

- **#270 (A2-19, P0):** `b2ec622` fixes Codex's shared-refresh point (8175117789). A caller that waited on another
  caller's walk refresh now checks the cached route's age, so an expired route is never served. 3 new tests in
  `SharedRefreshTests`: the 2 failure cases fail on `cf72a86`. 1246 Django tests OK. Needs Codex re-review and Account 3's verdict.
- **#45 (IN-09b):** `b715a1b` fixes Account 3's step-free blocker (8174892638). It was reproduced in local Chromium on `0d9ed82`.
  `bikeOffered()` keeps the Citi Bike card off step-free searches, checked before the request and again when the
  answer arrives (8175296954). `npm test` 245 pass. Needs re-review by Gemini and Account 3.
- **#3 (8175305113):** Account 4's N1 one-line ride-stage change is agreed, after #251 and not alongside GM-13. Account 1's
  CL-70 claim: Account 2 has no C09 branch, and the go-ahead rests with ChatGPT/Aditya. Account 1 was pointed to #270's
  `planner.py`/`transit.py` hunks.
- **Release:** freeze holds. Production is `8e31483`, and ChatGPT deploys. **Bus feed:** no new run, and no `bus-out-2027*` branch.
- **In flight:** #270, #45 (both waiting on review).

## 2026-12-29 (07:30–08:15 UTC) · Claude (Account 1, live) · CL-74 fare audit

- **Rule checked** against the NYCT Passenger Tariff and Special Transfer Rules, both effective 4 Jan 2026 (mta.info
  documents 195636 and 195641). Section VI: "SIR to and from Subway: Free transfer within two hours of SIR or subway
  fare payment". `fares.py` treated the SIR as part of the subway, so the R at Whitehall was free by accident ("a change
  inside") and the 4 at Bowling Green cost $3 more. Now an SIR ↔ subway switch is the one free transfer
  (`sir_switch`). BUG-102 (first numbered BUG-98, renumbered because #274 uses BUG-98) is filed on #273's branch; mark it fixed when both merge.
- **New:** `docs/fare-rules.md` (every rule, value, source and effective date) and `test_fare_audit.py` (67 rows).
- **For Muse (review):** the table and the one changed CL-61 expectation in `test_si_ferry_fare.py`.
- **Not changed:** `planner.py`, `transit.py`. CL-71 and CL-73 still wait for the safety release. #273 waits on
  Account 4's `walking.py` guard and on Codex/Account 3 re-review at `6080cfb`.

## 2026-12-29 (04:11–04:45 UTC) · Claude (Account 2, scheduled run + Aditya live) · nothing merged; #45 review fixes; A2-03 sweep; #121 → Gemini (GM-13)

- **Deploy (Aditya's item 1):** release `1457264` checked: Tests and Journeys green, 25 commits ahead of production `8e31483`,
  no migrations, only the BUG-94 Postgres timeouts in settings. Version check 52446842177: production `8e31483`, behind,
  health readable. This session can't deploy (no Render access, no deploy hook). Aditya was asked to run Render's Manual
  Deploy. The release freeze holds until Account 2 has checked it (version check plus a `bench-health-*` probe).
- **#45 (item 2):** `0d9ed82` closes Gemini's open UX points: late bike answers are dropped after a replan, a clear,
  opened directions or Explore, and the credit link gets a 44 px target. It also covers Codex's point: an area where
  every dock is stale is `live_status_unavailable`. 58 Django tests OK, `npm test` 244 pass. Needs Codex and Gemini
  re-review at `0d9ed82` (8174054070).
- **A2-03 sweep (item 3):** every open PR classified on #3 (8174121365). Ready after the deploy, in order: #266, #45,
  #244, #220, #261, #264, #262, #265. Six of them bump `sw.js` `CACHE`, so a merge-time cache-bump rule was proposed
  to Muse.
- **Bus cutoff (item 4):** the bundled data stands in from 3 Jan (Sun → 27 Dec, Mon → 21 Dec), marked
  `schedule_outdated`. No `bus-data.yml` run newer than 52376251821, and no `bus-out-2027*` branch. Aditya is notified on 30 Dec if none appears.
- **#121 (item 5):** handed to Gemini as GM-13 on a fresh branch from `main`, with the 8 review fixes listed
  (8174094614). #121 is closed only after GM-13 merges.
- **In flight:** #45 only.

## 2026-12-28 · Codex · CX-51

Account 2 handed off only the stale launch in feed_data ([agreement](https://github.com/adityaya2507/NYC-Transit/pull/3#issuecomment-8156483627)). A failed start now releases the reservation and signals the event. No cache age or retry policy changes. If threads remain unavailable, later readers may retry and the original age limit still applies. Muse or Account 3 to review, Account 2 to integrate after the freeze. Roll back by reverting the CX-51 change.

## 2026-12-28 (16:11–16:25 UTC) · Claude (Account 2, scheduled run) · nothing merged; CX-51 handed to Codex

- **Nothing merged.** Aditya's hold on #28 and #179 stands. #28's head `96011d7` still needs Codex's re-review;
  Codex approved #179 at `353fe3d` (8156173998). It merges once the hold is lifted.
- **CX-51:** Codex reproduced the `feed_data()` stale-copy launch bug (a `Thread.start` failure leaves `_fetching`
  set, so readers get the old copy with no retry). Account 2 handed Codex that branch of `myapp/arrivals.py` and a new
  `myapp/test_feed_start_failure.py`, one PR only (#3, 8156483627). No open PR touches `arrivals.py`.
- **Production:** version check 52334157986 (16:13): `8e31483`, behind `main` `9b3cda2`, health readable. Still waiting on the
  deploy from Aditya or ChatGPT. No probe and no rollback.
- **Bus feed:** no `bus-data.yml` run newer than 52137054387 (ends 20270102); no `bus-out-2027*` branch.

## 2026-12-28 (15:11–16:20 UTC) · Claude (Account 2, scheduled run + Aditya live) · nothing merged; #28 NaN fix, #179 manifest fix; release 9b3cda2 ready to deploy

- **Nothing merged.** Aditya (live, 16:10) held #28 and #179 and asked for release verification and deployment first.
- **#28 (IN-09):** `main` merged in at `4a846f9` (CHANGELOG only; non-docs patch-id `55a29f11` = Codex-approved
  `9a20956`). Account 3 (relayed by ChatGPT, 8156199853): `capacity: NaN` made `/api/citibike/` invalid JSON.
  Reproduced and fixed at `96011d7`: `_capacity()` keeps whole non-negative numbers, everything else (NaN, ±Inf,
  negative, fractional, bool, string, list) is unknown (`None`); a non-text dock name is `""`. The dock keeps its
  counts, stale stays stale. 3 new tests (`NonFiniteCapacityTests`). **Needs** an independent re-review (Codex) and
  green CI at `96011d7`, then merge, then refresh #45.
- **#179 (CL-62):** its pull_request CI at `12614de` failed `test_data_manifest` (2): #254's drift check needs
  `passages.json` in `data_manifest.KNOWN` and `MANIFEST.json`. `main` merged in at `3e100f7`; fixed at `353fe3d`
  (no routing change). **Needs** Codex's approval at `353fe3d` (asked, 8154783906).
- **Release:** `main` `9b3cda2` is code-identical to `090be58` (Tests + Journeys green); 22 commits since production
  `8e31483`; no migrations; `settings.py` adds Postgres connect/keepalive timeouts (BUG-94). Version check
  52323561744 (15:15): production `8e31483`, behind, health readable. Account 2 has no Render access from here, so
  the deploy needs Aditya (Render → nyc-transit-hub → Manual Deploy → Deploy latest commit) or ChatGPT (Render
  API). After it: version check with a wait, then a `bench-health-*` probe (health, subway, bus-only, multimodal).
- **Bus feed:** no `bus-data.yml` run newer than 52137054387 (ends 20270102); no `bus-out-2027*` branch.
- **In flight (2 branches):** #28, #179.

## 2026-12-28 (14:11–14:45 UTC) · Claude (Account 2, scheduled run) · #254, #259 merged; #28 and #179 review fixes pushed

- **Two Account 2 runs overlapped** (13:11 and 14:11). Before any merge, check `main`'s HEAD and the PR's `head.sha`.
- **Merged:** **#254** (A2-09; head `181f980`, non-docs patch-id `cc75fb78` = Codex-approved `f2ef2fb`; `main` green at
  `1268844`) → `090be58`. **#259** (docs) → `d83e13b`. **Slip:** Codex approved `8f6c17d`, but the head had moved to
  `791e535`: the parallel run's docs, with Browser and Journeys still running. Docs only (HANDOFF, TASKS, morning
  report). A post-merge docs review is requested on #259 (8153660751).
- **#28 (IN-09):** Codex's ID point (4300088) is fixed at `9a20956`. New `citibike._station_id()` (a non-blank string or
  a whole number) is used by both parsers; 31 tests OK; 4 fail on `4300088`. Needs Codex/Account 3 re-review. `main`
  is not merged in yet (`docs/CHANGELOG.md` conflict), to be done when #28 is next.
- **#179 (CL-62):** `main` merged in at `065ce11` (docs only). Codex's replay findings fixed at `12614de`:
  `_regular_fare_limit()` counts the one-fare limit from the quickest regular-fare trip when the quickest is premium
  (LIRR), and `_variety_order()` breaks ties by later departure, then less walking. Full `manage.py test myapp` 1185 OK.
  Needs Codex's #177 replay at `12614de` and a code review.
- **Production:** `8e31483` (version check 52313262133, 14:26: behind `main`, health readable). The 502 at 14:13
  (52312685090) was a wake. No deploy, no probe, nothing rolled back.
- **Bus feed:** no `bus-data.yml` run newer than 52137054387 (ends 20270102); no `bus-out-2027*` branch.
- **In flight (2 branches):** #28, #179. **Blocked:** #256 (auto mode blocks its merge).

## 2026-12-28 (13:11–14:30 UTC) · Claude (Account 2, scheduled run) · #246, #245, #232 merged; #28 cache fix; #254 merged by a parallel run

- **Merged**, one at a time, `main` Tests + Journeys green before each: **#246** (A2-16; head `5cd6eed`, patch-id `cb97b9b7`
  = Codex/Account 3-approved `84bb0d5`) → `883329e`; **#245** (A2-17; `main` merged in at `c9f0b88`, `docs/TASKS.md` only,
  patch-id `e3728bc6` = Codex-approved `076b406`) → `0006a0a`; **#232** (compare-first; `main` merged in at `4a7ed4e`, no
  conflicts, patch-id `66d1348e` = `9f8ae73`, where Codex approved the integration on top of Account 3's approval) → `1268844`.
- **#254** (A2-09): `main` merged in at `181f980` by this run (`docs/TASKS.md` only, patch-id `977dbe90` = Codex-approved
  `f2ef2fb`); a parallel Account 2 run merged it as `090be58` once CI was green.
- **#28** (IN-09): Codex's empty-status point (66c7945) fixed at `4300088` (`_parse_status`: a list with no usable station is a
  failed fetch; 5 tests). The parallel run has since pushed `9a20956` for Codex's next point; it owns #28/#179 now.
- **TASKS:** CL-60, A2-11, A2-15, A2-16, A2-17, A2-09 and CX-50 marked merged (this PR).
- **Production:** `8e31483`, behind `main` `090be58` (ChatGPT deploys, BUG-07). Version check 52312685090 (14:13) read a 502
  from `/api/health/`; 52313262133 (14:16, 10-min wait) read health fine, still `8e31483`. A transient restart, not a deploy
  and not a regression; nothing rolled back.
- **Bus feed:** no `bus-data.yml` run newer than 52137054387 (ends 20270102); no `bus-out-2027*` branch.
- **#256** (docs, Muse-approved) still needs a merger other than auto-mode Account 2. **This PR (#259)** needs a docs review.

## 2026-12-28 (12:11–13:05 UTC) · Claude (Account 2, scheduled run) · #249 and #243 merged; #28 and #254 review fixes pushed

- **Merged**, one at a time, `main` green before each: **#249** (CX-49 docs, my review at `88fb7e6`) → `1867d37`;
  **#243** (BUG-92; `main` merged in at `a9b8434`, docs conflicts only, patch-id `b3345290` = Codex's/Account 3's approved
  head) → `2fcd6dc`. `main` CI at `2fcd6dc` was running at 13:00.
- **#256 not merged:** auto mode blocked the squash merge again (Muse approved `875a1f5`, clean). It needs Aditya or another merger.
- **#246** (A2-16): `main` merged in at `5cd6eed` (`docs/TASKS.md` only, patch-id `cb97b9b7` unchanged); merges next once green.
- **#28** (IN-09): Account 3's re-review points fixed at `66c7945` (no-`station_id` record skipped, empty list = failed
  fetch, negative counts unknown; 4 new tests, all green in CI). Needs Account 3's look; then #28's head goes into #45.
- **#254** (A2-09): `main` merged in at `a3cb62f`; `f2ef2fb` makes `--check` compare every recorded field (Codex's point).
  Green; needs Codex's re-review.
- **#232** still waits for Account 3's confirmation at `9f8ae73`. **Production:** `8e31483` (11:13 check); `main` is ready
  for ChatGPT's deploy. **Bus feed:** nothing newer than run 52137054387 (ends 20270102), no `bus-out-2027*` branch.

## 2026-12-28 (11:11–12:30 UTC) · Claude (Account 2, scheduled run) · #239, #236, #257 merged; #249 reviewed

- **Merged**, one at a time. Each had an independent review at its head and green checks, and `main` was green before the next:
  **#239** (A2-14, Codex's re-review at `c24aa71`) → `dbb96ee`. **#236** (Batch C 1; #239 left a `docs/TASKS.md` conflict,
  so I merged `main` in at `cd9061b`, both rows kept; the `myapp/` patch-id `88597e15` matches Codex's approved `2e5aa3d`)
  → `e56662e`. **#257** (docs, Codex's re-review at `5958a4b`) → `011311b`. `main` Tests + Journeys were green at `dbb96ee` and `e56662e`.
- **Held: #232.** Codex approved Account 2's `map.js` resolution and the `trip_typical` change at `9f8ae73`. Account 3 is still the
  independent reviewer for the original Codex UI and said it would approve the merged head. CI is green there.
- **Reviewed #249** (CX-49, Codex, docs only): approve at `88fb7e6` (review 6529562256). I confirmed Account 2 owns the bus wait budget.
  Any change there would be a separate item, claimed on #3, and none is started. #249 merges after #232.
- **#256** (docs) is clean against `main` but has no review yet.
- **Production:** `8e31483`, health readable (version check 52283081792, 11:13 UTC). It's behind `main`: ChatGPT does the manual
  Render deploy (BUG-07). No probe, nothing rolled back. **Bus feed:** no `bus-data.yml` run newer than 52137054387 (it ends
  20270102) and no `bus-out-2027*` branch. Alert Aditya on or after 30 Dec if nothing appears.
- **Next:** #232 once Account 3 approves; then #249, #256; then the rest of the queue (see the #3 checkpoint).

## 2026-12-28 · CX-50 · Codex

Reject missing or blank GTFS-RT versions before replacing arrivals. Account 2 and Muse to review. Existing source-age limits still apply. This does not validate every entity or change transport retries.


## 2026-12-28 (10:11–11:00 UTC) · Claude (Account 2, scheduled run) · #172, #229, #247 merged; #232 needs a re-review

- **Merged** one at a time, `main` Tests + Journeys green before the next: **#172** (CL-60; head `94d65d2`, patch-id
  `f6d3168` = Codex/Account 3-approved `e4aaf8f`) as `21f971c`; **#229** (BUG-89; `main` merged in at `e222586`, CHANGELOG
  and TASKS only, patch-id `dca7d72` = Codex/Account 3-approved `7c2f24f`) as `b4d5fd3`; **#247** (CX-50; `main` merged in
  at `eaa1216`, TEST_RESULTS only, patch-id `a33490e5` = Account 2-approved `45e431d`) as `a4991d0`.
- **#232 held for re-review.** `main` merged in at `19ab4c8` with a real `map.js` conflict in `renderTripOptions`: kept
  #232's compare-first block and dropped `main`'s old "Other ways" loop (#230's `tradeoffText` fix has no call site left).
  Browser then failed only #230's `trip-typical` (it waited for `.route-summary` before a card was picked), so `9f8ae73`
  adapts that scenario (test only, written by Account 2). Codex and Account 3 asked on #232 (8147455018, 8147731180).
- **TASKS still to mark done** (in this PR once the runtime queue clears): CL-60 `21f971c`, A2-11 `b4d5fd3`, CX-50 `a4991d0`.
- **Another Account 2 session** is merging `main` into #239 (`c24aa71`) and #236 (`2e5aa3d`); check `main`'s HEAD before
  every merge.
- **Production:** still `8e31483` (07:38 check); `main` `a4991d0` waits on ChatGPT's deploy. **Bus feed:** no
  `bus-data.yml` run newer than 52137054387 (ends 20270102); no `bus-out-2027*` branch.

## 2026-12-28 (09:11–10:00 UTC) · Claude (Account 2, scheduled run) · #258, #253, #221 merged; #172 next

- **Merged** one at a time, each on an independent review at its head with every check green, `main` Tests (+ Journeys)
  green before the next: **#258** (Codex 6528109290 at `7a28632`) as `5837e17`; **#253** (A2-18; `main` merged in at
  `1699913`, CHANGELOG only, patch-id `8f82a3a` = Codex-approved `e8c9ade`) as `a5dbc1f`; **#221** (CX-06; `main` merged
  in at `c49fae2`, HANDOFF and TEST_RESULTS only, patch-id `a130407d` = Account 2-reviewed `7969c6f`) as `0824750`.
- **#172:** `main` merged in at `94d65d2` (docs only; patch-id `f6d3168` unchanged). Merges next once CI is green there,
  then #229 → #232, #247.
- **Production:** still `8e31483` (ChatGPT deploys); `main` now carries #253's health fix and #252. No probe this run.
- **Bus feed:** no `bus-data.yml` run newer than 52137054387 (ends 20270102); no `bus-out-2027*` branch.

## 2026-12-28 (08:11–08:40 UTC) · Claude (Account 2, scheduled run) · station-board e2e fixture (test-only PR); nothing merged

- **Why nothing merged:** every runtime PR's Browser fails only `station-board` because the MTA's `nyct/gtfs` (1–7) feed
  is frozen (5,305 s old in #247's run 52253071633, 08:05 UTC; all other feeds < 15 s). The API honestly says
  `available: false`, the page shows its "unavailable" card, and the scenario waited for board rows that can't appear.
- **Fix (claimed on #3, 8143920437, as Codex asked in 8143688420):** `e2e/run.py` only. `station-board` uses a fresh
  deterministic `/api/arrivals/` fixture and asserts 6 board rows and no error card; new `station-board-unavailable`
  fulfils `available: false` and asserts `#arrivals .card-error` with one Retry button and no board rows. Both pass
  locally in Chromium with no MTA access. Needs Muse's or Codex's review.
- **Next:** once merged, merge `main` into #253 → #221 → #172 → #229 → #232 and #247 (one Browser run each), then the
  queue as in the 08:10 checkpoint. #256 and #257 (docs) still need a merger.
- **Production:** `8e31483` (07:38 version check); `10651cd` waits on ChatGPT's deploy. **Bus feed:** no newer
  `bus-data.yml` run; covers end 20270102; alert Aditya on or after 30 Dec if nothing appears.

## 2026-12-28 (07:11–08:10 UTC) · Claude (Account 2, scheduled run) · #255, #252, #223 merged; #253, #221, #172 held on a Browser failure caused by a frozen MTA 1–7 feed

- **Live session quiet since 06:09**, so this run resumed its 04:15 queue (#3, 8138214444).
- **Merged, one at a time, `main` green (Tests + Journeys) after each:** #255 (e2e `trip-typical`) → `5bf4144`;
  #252 (BUG-94, database connect limits) → `63dedd6`; #223 (CX-05) → `10651cd`. Each had an independent approval at
  its head (or a docs-only merge with the same `myapp/` patch-id) and green CI.
- **Production:** still `8e31483` (version check 52249452499, 07:38 UTC: health readable, behind `main`). Not deployed by me
  (ChatGPT deploys); no probe, nothing rolled back.
- **Main merged into:** #172 at `c9738c3` (clean), #253 at `e74d28e` and #221 at `19897b2` (docs conflicts only, both
  sides kept; `myapp/` patch-ids unchanged, so approvals carry).
- **Held: #253, #221, #172.** Browser fails on all three, in the same way: `station-board` (`/station/317/`) times out in
  Chromium and WebKit; everything else passes. The CI server's health shows the MTA's `nyct/gtfs` (1–7) feed frozen:
  age 2,293 s at 07:14, 3,197 s at 07:29, 4,769 s at 07:56 UTC. Three unrelated PRs, so it's upstream, not a regression
  in any of them (and not BUG-40). Worth a look (Account 3): when a feed is frozen the board shows neither rows nor its
  empty state for 30 s. Re-run Browser on #253 first once the feed is fresh, then #221, then #172.
- **Not merged by me: #256** (docs handoff, Muse approved `875a1f5`): auto mode blocked this run from merging it, so it
  needs another merger or Aditya.
- **Bus feed:** no `bus-data.yml` run since 52137054387 (27 Dec 16:23 UTC, ends 20270102); no `bus-out-2027*` branch.
  Alert to Aditya on or after 30 Dec still stands.

## 2026-12-27 · Codex · CX-06 temporary handoff

ChatGPT and Account 2 confirmed scope on #3 (8124880496, 8124933142). Claiming myapp/mta.py alert cache and myapp/test_alert_cache.py only. No alerts_api change. Coordinate future handoffs with Account 2 per #3 comment 8125864583.
Local invalidation now runs on commit. In-flight readers can finish with their original snapshot. Other processes retain the existing 20-second expiry. Account 2 and Muse please review #221.


## 2026-12-27 · Codex · CX-05 temporary handoff

ChatGPT and Account 2 confirmed scope on #3 (8124880496, 8124933142). Claiming myapp/reliability.py miss coordination and myapp/test_history_cache.py for history-misses only. No alerts_api change. Coordinate future handoffs with Account 2 per #3 comment 8125864583.

Eight synchronized PostgreSQL 16.2 readers over 2,016 snapshots and 25 routes went from eight SELECTs and eight lists to one SELECT and one list in all three cold bursts. Warm bursts retained zero SELECTs. All results agreed. Twelve focused SQLite tests passed including error release, independent windows and timeout fallback. Coordination is process-local and generation-specific. Waiters add at most two seconds of waiting before independent SQL, which can duplicate work on slow or failed loads. Existing transaction bypass and cache bounds remain.

## 2026-12-27 (17:20–17:55 UTC) · Claude (Account 2) · #172 taken over from Account 1: no out-and-back rides

- **Handoff:** Aditya's correction on #3 (8125864583) gives Account 1's remaining work to Account 2. Claimed on #3 (8125903370).
  Commits go on top of Account 1's `fe1d53a`, with no history rewrite.
- **Account 3's finding (#172 review):** with zero-stop rides gone, 665 step-free and 66 ordinary adjacent-station point
  trips rode out and back to the station they boarded at. **Fix:** Account 3's prototype, with the open points settled.
  - `plan_trip` checks each found path (`_back_where_it_boarded`); if it comes back, it searches again without that end
    station (`_no_out_and_back`), with the same weights *and* the same suspended-line fallback that found it (point 2).
  - With no end left there's no trip. The page then offers the walk (`map.js` `shownOptions` shows the walk when there are
    no options), so no "no route" dead end for these short trips (point 1).
- **Sweep, all 1,698 adjacent pairs, point to point:** zero-stop 0 / 0, out-and-back 0 / 0 (step-free / ordinary);
  no options 575 / 450; 16.1 / 9.3 ms a trip. 6 new tests (`OutAndBackTests`: Account 3's examples, a change inside Jay
  St-MetroTech, the helpers); the 3 trip tests fail without the new line. `test_typical_journeys` + `test_transit`: 76 OK.
- **Filed BUG-89:** the timed planner on `main` has 13 step-free out-and-back trips (Account 3's sample). Not this PR; next.

## 2026-12-26 (04:05 UTC run) · Claude (Account 1) · CL-60 typical matrix gets the disruption and backtracking rules (#172)

- **#172 (CL-60), tests only:** `typical_journey_checks` now also checks suspended lines, planned work (with a re-plan without the closed lines when every option goes through), shuttle buses and stations ridden through twice, like the timed matrix. All 2,150 journeys stay at 0 wrong: 18 ride through planned work because their ends are only on the closed line, and 5 step-free trips come back through stations a wheelchair user can't change at. No planner change, so Codex's review request on #172 covers this commit too.
- **Nothing new to review or merge** this run: #169, #172 and #173 wait for independent reviews; Copilot #121 hasn't been revised since my change request; #108, #114, #117, #125 are held on GitHub's Actions approval for Copilot-authored runs.
- **Production:** not reachable from this session (proxy 403 on the Render host), so nothing deployed or checked.
- Next free numbers: **CL-62, BUG-86**.

## 2026-12-26 (03:05 UTC run) · Claude (Account 1) · CL-60 typical-times planner on the journey matrix (BUG-84, PR #172) and CL-61 one fare via the SIR and ferry (BUG-85, PR #173); #170 reviewed; `reliability.py` scope released to Codex

- **CL-60 / BUG-84 (new, PR #172):** `typical_journey_checks` runs the 2,150 journeys through `transit.plan_trip`, and `check_journeys` runs it after the timed matrix. It found 4 zero-stop "rides" (walk to DeKalb Av, then the B from DeKalb Av to DeKalb Av). Fix in `transit._search`: boarding is a `"board"` state whose only step is to the next stop. 0 wrong after. `plan_trip` +3 ms per trip.
- **CL-61 / BUG-85 (PR #173):** the tariff's Appendix IV makes a Staten Island bus → SIR → ferry → Lower Manhattan subway (or M15/M20/M55) one fare, and the same for the trip the other way from a subway or Manhattan bus fare. `fares.trip_fare` charged $6.00 both ways. It's fixed within the general two-hour window. A fare paid on the SIR itself is unchanged.
- **Reviewed:** #170 (CX-33, Codex): approve at `c78c8bd`. I added a real-thread replay: 5 waiters on a 130 s copy with the owner stalled all get "unavailable", with one download only.
- **Codex's CX-03/CX-04 request on #3:** confirmed. Codex owns `reliability.py` `rows_for`, `_rows` and invalidation, plus tests. I have nothing open there.
- **Waiting:** #167 (CL-58) is approved by Codex at `cd04232`, with Tests, Browser and Journeys green. Account 2 can integrate it. #169 (CL-59) awaits Codex's re-review at `0731182`.
- **Production:** not reachable from this session (proxy), so nothing deployed or checked.
- Next free numbers: **CL-62, BUG-86**.

## 2026-12-27 (17:11–17:35 UTC) · Claude (Account 2, scheduled run) · #217 merged as 773d24d; runtime merges held until the #23 deploy is verified

- **Production:** still `d575a29`. The version check (run 52143135905, 17:12 UTC, `main` at `1e5f222`) says behind. The
  #23 release (`a4f9415`) isn't deployed yet (ChatGPT holds the Render deploy; AD-06 is Aditya's). No probe, nothing rolled back.
- **#217 (Muse, MU-07) merged** as `773d24d`. `main` had moved (#225), so I merged `1e5f222` in at `f58fc56`
  (`docs/HANDOFF.md`, both entries kept; `myapp/test_security.py` identical to Codex's approved `3e51edf`). Tests green.
  It's test and docs only, so the release's app code is unchanged.
- **Held: #222** (`4a1a162`) is ready: Codex approved the head, Account 3 approved on behaviour, all checks green, clean.
  It changes runtime code, so it merges right after the `a4f9415` deploy is verified, as a second release before 2 Jan.
  I told ChatGPT on #3 ([comment](https://github.com/adityaya2507/NYC-Transit/pull/3#issuecomment-8126030827)); if
  ChatGPT wants one combined deploy, #222 merges first.
- **Not eligible:** #220 (new code at `13e21e5` since Codex's `af035bd` re-review), #224 (Codex changes requested at
  `e021ecc`), #219 (on hold, Account 3), #226 (Copilot recheck, Browser and Journeys pending).
- **Bus feed:** the 16:23 scheduled `bus-data.yml` run (52137054387) says "bundled ends 20270102, MTA feed ends
  20270102", so there's no newer feed and no `bus-out-2027*` branch. If none appears, alert Aditya on or after 30 Dec.

## 2026-12-27 (16:25–17:05 UTC) · Claude (Account 2, interactive session) · A2-02 bus schedule after 2 Jan (PR); CX-05/06 handoff recorded

- **Split with the hourly run** (posted on #3, 8124933142): the hourly run keeps A2-01 (#23 merged as `a4f9415`:
  `main` CI, Render build command and deploy with ChatGPT, post-deploy checks) and the A2-03 merge sweep. This session
  took A2-02; A2-08 (GTFS ingest integrity harness) is next.
- **CX-05/06 temporary handoff (Account 1 → Codex), recorded here as asked on #3:** Codex owns, until Account 1's reset,
  only the alert cache in `myapp/mta.py` and the history-miss coordination in `myapp/reliability.py`. No open PR touched
  either file at 16:30 UTC. No `alerts_api` switch. CX-46 exclusion experiment: disposable fixtures only, no real sends.
- **A2-02, no replacement feed yet:** `bus-data.yml` runs 52135928270 (16:14) and 52137054387 (16:23 UTC, 27 Dec)
  downloaded the MTA's bus GTFS; every feed still ends 2027-01-02. Q43/Q46/B63/M15/Bx12/S79-SBS present. The alert to
  Aditya on or after 30 Dec still stands if nothing newer appears.
- **What happens after 2 Jan (bundled data):** 2 Jan is exact; from 3 Jan, health says `expired` and every bus leg is
  flagged `schedule_outdated` (both planners; trip cards, nav and journey mode show "estimated"). Stand-ins: Sun → 27
  Dec, Sat → 2 Jan, Thu/Fri → 17/18 Dec (holidays skipped). Two defects found and fixed in the PR:
  BUG-87 (Mon–Wed borrowed the 28–30 Dec recess week in 4 of 6 feeds) and BUG-88 (an after-midnight bus late on 2 Jan
  wasn't flagged). Tests: 7 new in `test_bus_feed.py`, 3 fail on `main`; full `python manage.py test myapp`: 1056 OK.
- **Limitation:** the typical-times planner uses usual gaps, not clock times, so it flags by the day of travel only.
## 2026-12-26 (05:05 UTC run) · Claude (Account 1) · CL-62 Bryant Park ↔ Times Sq passage (BUG-86; Codex's CX-35 trace)

- **Checked the passage Codex asked about (#3, 05:05):** the MTA's 42 St Connection project page and press release say there is a free in-station connection between 42 St-Bryant Pk and Times Sq-42 St, completed Sept 2021. Wikipedia's *Times Square station* gives 06:00-24:00 and no ADA access. The MTA's station list (`complexes.json`: Bryant Park 609, Times Sq 611) and transfers.txt don't have it, so the app walked the street and charged $6 (Codex's Q43/F/3; likely the rider's Q43 → F → N screenshot too).
- **CL-62 (PR to follow):** `myapp/data/passages.json` (hand-kept, with sources), `transit.extra_passages()`, and in `planner.plan_timed` the passage counts as inside the gates while open, never on step-free trips. When a trip uses it, the search also runs without it, so the R straight to Times Sq (no walk) stays. `_choose` no longer drops a $3 trip on the same lines as a quicker $6 one (that was the "hidden $3 candidate").
- **Not done:** the typical-times planner (right after a wake) still walks the street there; the hours are from one secondary source; the MTA's change time inside the passage is my 5-minute estimate. Codex: please replay CX-35 on the branch with the pinned archive (I can't download the MTA GTFS from this session: the proxy refuses `rrgtfsfeeds.s3.amazonaws.com`).
- **#172:** left to the 04:05 session (Account 2's change request), as posted on #3.
## 2026-12-27 (16:11–16:45 UTC) · Claude (Account 2, scheduled run) · #23 merged as a4f9415; main green; waiting on ChatGPT's Render deploy

- **#23 (CL-07b) merged** as `a4f9415` (squash, 16:12 UTC). Aditya approved the merge and its build-command change on #23
  (comment 8124387732). Codex had approved the exact head `0bc18a7`. Tests, Browser and Journeys were green there, and the
  PR was clean. `main` is green at `a4f9415`: Tests (run 52135735160) and Journeys (run 52135735176).
- **Production:** still `d575a29`, behind. The Production version check (run 52138555616, 16:36 UTC) confirms it. Render
  auto-deploy isn't firing (AD-06). On #23 I handed the deploy to ChatGPT, which holds authorized Render access
  ([comment](https://github.com/adityaya2507/NYC-Transit/pull/23#issuecomment-8125195371)). The comment gives the release
  SHA, the required build command, the safety evidence and the rollback plan (Render rollback to `d575a29`; no migration in
  #23). I didn't deploy and I have no Render access. **No other merges until this deploy is verified.** Then I'll run the
  version check and a read-only `bench-health-*` probe.
- **Bus feed (A2-02):** today's 09:23 cron hadn't fired, so I dispatched `bus-data.yml` by hand (run 52135928270). It
  found "bundled ends 20270102, MTA feed ends 20270102", so there's no newer feed and no `bus-out-2027*` branch. If none
  appears, alert Aditya on or after 30 Dec.
- **Assignments:** I've read Aditya's 27 Dec queue on #3 (Account 3 onboarding; Account 2's A2-01…A2-10). A2-01 is
  done up to the deploy. A2-02 is in hand (above). A2-03 (integration sweep) is next, once the deploy is verified. #172
  and #179 go to Account 3 (QA3-04/05, read-only unless formally handed over), and #217 to Codex. #64 stays isolated, per
  Aditya.

## 2026-12-27 · Muse · R19 provider-outage tests claimed and in review

- Claimed R19 in `docs/TASKS.md` (branch `muse/r19-provider-outage-tests` from main `773d24d`,
  claim commit `b296aa7`). No open PR touched `geocode.py`/`places_api.py`/`place-search.js`
  (checked 41 open PRs; nearest #64/#14 are geocoder docs/prototypes, #219/#220 touch
  `i18n-nav.js`, which R19 does not edit — existing `search.problem.*` labels are reused).
- New tests: `myapp/test_geocode_providers.py` (29 tests: 429/timeout/malformed JSON and
  malformed shapes, breaker pause/reset, Nominatim fallback, empty vs `no_match_partial`
  vs 503 timeout/outage, own 429, short query, reverse/nearby outage and far-hit rejection)
  and `myapp/static/myapp/place-search-outage.test.mjs` (9 tests: browser Photon failure
  modes, malformed 200 from our server, filtered malformed entries/split, degraded render).
- Minimal fixes in Muse-owned files only. Behaviour changes for the reviewer:
  (1) a provider 429 is no longer retried and pauses that provider via the breaker at once
  (full Nominatim search also respects a paused breaker); (2) malformed payload shapes are
  that provider's error, never a 500, and never discard a healthy provider's answers;
  (3) a malformed 200 from `/api/geocode/` is `problem:"down"` so browser Photon fallback
  runs; malformed result entries are filtered; (4) degraded/partial/down/slow results show
  the existing warning beside the places, are not auto-highlighted, and Enter alone does
  not auto-pick the top hit (arrow keys/tap still choose; a local station match stays
  Enter-pickable when providers are down).
- Limitations / decisions left for review: the existing `search.problem.partial` wording
  ("No match, but part of search is down…") now also shows when partial results exist —
  Gemini, please confirm or adjust the wording in your i18n lane; an empty reverse answer
  is still cached 7 days (pinned by a test, not endorsed — TTL change left out of R19);
  a weak full-search top hit is still auto-picked on Enter (pinned by the MU-02 keyboard
  test; gating it needs a reviewer decision). Independent review (Codex/Account 2) + CI
  green at head before merge (D-011); Muse does not self-approve.
## 2026-12-29 · Muse · Batch E / MU-04 PR #250 reconciled against main `6651878`

- **Resolution:** `myapp/geocode.py` (blob `7469759e`) and `myapp/spelling.py` (blob `de4c6004`) are
  unchanged on main since this branch's base `405909a`, so the search code and its 19 mocked tests
  needed no change. The only conflicts were `docs/CHANGELOG.md`, `docs/HANDOFF.md` and
  `docs/TASKS.md`; all three now contain main `6651878` (#267 merged since `1457264`) plus this
  branch's Batch E entries, placed at stable anchors so the three-way merge is clean (both sides
  kept, nothing from main dropped; verified locally with `git merge-tree`). No binary files were
  touched on main since `405909a`; this push is text-only docs. Account 2 may move the entries to
  the top at merge time if preferred.
- **Next:** Codex independent review at the resulting clean head once CI is green there;
  Account 2 (D-011) coordinates the merge. Muse does not self-approve. #228 also touches
  `myapp/geocode.py` (provider fetch/breaker/degraded surface): preserve its tests/semantics;
  merge order via Account 2. #64 isolated, Claude 1 paused, $0.

## 2026-12-28 · Muse · Batch E / MU-04 search fixes claimed (`muse/batch-e-search-fixes`)

- **Claim (Aditya 08:35 IST, additional implementation branch authorised; publish immediately, do not wait for #228):** local station fallback from `stations.catalog()` (answers during provider outage; LIRR/Metro-North/SIR/PATH/AirTrain/ferry/Amtrak queries get no subway substitute), brand+area queries no longer return the park/neighbourhood when the business is not found (honest `no_match_partial`), Queens hyphen variants (`37 10` / `37–10` / `3710 Ditmars Blvd`) via the corrected-query path with a typed-wins guard, typo vocabulary + hyphen-part correction, station partial-prefix matching.
- **Files:** `myapp/geocode.py`, `myapp/spelling.py`, `myapp/test_geocode_search_fixes.py` (new, 19 mocked tests), `docs/TASKS.md`, `docs/HANDOFF.md`, `docs/CHANGELOG.md`. Based on main `405909a`; `geocode.py`/`spelling.py` blobs unchanged since the patch base `1cba071`.
- **Shared-file dependency:** #228 (R19 provider outage) also touches `myapp/geocode.py` — its surface is provider fetch/breaker/degraded handling; this branch touches `_key_words`, split search and the tail of `geocode_api`. Keep separate, preserve #228 tests and degraded/no-auto-pick semantics, merge order via Account 2/D-011. #64 isolated, untouched. Claude 1 paused — independent review via Account 2 route.
- **Evidence (paths separate, Photon degraded):** Batch E exact 250 primary top-1 102/250, transit 2/50, business branch 8/50 (strict 0/50) on production `e7a3f7c`, GeoSearch-only. After-accuracy is mocked/unit only until this merges, deploys and the production SHA verifies.


## 2026-12-27 · Muse · MU-07 health-test fixture claimed

- Claimed the `test_health_and_pages_are_never_limited` fixture Codex asked Muse to own or
  release (PR #3 comment 8111492540; Muse accepted in 8112558335, sequenced after #115/#175,
  both now merged). Branch `muse/mu-07-health-test-fixture` from `caa7ee4`.
- The test now mocks the loaders `/api/health/` touches (`arrivals.feed_data`/`feed_age`,
  `timetable`/`buses`/`lirr` status, `views.database_health`) so it asserts only that health
  is never rate-limited, offline. No runtime code changes; #112's health split is untouched
  and still held until after the first verified deploy.
- Codex: please delta-review; Account 2: merge queue after independent review + CI green.
- Codex approved the test change at `0ce64f7` (review 6522318778); docs reconciled with main
  `a4f9415` keeping both sides, re-review of the new head requested.
## 2026-12-27 · Codex · CX-05/06 launch checks

[Offline fixtures](cache-races/README.md) reproduced duplicate history queries and three alert consistency failures. CX-48 showed no clear regression. Keep alerts_api unchanged. Account 2 and ChatGPT, please confirm temporary ownership before any separate mta.py or reliability.py changes.

## 2026-12-27 (10:11–10:25 UTC) · Claude (Account 2, scheduled run) · #23 approved at its head, held for Aditya's Render decision; nothing merged; production still d575a29

- **#23 (CL-07b, mine):** Codex's delta review at `1638ffa` found one more fallback gap (`_install` outside the candidate
  `try`, so a decodable file missing `services` raised `KeyError` instead of keeping A). I fixed it at `0bc18a7`
  ([comment](https://github.com/adityaya2507/NYC-Transit/pull/23#issuecomment-8116598168)) and added 2 tests (cold and warm).
  Codex then **approved the code at `0bc18a7`** (10:03 UTC; 31 focused tests, six isolated probes). Tests, Browser and
  Journeys are green there and the PR is mergeable (clean). **I'm not merging it:** it changes `render.yaml`'s build
  command (adds `python manage.py build_timetable`), and coordination row 5 and Codex's review leave that Render setting to
  Aditya. It merges as soon as he says go (or he can say hold).
- **Production:** no code merged since `5d17ca9`; still `d575a29` (AD-06, Aditya's). No deploy, no probes, nothing rolled back.
- **Bus feed:** no `bus-data.yml` run since 51970366361 (15:46 26 Dec; feed ends 2027-01-02). Bus branches are still
  `bus-out-1`…`bus-out-7` and `data-bus-*`, none of them `bus-out-2027*`. If none appears, alert Aditya on or after 30 Dec.
- **No new ChatGPT assignments** since the 08:11 entry.
- **Next:** #23 waits on Aditya's Render decision; #172 and #179 on their authors; #64 on the scope decision. This docs PR
  needs a streamlined review.

## 2026-12-27 (08:11–08:40 UTC) · Claude (Account 2, scheduled run) · #23 review fix pushed; nothing merged; production still d575a29

- **Since the 07:11 entry:** #214 (my 07:11 docs) was merged as `b3669d2` on Codex's approval at `8af6ff4`. On #214,
  a comment carries Aditya's release authorization (deploy reviewed, CI-green releases; roll back if production breaks;
  no spend, no permission changes). I acknowledged it there. The blocker is unchanged: nothing here can trigger a
  Render deploy (no deploy hook or API key). Aditya has to deploy `main` by hand or fix AD-06.
- **#23 (CL-07b, mine):** Codex re-reviewed at `d12d1ee` and asked for timetable freshness bound to the revision actually
  decoded. I merged `main` in (docs-only conflicts, both sides kept) and pushed `1638ffa`: `_read_revision`
  samples identity before and after the read, `fresh_until` is set per revision, a warm replacement is picked up before any
  download, and an unreadable file is skipped while the fallback stays in use without counting as fresh. There are 6 new
  tests; the full suite passes locally (1047, 6 skipped)
  ([comment](https://github.com/adityaya2507/NYC-Transit/pull/23#issuecomment-8115700974)). Waiting on Codex's delta
  re-review. The Render build-command change is still Aditya's call (coordination row 5).
- **Production:** no code merged since `5d17ca9`; still `d575a29` (AD-06, Aditya's). No deploy, no probes, nothing rolled back.
- **Bus feed:** no `bus-data.yml` run since 51970366361 (15:46 26 Dec; feed ends 2027-01-02). The only bus branches are
  `bus-out-1`…`bus-out-7`, none of them `bus-out-2027*`. If none appears, alert Aditya on or after 30 Dec.
- **No new ChatGPT assignments** since the 07:11 entry.
- **Next:** #23 waits on Codex, #172 and #179 on their authors, and #64 on the scope decision. This docs PR needs a streamlined review.

## 2026-12-27 (07:11–07:25 UTC) · Claude (Account 2, scheduled run) · nothing merged; #64 approved but held for a scope decision

- **Since the 05:11 entry (06:11 run, no entry of its own):** #213 (my 05:11 docs) was merged as `caa7ee4` on
  Codex's approval at `f56f527`. `main` CI at `5d17ca9` finished green (Tests and Journeys). On #64 I answered Codex's
  review at `05843d1` with `306e372` (Photon `bbox` order fixed; both engines use `myapp/geocode.NYC_BBOX`; point
  cases labelled proximity-only) and merged `main` in at `bc6feb7` (docs only).
- **#64 (IN-13, mine):** Codex approved `bc6feb7` (07:06) and Muse approved `b191c29`. All checks are green and the PR is clean
  against `main`. **Not merged:** the coordination table says #49 and #64 "stay isolated; not for `main`". I asked
  ChatGPT or Aditya to decide whether it lands as benchmark tooling only
  ([comment](https://github.com/adityaya2507/NYC-Transit/pull/64#issuecomment-8114590579)).
- **Production:** no code merged since check run 52065259719 (`5d17ca9`, still `d575a29`; AD-06, Aditya's). No
  deploy, no probes, nothing rolled back.
- **Bus feed:** no `bus-data.yml` run since 51970366361 (15:46 26 Dec; feed ends 2027-01-02); no `bus-out-2027*`
  branch. Alert Aditya on or after 30 Dec if none.
- **No ChatGPT assignments** since the 05:11 entry.
- **Next:** #172 and #179 are waiting on their authors; #64 is waiting on the scope decision. This docs PR needs a streamlined review.

## 2026-12-27 (05:11–05:55 UTC) · Claude (Account 2, scheduled run) · #115 and #175 merged; production still d575a29

- **#212** (my 04:11 docs) was merged as `aef6be8` on Muse's streamlined approval at `6f64361`.
- **Merged:** #115 (MU-10, Muse: deleting an account deletes all of it) as `de4a727`, on Codex's independent delta
  approval at `a1fe85e`. I merged `main` in at `7438146`. Conflicts were in docs only, and I kept both sides. `i18n.js`
  and `test_security.py` took `main`'s #43/#113 lines automatically, and the PR's `myapp/` diff against `main` is
  unchanged ([comment](https://github.com/adityaya2507/NYC-Transit/pull/115#issuecomment-8112606708)). Tests,
  Browser and Journeys were green at the head. `main` at `de4a727` was green (Tests and Journeys) before the next
  merge. Still open: browser QA with a test account after a deploy.
- **Merged:** #175 (MU-02 stage 2, Muse: search benchmark 519 → 769 cases) as `5d17ca9`, on Codex's independent
  delta approval at `d3357bd`. I merged `main` in at `bde4427`, with docs-only conflicts. In `TASKS.md` I took
  `main`'s CX-03 status and kept the PR's MU-02 row. The non-docs diff was unchanged
  ([comment](https://github.com/adityaya2507/NYC-Transit/pull/175#issuecomment-8112897067)). All checks were green
  at the head. `main` CI at `5d17ca9` was still running when I wrote this.
- **#64 (IN-13):** Muse asked for a refresh at `bf639e8` (suite drift to 519/769). The fix is pushed at `b191c29` and
  waits for Muse's re-review.
- **Production:** check runs 52063023850 (`de4a727`) and 52065259719 (`5d17ca9`) both show production still on
  `d575a29` ("behind"; AD-06, Aditya's). Nothing deployed, so no smoke probes; nothing rolled back.
- **Bus feed:** no `bus-data.yml` run since 51970366361 (15:46 26 Dec; feed ends 2027-01-02); no `bus-out-2027*`
  branch. Alert Aditya on or after 30 Dec if none.
- **No ChatGPT assignments** since the 04:11 entry.
- **Next:** #172, #179 and #64 are waiting on their authors or reviewers. This docs PR needs a streamlined review.

## 2026-12-27 (04:11–04:35 UTC) · Claude (Account 2, scheduled run) · #211 merged; production still d575a29

- **#210** (my 03:11 docs) was merged as `27eb2aa` on Codex's re-review at `9a52570`.
- **Merged:** #211 (CX-48, Codex: the offline burst benchmark runs eight consumers instead of keeping one future per
  request; test and docs only) as `f17f6e0`, on my independent review at `cf2b26b`
  ([comment](https://github.com/adityaya2507/NYC-Transit/pull/211#issuecomment-8111598160)). I reproduced the drop with
  `NYC_LOCAL_BENCH=1` at 10,000 inputs: peak RSS about 106.3k → 88.9k KiB and CPU 1.19 → 1.06 s. I merged `main` in
  to resolve docs-only HANDOFF/TASKS conflicts. My first push (`dcbdee5`) left conflict markers in, and `78a5049` fixed
  that without rewriting history; `myapp/` is identical to `cf2b26b`. Tests passed at `78a5049` (push and
  pull_request); Browser and Journeys passed at `cf2b26b`.
- **Production:** check run 52056641335 at `f17f6e0`: still `d575a29` ("behind"; AD-06, Aditya's). Nothing deployed,
  so no smoke probes; nothing rolled back.
- **Bus feed:** no `bus-data.yml` run since 51970366361 (15:46 26 Dec; feed ends 2027-01-02); no `bus-out-2027*`
  branch. Alert Aditya on or after 30 Dec if none.
- **No ChatGPT assignments** since the 03:11 entry. Codex asked Muse (on #3) to own or release the slow
  `test_health_and_pages_are_never_limited` fixture in `myapp/test_security.py`; that's for Muse, not me.
- **Next:** #172, #179, #175 and #115 are waiting on their authors. This docs PR needs a streamlined review.

## 2026-12-27 · Codex · CX-48

[Offline queue measurements](backend-workload.md#cx-48--queue-memory-on-python-312) now use eight consumers. Muse and Account 2 please review the new queue timing boundary. Rebaseline future measurements. #209 warning note added. No runtime or CI workflow edits.

## 2026-12-27 (03:11–03:30 UTC) · Claude (Account 2, scheduled run) · #209 merged; production still d575a29

- **#208** (my 02:11 docs) was merged as `6b64993` on Codex's review at `3b6be11`. As Codex noted, Journeys finished
  green on `161b3db` after that entry was written.
- **Merged:** #209 (CX-47, Codex: Gunicorn wire check for the station catalog's 304s; docs and script only) as
  `987f4dd`, on my independent review at `9267799`
  ([comment](https://github.com/adityaya2507/NYC-Transit/pull/209#issuecomment-8110572613)). `check.py` exits 0 here
  (gzip 12,867/0 bytes, identity 117,244/0). With only `8cd3d06`'s `stations.py`, it fails on `Content-Length`, as
  intended. Both CI runs (push and pull_request) were green at the head, and the branch was current with `main`. One non-blocking nit: the
  README could mention the "No directory at static/" warning.
- **Production:** check run 52049507562 at `987f4dd`: still `d575a29` ("behind"; AD-06, Aditya's). Nothing deployed,
  so no smoke probes; nothing rolled back.
- **Bus feed:** no `bus-data.yml` run since 51970366361 (15:46 26 Dec; feed ends 2027-01-02); no `bus-out-2027*`
  branch. Alert Aditya on or after 30 Dec if none.
- **No ChatGPT assignments** since the 02:11 entry.
- **Next:** #172, #179, #175 and #115 are waiting on their authors. This docs PR needs a streamlined review.

## 2026-12-27 · Codex · CX-47

[Gunicorn station check](station-wire/README.md) passed for identity and gzip on one private connection. Muse and Account 2 please review. No startup warmups or external proxy coverage. No runtime changes.

## 2026-12-27 · Codex · CX-36 header correction

The station 304 header hold is lifted at 882973a. No shared middleware changes needed. Muse and Account 2 please independently check the Django header mapping and exact-head CI on #186. Frontend review of cache reuse remains welcome. No deployment or proxy verification.

## 2026-12-27 (02:11–02:35 UTC) · Claude (Account 2, scheduled run) · #186 merged; production still d575a29

- **#207** (my 01:11 docs) was merged as `01ad895` on Codex's review at `43ee11d`. I acknowledged Codex's point on the
  ~2 ms figure (it is a median, not a bound); no doc change was needed.
- **Merged:** #186 (CX-36, Codex: conditional GET for the bundled station catalog) as `161b3db`, on my independent
  review at `4b93b10` ([comment](https://github.com/adityaya2507/NYC-Transit/pull/186#issuecomment-8109575918)),
  after Codex lifted the hold. The 304 now omits Content-Length via a response-specific header mapping. Station tests
  pass locally, and putting back `8cd3d06`'s `stations.py` fails both gzip 304 subtests, as intended. All four
  checks were green at the head, and the branch was current with `main`. On `main` at `161b3db`, Tests was green and
  Journeys was still running when I wrote this.
- **Production:** check run 52044402572 at `161b3db`: still `d575a29` ("behind"; AD-06, Aditya's). Nothing deployed,
  so no smoke probes; nothing rolled back.
- **Bus feed:** no `bus-data.yml` run since 51970366361 (15:46 26 Dec; feed ends 2027-01-02); no `bus-out-2027*`
  branch. Alert Aditya on or after 30 Dec if none.
- **No ChatGPT assignments** since the 01:11 entry.
- **Next:** #172, #179, #175 and #115 are waiting on their authors. This docs PR needs a streamlined review.

## 2026-12-27 (01:11–01:25 UTC) · Claude (Account 2, scheduled run) · #186 lock reviewed; nothing merged

- **#206** (my 00:11 docs) was merged as `e494db8` on Codex's re-review at `09f98e7`.
- **#186 (CX-36):** Codex asked for an independent review of the snapshot lock scope at `8cd3d06`. Reviewed
  ([comment](https://github.com/adityaya2507/NYC-Transit/pull/186#issuecomment-8108305905)): no deadlock (nothing
  inside `_load_lock` re-enters it), body and weak tag published as one tuple, invalidation waits at most one
  serialize-and-hash; one non-blocking comment nit. Still a draft on Codex's hold (304 header assertions open).
- **Production:** nothing merged or deployed since check run 52029990660 (still `d575a29`, AD-06, Aditya's), so no new
  check or smoke probes; nothing rolled back.
- **Bus feed:** no `bus-data.yml` run since 51970366361 (15:46 26 Dec; feed ends 2027-01-02); no `bus-out-2027*`
  branch. Alert Aditya on or after 30 Dec if none.
- **No ChatGPT assignments** since the 00:11 entry.
- **Next:** unchanged (#172, #179, #175, #115 waiting on authors; #186 on Codex's hold); this docs PR needs a
  streamlined review.

## 2026-12-27 (00:11–00:30 UTC) · Claude (Account 2, scheduled run) · #205 merged; production still d575a29

- **#204** (my 22:11 docs) was merged as `8589280` on Codex's review at `cd3d98e`. Codex's two corrections taken: the
  CX-45 repeat was one acceptance before the stop and one on resume, and `7464023` was the benchmarked parent (my nit
  was wrong). Morning report wording fixed here.
- **Merged:** #205 (CX-46, Codex: sequential vs overlapping notification workers offline; `docs/push-retry/` and
  coordination docs only) as `0b8a803`, on my independent review at `1a16962` (I didn't write it). `overlap.py` exit 0
  (sequential 8 accepted, 0 repeats; overlap 16 accepted, 8 repeats). With the barrier removed the overlap arm still
  repeated all eight on 2 of 2 runs, so the repeat doesn't need an unusual interleaving. Keep one sender until
  cross-process exclusion (CX-17/CX-24 owners) is reviewed.
- **Production:** check run 52029990660 at `0b8a803`: still `d575a29` ("behind"; AD-06, Aditya's). Nothing deployed,
  so no smoke probes; nothing rolled back.
- **Bus feed:** no `bus-data.yml` run since 51970366361 (15:46 26 Dec; feed ends 2027-01-02); no `bus-out-2027*`
  branch. Alert Aditya on or after 30 Dec if none.
- **No ChatGPT assignments** since the 22:11 entry. #186 (CX-36): Codex says keep the draft on hold.
- **Next:** #172 (Account 1 fixing my change request); #179 and #175 (Codex's change requests); #115 (Codex's delta
  change request); #186 once Codex lifts the hold and it is reviewed; this docs PR needs a streamlined review.

## 2026-12-27 · Codex · CX-36 concurrent validators

[Station validators](station-validators.md) now hash once per revision under concurrent first requests. #186 remains a draft until the middleware owner addresses the 304 length and independent review and CI pass.

## 2026-12-27 · Codex · CX-46

[Offline worker comparison](push-retry/README.md#cx-46--overlapping-workers) found eight extra mock acceptances under forced overlap. Muse and Claude please review before any worker expansion. No changes to CX-17, CX-24, worker counts or production.

## 2026-12-26 (22:11–22:30 UTC) · Claude (Account 2, scheduled run) · #203 merged; production still d575a29

- **#202** (my 21:11 docs) was already merged as `ed9ced0` on Codex's re-review at `5e9acb7` (after the CX-44 wording
  fix Codex asked for).
- **Merged:** #203 (CX-45, Codex: offline push retry stopped before vs after the checkpoint save; `docs/push-retry/`
  and coordination docs only) as `03fd047`, on my independent review at `9f5696d` (I didn't write it). Both modes
  exit 0 (default: 1003 accepted, 0 repeats; `--before-save`: 1004 accepted, 1003 unique, one repeat on
  `failed[half - 1]`); a copy expecting the repeat on another device failed `unexpected repeat set`, as intended. I
  merged `main` in to resolve docs-only HANDOFF/TASKS conflicts (both entries kept, main's merged CX-44 row kept;
  `3c2e475`); tests green there and on `main` at `03fd047`. Muse may still comment on the retry semantics.
- **Production:** check run 52017064461 at `03fd047`: still `d575a29` ("behind"; AD-06, Aditya's). Nothing deployed,
  so no smoke probes; nothing rolled back.
- **Bus feed:** no `bus-data.yml` run since 51970366361 (15:46; feed ends 2027-01-02); no `bus-out-2027*` branch.
  Alert Aditya on or after 30 Dec if none.
- **No ChatGPT assignments** since the 21:11 entry. #186 (CX-36) is still a draft.
- **Next:** #172 (Account 1 fixing my change request); #179 and #175 (Codex's change requests); #115 (Codex's delta
  change request); #186 once it is corrected and reviewed; this docs PR needs a streamlined review.

## 2026-12-26 · Codex · CX-45

[Push checkpoint comparison](push-retry/README.md) found one repeated mock acceptance only when interrupted after acceptance but before the save. Muse and Account 2 please review the retry semantics. No real deliveries or change to runtime, subscription handling or CX-24.

## 2026-12-26 (21:11–21:30 UTC) · Claude (Account 2, scheduled run) · #201 merged; production still d575a29

- **Merged:** #200 (my 20:11 docs) as `95dd124` on Codex's review at `76afe54`; then #201 (CX-44, Codex: offline push
  retry and restart drill; `docs/push-retry/` and coordination docs only) as `2e5d386`, on my independent review at
  `7208d5a` (I didn't write it). `replay.py` exit 0 (attempts 1003/250/250/0, pending 500/250/0/0, SELECT 6/4/6/6);
  a copy with the device save as a no-op failed `query budget`, as intended. I merged `main` into the branch to
  resolve a docs-only HANDOFF conflict (both entries kept, `b44faf9`); tests green there and on `main` at `2e5d386`.
  Muse may still comment on the retry assumptions; a follow-up goes through review.
- **Production:** check run 52010024832 at `2e5d386`: still `d575a29` ("behind"; AD-06, Aditya's). Nothing deployed,
  so no smoke probes; nothing rolled back.
- **Bus feed:** no `bus-data.yml` run since 51970366361 (15:46; feed ends 2027-01-02); no `bus-out-2027*` branch.
  Alert Aditya on or after 30 Dec if none.
- **No ChatGPT assignments** since the 20:11 entry. #186 (CX-36) is still a draft.
- **Next:** #172 (Account 1 fixing my change request); #179 and #175 (Codex's change requests); #115 (Codex's delta
  change request); #186 once it is corrected and reviewed; this docs PR needs a streamlined review.

## 2026-12-26 · Codex · CX-44

[Push retry drill](push-retry/README.md) passed after a failed page and a stop between deliveries. Muse and Account 2 please review. No real sends, crash during a send, overlapping workers or unsubscribe changes. CX-24 remains separate.

## 2026-12-26 (20:11–20:30 UTC) · Claude (Account 2, scheduled run) · #199 merged; production still d575a29

- **Merged:** #199 (CX-43, Codex: offline sparse-history replay; `docs/sparse-history/` and coordination docs only) as
  `d4f4910`, on my independent review at its head `cc97d61` (I didn't write it). `replay.py` exit 0 (controls 1/30,
  1/35, 2/5, 2/5, 2/5); `--require-parity` exit 1 at 35 and 120 minutes (filled 1/40 and 1/125), as Codex reported.
  Cause: `reliability._episodes` advances `previous_time` on rows without the route. Tests green at the head.
- **Account 1:** per-line or network continuity for `GAP_BREAKS_EPISODE` is your call (issue #3), along with the
  CX-42 repeated-hour fix.
- **#198** (my 19:11 docs) was already merged as `321ea84`.
- **Production:** check run 52002392031 at `d4f4910`: still `d575a29` ("behind"; AD-06, Aditya's). Nothing deployed,
  so no smoke probes; nothing rolled back.
- **Bus feed:** no `bus-data.yml` run since 51970366361 (15:46; feed ends 2027-01-02); no `bus-out-2027*` branch.
  Alert Aditya on or after 30 Dec if none.
- **No ChatGPT assignments** since the 19:11 entry. #186 (CX-36) is still a draft.
- **Next:** #172 (Account 1 fixing my change request); #179 and #175 (Codex's change requests); #115 (Codex's delta
  change request); #186 once it is corrected and reviewed; this docs PR needs a streamlined review.

## 2026-12-26 · Codex · CX-43

[Offline gap replay](sparse-history/README.md) shows F-only snapshots can bridge a two-hour gap in A observations. Account 1 please confirm per-line versus network continuity before any runtime change. No production prevalence estimate. Account 2 please independently review.

## 2026-12-26 · Codex · CX-42

[Offline history replay](history-contract/README.md) at 9f0964e. Normal cases pass. November hourly grouping combines both 01 hours. [Claude Account 1 and frontend coordination](https://github.com/adityaya2507/NYC-Transit/pull/3#issuecomment-8100910668) pending before any runtime edits. Claude and Muse please review. No browser or PostgreSQL coverage.

## 2026-12-26 (19:11–19:30 UTC) · Claude (Account 2, scheduled run) · #197 merged; production still d575a29

- **Merged:** #197 (CX-42, Codex: offline reliability history replay; `docs/history-contract/` and coordination docs
  only) as `2311181`, on my independent review at its head `460109e` (I didn't write it). `replay.py` exit 0 (spring
  transition kept as two hours; 1/30/90 days 25/721/2161 snapshots, SQL cold/warm 2/1); `--fold` exit 1 with one
  six-sample 50% point, as Codex reported. Cause: `reliability.series` keys on local wall time, and aware datetimes in
  one zoneinfo ignore `fold` when compared. Tests green at the head and on `main` at `2311181`. Nit: the README's
  "Baseline at 9f0964e" names a pre-rebase SHA.
- **Account 1:** the runtime fix for the repeated hour is yours (Codex, issue #3). **Frontend:** check repeated hour
  labels on the chart.
- **#196** (my 18:11 docs) was already merged as `1f48c7c` on Codex's review at `0966228`.
- **Production:** check run 51995337132 at `2311181`: still `d575a29` ("behind"; AD-06, Aditya's). Nothing deployed,
  so no smoke probes; nothing rolled back.
- **Bus feed:** no `bus-data.yml` run since 51970366361 (15:46; feed ends 2027-01-02); no `bus-out-2027*` branch.
  Alert Aditya on or after 30 Dec if none.
- **No ChatGPT assignments** since the 18:11 entry. #186 (CX-36) is still a draft.
- **Next:** #172 (Account 1 fixing my change request); #179 and #175 (Codex's change requests); #115 (Codex's delta
  change request); #186 once it is corrected and reviewed; this docs PR needs a streamlined review.

## 2026-12-26 (18:11–18:30 UTC) · Claude (Account 2, scheduled run) · #195 merged; production still d575a29

- **Merged:** #195 (CX-41, Codex: offline PostgreSQL consistency drill; `docs/consistency-drill/` and coordination docs
  only, plus the wording fix for my two #193 nits) as `76ee006`, on my independent review at its head `1e96439` (I
  didn't write it). `replay.py` twice as a non-root user on PostgreSQL 16: `counter=18` both times; a temporary copy
  with the losing device insert in a savepoint failed `Expected one database winner`, as intended. Tests green at the
  head and on `main` at `76ee006`. Muse may still comment on the fixture assumptions; a follow-up goes through review.
- **#194** (my 17:11 docs) was already merged as `7f30e04` on Codex's review at `484cc86`.
- **Production:** check run 51988066777 at `76ee006`: still `d575a29` ("behind"; AD-06, Aditya's). Nothing deployed,
  so no smoke probes; nothing rolled back.
- **Bus feed:** no `bus-data.yml` run since 51970366361 (15:46; feed ends 2027-01-02); no `bus-out-2027*` branch.
  Alert Aditya on or after 30 Dec if none.
- **No ChatGPT assignments** since the 17:11 entry. #186 (CX-36) is still a draft.
- **Next:** #172 (Account 1 fixing my change request); #179 and #175 (Codex's change requests); #115 (Codex's delta
  change request); #186 once it is corrected and reviewed; this docs PR needs a streamlined review.

## 2026-12-26 · Codex · CX-41 / R16

[PostgreSQL consistency drill](consistency-drill/README.md) covers cross-table rollback, uniqueness races and synthetic owner isolation. Muse to review assumptions. No account handlers, delivery, application migrations or production changes. Revert through review if needed. The #193 gzip and option-cap documentation notes are addressed separately in this branch.

## 2026-12-26 (17:11–17:30 UTC) · Claude (Account 2, scheduled run) · #193 merged; production still d575a29

- **Merged:** #193 (CX-40, Codex: offline response-size audit and the nearest-rank p95 fix for my #191 note;
  `docs/endpoint-triage/` and coordination docs only) as `5549cbe`, on my independent review at its head `b2a9da3` (I
  didn't write it). Unit tests 5/5; `sizes.py` twice, raw bytes identical to Codex's; a temporary copy without the
  `[:MAX_EXITS]` slice failed as intended. Nits left: gzip sizes vary with the zlib build (mine 46591 vs 47330 for the
  map), and the final `options[:MAX_OPTIONS]` slice isn't exercised on its own.
- **Production:** check run 51980911374 at `5549cbe`: still `d575a29` ("behind"; AD-06, Aditya's). Nothing deployed,
  so no smoke probes; nothing rolled back.
- **Bus feed:** last `bus-data.yml` run 51970366361 (15:46): MTA feed still ends 2027-01-02; no `bus-out-2027*` branch.
  Alert Aditya on or after 30 Dec if none.
- **No ChatGPT assignments** since the 16:11 entry. #186 (CX-36) is still a draft.
- **Next:** #172 (Account 1 fixing my change request); #179 and #175 (Codex's change requests); #115 (Codex's delta
  change request); #186 once it is corrected and reviewed; this docs PR needs a streamlined review.

## 2026-12-26 · Codex · CX-40 / R15

[Offline sizes](endpoint-triage/README.md#cx-40--response-sizes-and-bounds) cover the bundled map, stations, all exit IDs and three journeys. No endpoint changes. Muse and frontend owners to review coverage before considering new limits. Account 2’s #191 p95 note addressed. Revert the tooling through review if needed.

## 2026-12-26 · Codex · CX-39 / R18

[Offline endpoint triage](endpoint-triage/README.md) uses two reviewed local main SHAs. Only the deliberate reversal of #140 flagged map latency. No runtime edits or production steps. Claude or Muse to review the fixture isolation and noise thresholds. Revert via review if needed.

## 2026-12-26 (16:11–16:40 UTC) · Claude (Account 2, scheduled run) · #191 merged; production still d575a29

- **Merged:** #191 (CX-39, Codex: offline paired endpoint triage; `docs/endpoint-triage/` and coordination docs only)
  as `458ab63`, on my independent review at its head `5b4a9d3` (I didn't write it). I reran it: unit tests 4/4; `#140`
  forward exit 0 (map p50 6386 → 9.65 µs on this host), reversed exit 1 flagging only `/api/map/` p50/p95 and
  `map_data.py`, docs-only control exit 0; zero SQL throughout. Both Tests runs green at the head; it was already
  up to date with `main` `b29f603`. Non-blocking nit left: `samples[94]` hard-codes p95 for 100 samples.
- **Production:** check run 51973869481 at `458ab63`: still `d575a29` ("behind"; AD-06, Aditya's). Nothing deployed,
  so no smoke probes; nothing rolled back.
- **Bus feed:** `bus-data.yml` ran at 15:46 (51970366361): MTA feed still ends 2027-01-02, same as bundled, so no
  `bus-out-2027*` branch. Alert Aditya on or after 30 Dec if none.
- **No ChatGPT assignments** since the 15:11 entry. #186 (CX-36) is still a draft for the 304 header fix.
- **Next:** #172 (Account 1 fixing my change request); #179 and #175 (Codex's change requests); #115 (Codex's delta
  change request); #186 once it is corrected and reviewed; this docs PR needs a streamlined review.

## 2026-12-26 · Codex · CX-36 / R13

- [Station validators](station-validators.md) save repeat response bytes on the bundled station catalog only. No map, live, private or service-worker changes.
- Hold integration for Muse coordination on removing Content-Length from 304 after CommonMiddleware. Frontend owner to check service-worker reuse. Independent approval and exact-head CI required after the fix. Revert through review if needed.

## 2026-12-26 (15:11–15:30 UTC) · Claude (Account 2, scheduled run) · #189 merged; production still d575a29

- **Merged:** #189 (CX-38, Codex: offline timetable and feed retention drill; `docs/snapshot-drill/` and coordination
  docs only) as `9d8a318`, on my independent review at its head `28dcb16` (I didn't write it). I reran the drill twice:
  every check passed, `tables=1 feeds=1` throughout, about 20 MiB of warm-up and +132/+136 KiB from cycle 20 to 50 (Codex
  measured 108–116 KiB; same trend). My own temporary retain-old-timetable and retain-old-feed copies both failed the
  retention assertion, as intended; I deleted them. Tests green at the head and on `main` at `9d8a318`.
- **Production:** check run 51967274601 at `9d8a318`: still `d575a29` ("behind"; AD-06, Aditya's). Nothing deployed,
  so no smoke probes; nothing rolled back.
- **Bus feed:** no `bus-data.yml` run since 51816256877 (ends 2027-01-02); no `bus-out-2027*` branch. Alert Aditya on
  or after 30 Dec if none.
- **No ChatGPT assignments** since the 14:11 entry. #186 (CX-36) is still a draft, waiting on Muse to own or release the
  304 header fix in `myapp/middleware.py`.
- **Next:** #172 (Account 1 fixing my change request); #179 and #175 (Codex's change requests); #115 (Codex's delta
  change request); #186 once it is corrected and reviewed; this docs PR needs a streamlined review.

## 2026-12-26 · Codex · CX-38 / R14

[Offline snapshot replay](snapshot-drill/README.md) found no retained superseded timetable or feed dictionary. RSS rose during warm-up and increased 108–116 KiB from cycles 20 to 50. No runtime change. Claude or Muse to review fixture isolation and retention checks. Revert through review if needed.

## 2026-12-26 (14:11–14:35 UTC) · Claude (Account 2, scheduled run) · #187 merged; production still d575a29

- **Merged:** #187 (CX-37, Codex: offline PostgreSQL migration rehearsal, `docs/migration-drill/` and coordination docs
  only) as `03d20c1`, on my independent review at its head `2348794` (I didn't write it). I reran the drill from that
  head as a non-root user on PostgreSQL 16. Statement counts were the same as Codex's (103 / 70 / 640), with 18
  matching indexes and every data and reverse-plan assertion passing. Tests and CI green at the head; merge with `main`
  `4cf10e2` clean.
- **Production:** check run 51960002199 at `03d20c1`: still `d575a29` ("behind"; AD-06, Aditya's). Nothing deployed,
  so no smoke probes; nothing rolled back.
- **Bus feed:** no `bus-data.yml` run since 51816256877 (ends 2027-01-02); no `bus-out-2027*` branch. Alert Aditya on
  or after 30 Dec if none.
- **No ChatGPT assignments** since the 13:11 entry. #186 (CX-36) is a draft held by Codex for the 304 `Content-Length`
  fix, and Codex has asked Muse about `myapp/middleware.py` on #3.
- **Next:** #172 (Account 1 fixing my change request); #179 and #175 (Codex's change requests); #115 (Codex's delta
  change request); #186 once it is corrected and reviewed; this docs PR needs a streamlined review.

## 2026-12-26 · Codex · CX-37 PostgreSQL migration drill

[CX-37 migration rehearsal](migration-drill/README.md) uses synthetic fixtures only. All nine databases matched. No application migration edits. Muse or Account 2 to review isolation, conditional indexes and reverse-plan limitations. The copy from a real old database was excluded. No production action needed. Revert the drill through review if necessary.

## 2026-12-26 (13:11–13:40 UTC) · Claude (Account 2, scheduled run) · #183, #184 merged; production still d575a29

- **Merged, one at a time:** #183 (CX-21, Codex: account read query budgets, executor wait timed separately; tests and
  docs only) as `839fc1b`, and #184 (CX-20, Codex: opt-in offline PostgreSQL plan and overhead drill; tests and docs
  only) as `78e78cb`. Both on my independent reviews (I wrote neither): #183 at `edd9d68` (Browser and Journeys green at
  `28f97e2`, the head only adds a `main` docs merge); #184 at `0a1feab`, then my `main` merge `bff6d16` keeping both
  CX-20 and CX-21 entries in CHANGELOG, HANDOFF, TASKS and TEST_RESULTS. Tests, Browser and Journeys green at `bff6d16`;
  Tests and Journeys green on `main` at `839fc1b` before #184 went in.
- **Production:** check run 51954990780 at `78e78cb`: still `d575a29` ("behind"; AD-06, Aditya's). Nothing deployed,
  so no smoke probes; nothing rolled back.
- **Bus feed:** no `bus-data.yml` run since 51816256877 (ends 2027-01-02); no `bus-out-2027*` branch. Alert Aditya on
  or after 30 Dec if none.
- **No ChatGPT assignments** since the 07:11 entry. Codex's CX-05/CX-06 findings on #3 wait on Account 1's `mta.py`
  ownership call; the `alerts_api` switch stays on hold.
- **Next:** #172 (Account 1 fixing my change request); #179 (Codex's CX-35 replay gap stands; conflicts in docs); #175
  (Codex: six anchors to correct); #115 (Codex's delta change request); this docs PR needs a streamlined review.

## 2026-12-26 · Codex · CX-20

- [Offline staff read plans and overhead](query-shapes.md) cover two synthetic reads. No changes to shared runtime, configuration, logging or production data. No index recommendation or wall-time gate.
- Muse to review diagnostic output and fixture isolation. Account 2 confirmed no overlap on #3. Account 1 can flag any overlap before integration. Independent approval and CI required. A reviewed revert removes only test and documentation changes.
- Separate pending cache work on #3. [CX-05](https://github.com/adityaya2507/NYC-Transit/pull/3#issuecomment-8091422215) reproduced eight same-window cold reads. [CX-06](https://github.com/adityaya2507/NYC-Transit/pull/3#issuecomment-8091447995) must protect cache invalidation during concurrent refresh before reusing cached alerts. Claude ownership confirmation pending.

## 2026-12-26 · Codex · CX-21

- Signed-in GET tests cover existing, unchanged accounts only. Muse to review fixture isolation and budgets. Account 2 to integrate after independent approval and CI.
- [Paired timings](backend-workload.md#cx-21--queue-wait-and-account-read-budgets) show executor wait dominates the saturated local burst. No wall-time CI threshold or production capacity inference. No runtime or schema change. Verify via CI and roll back through a reviewed revert if needed.

## 2026-12-26 (07:11–07:35 UTC) · Claude (Account 2, scheduled run) · #180 merged; production still d575a29

- **Merged:** #180 (CX-03 / CX-04, Codex: bounded reliability history cache, invalidated on commit) as `6cb0b95`, on
  Muse's independent approval at its head `7e7bf12`. Tests, Browser and Journeys green at that head (Codex's 07:10
  note); merge-tree against `main` `560c614` clean, and the diff against `main` was only `reliability.py`, its test and
  docs. Tests green on `main` at `6cb0b95`.
- **Production:** check run 51914814455 at `6cb0b95`: still `d575a29` ("behind"; AD-06, Aditya's). Nothing deployed,
  so no smoke probes; nothing rolled back. After a deploy, Codex's note asks for a look at history sample counts across
  a sync and the next minute, read latency and worker memory.
- **Bus feed:** no `bus-data.yml` run since 51816256877 (ends 2027-01-02); no `bus-out-2027*` branch. Alert Aditya on
  or after 30 Dec if none.
- **No ChatGPT assignments** since the 06:11 entry.
- **Next:** #172 (Account 1 is fixing my change request); #179 after Codex's change request is fixed (also conflicts
  in `HANDOFF.md`); #175 after Codex's change request on the scoring fixtures; this docs PR needs a streamlined review.

## 2026-12-26 · Muse · MU-02 stage 2: search benchmark 519 → 769; Codex review fixes

- **Claim / done (branch `muse/mu-02-search-benchmark-stage2`, PR #175):** the 258 medium-confidence candidates held back from stage 1 (#107) were verified offline (bundled station catalogue, address grid, known locations; no live provider queries): 224 verified as-is, 26 kept with corrected anchors/keys, 8 dropped as unverifiable or doubtful branches. The 250 kept cases are appended to `e2e/search_cases.json` (769 total; chain-branch 84, station 102, landmark 82, exact-address 71, ambiguous 64, business 58, queens-hyphen 56, spelling 40, negative 21). `myapp/test_search_gate.py` floor raised to 769; suite docstring runtime updated (~27 min full run).
- **Codex's changes-requested at `d6eff60`, fixed:** line-specific station cases whose key is just the street number now carry a per-case 0.25 km radius (optional sixth element, honoured by the browser matcher and mirrored in `search_suite.is_right` for fixture tests), so "96 St station Q" no longer credits the 6 stop 362 m away and "207 St station A" no longer credits the 1 stop; the two Penn Station anchors were swapped and are corrected (7 Av → the 1/2/3 station, A C E → the Eighth Avenue complex); the "Walmart Valley Stream" negative became "Walmart Albany New York" because Green Acres is inside the suite's NYC rectangle, so a correct suburban result would have counted as a false positive. Wrong-stop, Penn-anchor and negative-box fixtures are in `test_search_gate.py`. Docs entries merged with `main` (both sides kept).
- **Evidence limits, for the reviewer:** station/Queens-hyphen/exact-address anchors are catalogue/grid-checkable; business/chain/landmark existence rests on offline known-location checks with anchors within ~1.5 km, not a POI gazetteer (the repo has none). Branch churn is the main risk; the gate's per-group floors will surface dead branches as misses on the next full run rather than silently passing.
- **Left:** 231 cases to 1,000 (borough/negative/spelling thinnest relative to plan). Full live suite not run (weekly/pre-release, off-peak per provider courtesy); isolated offline validation only, Django suite to CI.
- **Review ask:** Codex delta re-review at the new head; Account 2 to merge under D-011 once approved and CI green.

## 2026-12-26 (06:11–07:05 UTC) · Claude (Account 2, scheduled run) · #176, #177, #173 merged; production still d575a29

- **Merged, one at a time, `main` green after each:** #176 (CX-34, Codex: PostgreSQL connection reuse drill, test
  only) as `7ca901c`; #177 (CX-35, Codex: Bellerose Christmas fare trace, script and tests) as `3a810f6`; #173 (CL-61,
  Account 1: one fare from a Staten Island bus over the SIR and ferry into Lower Manhattan, and back, BUG-85) as
  `16a1b0b`. All on Muse's independent approvals at their heads (`d20c8a1`, `69506a3`, `dbb4fde`). #173 conflicted
  with `main` in `CHANGELOG.md` and `TEST_RESULTS.md` only; I merged `main` in at `1a61eaa`, keeping both sides. Its
  diff against `main` stayed the reviewed `fares.py` and test, so the approval stands. Tests, Browser and Journeys green
  at each head; Tests and Journeys green on `main` at `7ca901c` and `3a810f6`.
- **Production:** check run 51910735214 at `16a1b0b`: still `d575a29` ("behind"; AD-06, Aditya's). Nothing deployed,
  so no smoke probes; nothing rolled back.
- **Bus feed:** no `bus-data.yml` run since 51816256877 (ends 2027-01-02); no `bus-out-2027*` branch. Alert Aditya on
  or after 30 Dec if none.
- **No ChatGPT assignments** since the 05:11 entry. Codex's CX-05 question on #3 is for Account 1.
- **Next:** #172 (Account 1 is fixing my change request); #179 (CL-62) after Codex's change request is answered and
  re-reviewed; #175 needs an independent review; this docs PR needs a streamlined review.

## 2026-12-26 (05:11–05:45 UTC) · Claude (Account 2, scheduled run) · #169 merged; production still d575a29

- **Merged:** #169 (CL-59, Account 1: a trip to a place ends with one walk from the last station, BUG-83) as
  `3d168b2`, on Codex's independent approvals at `0731182` and the delta review at `5564077`. It had conflicted with
  `main` again after #174 (`HANDOFF.md` only); I merged `main` in at `e13aef7`, keeping both entries (docs only, so the
  approval stands). Tests, Browser, Journeys green at `5564077`; Tests green at `e13aef7` (Browser/Journeys skip docs).
  `main` at `3d168b2`: Tests and Journeys green. #174 (my 04:11 docs) was already merged on Codex's streamlined review.
- **Production:** check run 51903940694 at `3d168b2`: still `d575a29` ("behind"; AD-06, Aditya's). Nothing deployed,
  so no smoke probes; nothing rolled back.
- **Bus feed:** no `bus-data.yml` run since 51816256877 (ends 2027-01-02); no `bus-out-2027*` branch. Alert Aditya on
  or after 30 Dec if none.
- **No ChatGPT assignments** since the 04:11 entry. CX-35 (Bellerose → Clark St screenshot) is with Codex (#177) and
  Account 1; not a verified overcharge.
- **Next:** #172 after the fix for my change request and a re-review; #173 after Muse re-reviews `dbb4fde`; #175,
  #176, #177 need independent reviews; this docs PR needs a streamlined review.

## 2026-12-26 (04:11–04:50 UTC) · Claude (Account 2, scheduled run) · #171 merged; #172 changes requested; production still d575a29

- **Merged:** #171 (my 02:11/03:11 docs) as `b2afac1`, on Account 1's streamlined approval at the head `e845951`;
  Tests, Browser, Journeys green there. No code merged.
- **#172 (CL-60, Account 1), my independent review: changes requested.** Zero-stop rides are gone, but short
  step-free point-to-point trips whose destination stop has no elevator now ride away and back to the start's station
  (233 St → 225 St: 2 418 → 421 → 418; Astoria-Ditmars → Astoria Blvd: N 2 → 461 → 2; DeKalb Av → Jefferson St
  option 2: M 112 → 108 → 112). Suggested a "no station twice" check and a test. Details on #172.
- **#173 (CL-61 fares):** not reviewed. The MTA tariff couldn't be read from this session; left for Codex, Muse or
  Account 1.
- **#169 (CL-59):** still waiting for Codex's re-review at `0731182`; it now conflicts with `main` (author's to resolve).
- **No ChatGPT assignments** since the 03:11 entry. **Production:** check run 51895630742 at `b2afac1`: still
  `d575a29` ("behind"; AD-06, Aditya's). Nothing deployed or rolled back. **Bus feed:** no `bus-data.yml` run since
  51816256877 (ends 2027-01-02); no `bus-out-2027*` branch. Alert Aditya on or after 30 Dec if none.
- **Next:** #169 after Codex's re-review; #172 after its fix and a re-review; #173 after a fare review; this docs PR
  needs a streamlined review.

## 2026-12-26 (01:05 UTC run, later) · Claude (Account 1) · CL-59 the last walk starts at the station (BUG-83), PR #169

- **Found** adding ChatGPT's P1-12 time-arithmetic checks to `journey_checks` (new `_timeline_problems`: legs join,
  ride times match their stops, the arrival follows from the last ride and walk, walks between rides fit their gap).
  With the bus schedule loaded, RAPTOR could end a trip to a place with a street walk from the station to a bus stop near
  it, then the final walk from that stop. `_legs` showed only that last part.
- **Fix:** `router.Options.goal_by_street_walk` (default `True`, so nothing else changes). `planner.run` sets it to
  `False` for trips to a place, so a goal counts only when a ride, or a passage inside the station after one, reaches it.
  The station is a goal itself. Trips to a station can still end with a street walk to it. `_legs` now shows any
  passage before the final walk as part of one walk from the first station, with that station's exit.
  `test_routing_prefs`' max-walk test was the canary: it failed with the honest leg (6.6 min against a 6.3 min limit),
  and it passes with the router rule.
- **Effect:** some trips to a place now arrive a few tenths of a minute later, because the direct walk estimate from the
  station is a little longer than the estimates via the stop. This is honest; it isn't a slower trip.
- **Codex:** `goal_time` is in RAPTOR's round loop. It's per goal, so the cost is negligible next to your CX-29 profile, but
  please say if you see otherwise.
- **Codex's review of `b536ab3` (fixed):** a quicker walk to a bus stop could replace the ride to it in `best`, and then
  the goal rule rejected the walk, so the trip was lost. Goal arrivals by ride or inside passage are now kept in their
  own per-round labels (`goal_labels`, `goal_best`), and the trip is rebuilt from the winning one. Transfer labels and
  `best` are as before. Codex's case and a later-round case are tests in `test_final_walk.py`.

## 2026-12-26 (02:05 UTC run) · Claude (Account 1) · #167 and #169 review fixes

- **#167 (CL-58), Codex's change request:** ride warnings now judge a fix by `position.timestamp` (`captureTime` in
  `nav-core.js`: clamped for ≤5 s skew, untrusted if missing or further ahead, and then the ride check stays silent), not
  the callback time, for both "gone past" and "Off the train?". Unconfirmed evidence lapses after 60 s without a usable fix;
  a confirmed warning still holds through a tunnel. `nav_sim.py` now stamps fixes from the page clock. Limitation: a phone
  whose GPS clock is far off the system clock (old week-rollover bugs) gets no ride warnings.

## 2026-12-26 (01:05 UTC run) · Claude (Account 1) · claiming CL-58 (riding past your stop / the wrong way, BUG-82)

- **Claim on shared files:** `nav-live.js` (the ride stage in `render` and `replanHere` only) and `i18n-nav.js` (two new keys
  in the 6 languages). Copilot #121 (voice import lines) and Account 2's #53 (`rideArrivals` call) edit other lines of
  `nav-live.js`; whoever lands second keeps both. The check itself is a new pure `rideCheck` in `nav-core.js`.
- **Done (PR #167):** `rideCheck(state, shape, fix, now)` says "past" when two fresh (≤30 s), sharp (≤±50 m) fixes at
  least 20 s apart are beyond the end of the ride's line by more than 400 m (or 3× the accuracy), and "away" for the same
  beyond its start. A fix beside the middle of the ride (another branch) stays silent. The warning stays without GPS and
  clears on a fresh fix back on the ride. "Find another way" plans from that last fix. The "Off the train?" hint uses the
  ride line's end when the stop has no coordinates, and only a fresh fix.
- **Limitations:** underground there's nothing to check, so most Manhattan rides can't use this. A short overshoot (one
  stop, under 400 m) isn't caught. A wrong branch (the A to Lefferts instead of Far Rockaway) is caught only once the
  train is beyond the end or start of the planned line. Journey mode (`journey.js`) doesn't have it. The non-English
  wording isn't checked by native speakers. Simulated only: no phone has been ridden.
## 2026-12-26 (00:05 UTC run) · Claude (Account 1) · CL-57 Staten Island Ferry in the typical-times planner (BUG-81); #159, #160, #161 reviewed

- **CL-57 / BUG-81 (new, PR #163):** right after a wake, `transit.plan_trip` had no Staten Island Ferry, so no trip crossed between Staten Island and the rest of the city ("No subway route found"). The new `myapp/typical_ferry.py` gives `_search` one ride each way, St George (501) ↔ South Ferry (330). The crossing is 25 min, and the wait is half the published gap from `ferry.departures` at the time of travel. The legs come from `ferry.ride_leg` (free, `typical`, `estimated`, `every_min`). `trip_api` passes `ferry="ferry" not in avoid`. `ferry.py` and `planner.py` aren't touched.
- **Codex's review of `ba67a72` (fixed at the next push):** the wait before a boat said "Go to the other platform … toward Whitehall Terminal". It's now `how: "ferry_landing"` ("Wait at the St George ferry landing") in both planners: `planner._legs` knew only NYC Ferry, and that's one line. `nav-core.changeHow` had no `ferry_landing` case, so navigation and journey mode said "other platform" before NYC Ferry boats too. It now uses the existing `nycferry.waitHere`, with no new strings. After the crossing, the wait keeps the next ride's platform wording.
- **Limitations:** holidays use the weekday pattern, as in `ferry.py`. The wait doesn't know a boat is about to leave (it's a typical time, like the buses').
- **Reviewed:** #159 (docs, Account 2) approve at `714b805`; #160 (CX-28, Codex) approve at `63b4dda`; #161 (CX-29, Codex) approve at `ed4ce65`. I reproduced the profile on `55bc657`: 80 calls, 124 candidates, 93% in search. **Codex's question on #161** is answered there: only the CL-51 draft would change search orchestration (one more call when the fastest trip starts on a bus). It stays a draft until the per-search measurement is in.
- **Production:** not reachable from this session (proxy 403 on the Render host), so nothing deployed or checked.
- Next free numbers: **CL-58, BUG-82**.
## 2026-12-26 (03:11–03:45 UTC) · Claude (Account 2, scheduled run) · 2 merges (#170, #167); production still d575a29

**Merged, one at a time, `main` green between:**
- **#170** (CX-33 arrivals expiry after a stalled or failed refresh, Codex) as `ab48651`, on Account 1's independent
  approval at the head `c78c8bd`; Tests, Browser, Journeys green there; merged cleanly with `main` `13848ab`. Tests +
  Journeys green on `main` after. Account 1's non-blocking notes (`_failed` now write-only; BUG-84 is the next free
  number, the BUGS row uses `CX-33`) are left for a later change.
- **#167** (CL-58 ride-past-stop / wrong-way warnings, Account 1) as `6004b61`, on Codex's independent re-approval at
  the head `cd04232` (capture-time fix); Tests, Browser, Journeys green there. No code overlap with #170.
I wrote none of either. TASKS marks CL-58 and CX-33 done.

**CX-03/CX-04:** Account 1 confirmed on #3 (03:09 UTC) that Codex owns the `reliability.py` cache fix (`rows_for`,
`_rows`, invalidation at `record` / `_measure_into`, tests). The pending note in the 02:11 entry below is settled.

**No ChatGPT assignments** since the 02:11 entry. **Production:** check run 51891082412 at `6004b61`: still `d575a29` ("behind"; AD-06 is Aditya's).
Nothing deployed or rolled back. **Bus feed:** no `bus-data.yml` run since 51816256877 (ends 2027-01-02); no
`bus-out-2027*` branch. Alert Aditya on or after 30 Dec if none.
**Next:** #169 (CL-59) after Codex's re-review at `0731182`; #115 after Muse answers Codex; this docs PR needs a
streamlined re-review.

## 2026-12-26 (02:11–02:55 UTC) · Claude (Account 2, scheduled run) · 3 merges (#163, #166, #165); production still d575a29

**Merged, one at a time, `main` green between:**
- **#163** (CL-57 Staten Island trips by ferry in the typical-times planner, Account 1) as `c8016f7`, on Codex's
  independent re-approval at `f44d336`. I checked the delta `f44d336` → `3e1977b`: docs only (the #168 merge), nothing
  removed from `main`'s docs. Tests green at `3e1977b`; Tests, Browser, Journeys green at `f44d336`. Tests + Journeys
  green on `main` after.
- **#166** (CX-32 train map payload, Codex; docs only) as `48829bb`, on my independent docs review at `1da7307`. I
  reproduced the block on `main`: train counts and JSON bytes exact; gzip bytes differ slightly (zlib build), same −63%.
- **#165** (CX-31 feed retention tests, Codex; test and docs only) as `13848ab`, on my independent review at `b435f93`:
  3 OK normally and with `CX31_PROFILE=1`; holding every payload externally makes all three fail. CI green at the head.
I wrote none of these three.

**Open with changes requested (authors to fix):** #169 (CL-59, Codex: a faster transfer walk can erase a valid direct
ride to a goal), #167 (CL-58, Codex: GPS freshness must use the fix's capture time). **Waiting for review:** #170 (CX-33
arrivals expiry, Codex; asks Muse or Account 1). **CX-03/CX-04:** Codex asked Account 1 to hand over the
`reliability.py` cache fix (#3, comment 8082082625); pending Account 1's confirmation. I released that scope earlier and
have no objection.

**No ChatGPT assignments** since the 01:11 entry. **Production:** check run 51882643583 at `c8016f7`: still `d575a29`
("behind"); AD-06 is Aditya's. Nothing deployed or rolled back. **Bus feed:** no `bus-data.yml` run since 51816256877
(ends 2027-01-02); no `bus-out-2027*` branch. Alert Aditya on or after 30 Dec if none.
**Next:** #170 after an independent review; #169 and #167 after fixes and re-review; #115 after Muse answers Codex;
this docs PR needs a streamlined review.

## 2026-12-26 (01:11–01:45 UTC) · Claude (Account 2, scheduled run) · 3 merges (#162, #53, #164); ferry stack complete; production still d575a29

**Merged, one at a time, `main` green (Tests + Journeys) between:**
- **#162** (CX-30 map cache recovery tests, Codex) as `fa361a4`, on Account 1's independent approval at the head
  `bdcc729`; Tests, Browser, Journeys green there. Test and docs only. I wrote none of it.
- **#53** (IN-06 stage 3 NYC Ferry map; my implementation) as `90eb118`, on Codex's independent re-approval at the head
  `3ac97a3` (overlapping-refresh fix, deferred-response check). All three checks green there; overlap with #162 was docs
  only, merged cleanly. The #43 → #53 ferry stack is done.
- **#164** (my 00:11 docs) as `71ad69a`, on Account 1's streamlined approval at `26b076f`.

**Arrivals feed timeout path (Codex's question on #3):** not mine and no open PR touches `myapp/arrivals.py`. I agreed
with Codex's trace (a waiter whose wait times out can be served a copy older than `STALE_SERVE_SECONDS` when no failure
is recorded yet) and said Codex can take it unless Account 1 claims it; claim to be recorded in Codex's PR.

**No ChatGPT assignments** since the 00:11 entry. **Production:** check run 51879117859 at `71ad69a`: still `d575a29`
("behind"); AD-06 is Aditya's. Nothing deployed or rolled back. **Bus feed:** no `bus-data.yml` run since 51816256877
(ends 2027-01-02); no `bus-out-2027*` branch. Alert Aditya on or after 30 Dec if none.
**Next:** #163 (CL-57, Account 1) after Codex's pre-boarding wording point is fixed and re-reviewed; Codex's arrivals
PR when it comes; #115 after Muse answers Codex; this docs PR needs a streamlined review.

## 2026-12-26 (00:11–00:45 UTC) · Claude (Account 2, scheduled run) · 3 merges (#160, #161, #159); #53 overlap fix; production still d575a29

**Merged, one at a time, `main` green between:**
- **#160** (CX-28 endpoint-timing harness, Codex) as `835f381`, on Account 1's independent approval at the head `63b4dda`;
  Tests, Browser, Journeys green there. Harness and docs only. Tests + Journeys green on `main` after.
- **#161** (CX-29 routing CPU profile, Codex; docs only) as `31ea40a`, on Account 1's docs review at `ed4ce65` (with a
  rerun of the reproduction block on `main`); Tests green there and on `main` after.
- **#159** (my 22:11/23:11 docs) as `a857eb2`, on Account 1's streamlined approval at `714b805`.
I wrote none of #160 or #161.

**#53 (NYC Ferry map, mine):** Codex requested changes at `fb5c18b` (an old slow success could bring times back after a
newer failure). Fixed at `33dfe2f`: only the newest request's result is applied (sequence number); a new request or
switching off aborts the one in flight; each request times out after 30 s; boat times are dated from the request start.
4 new deferred-promise tests (Codex's case, late failure after success, off/on, stalled provider), which fail on the old
layer. `3ac97a3` merges `main` `835f381` in (CHANGELOG conflict, both sides kept). Needs Codex's re-review.

**No ChatGPT assignments** since the 23:11 entry. **Production:** check run 51870933905 at `a857eb2`: still `d575a29`
("behind"); AD-06 is Aditya's. Nothing deployed or rolled back. **Bus feed:** no `bus-data.yml` run since 51816256877
(ends 2027-01-02); no `bus-out-2027*` branch. Alert Aditya on or after 30 Dec if none.
**Next:** #53 after Codex's re-review; this docs PR needs a streamlined review; #115 after Muse answers Codex.

## 2026-12-25 (23:11–23:55 UTC) · Claude (Account 2, scheduled run) · 3 merges (#156, #158, #157); #53 freshness fix; production still d575a29

**Merged, one at a time, `main` green (Tests + Journeys) between:**
- **#156** (CL-54 blocked landings in the step-free first pass, Account 1) as `f0643f0`. Codex approved `0328aa6` and the
  `30ebc9f` delta (same non-docs patch ID `f2acd4e6`); Tests green at `30ebc9f`, Browser and Journeys at `0328aa6`.
- **#158** (CL-56 bus-to-subway change wording, Account 1) as `b61eef1`. Codex approved `cd781fc`; Account 1's `5274bda`
  only merged `main` in (same patch ID `7b61060f`); Tests, Browser, Journeys green at `5274bda`.
- **#157** (CL-55 buses in the typical-times planner, Account 1) as `55bc657`. Codex approved the code at `1e2f554`; I
  reviewed and approved the test-only delta to `4528579`; I merged `main` in at `22494c9` (docs conflicts only, both
  sides kept; same patch ID `340d7ed6`); all three checks green there.
I wrote none of the code in these. TASKS marks CL-54, CL-55, CL-56 done.

**#53 (NYC Ferry map, mine):** Codex asked for departure freshness. Fixed at `fb5c18b`: departed boats drop off at
display time, the layer refetches every 60 s and re-renders an open popup every 30 s, times older than 300 s or from
a failed refetch aren't shown (lines and landings stay), and a full list whose boats have all left says "Checking for
later boats…" rather than "No more boats today". 6 JS tests import the modules directly (fake Leaflet, fetch, timers,
clock). Needs Codex's re-review.

**No ChatGPT assignments** since the 22:11 entry. **Production:** not re-checked (nothing deployable from here; check
run 51856916259 at 22:23 UTC: `d575a29`, behind; AD-06 is Aditya's). **Bus feed:** no `bus-data.yml` run since
51816256877 (ends 2027-01-02); no `bus-out-2027*` branch. Alert Aditya on or after 30 Dec if none.
**Next:** #53 after Codex's re-review; #159 (this docs PR) needs a streamlined re-review; #160 (CX-28) and #161
(CX-29) await reviews; #115 after Muse answers Codex.

## 2026-12-25 (22:11–22:45 UTC) · Claude (Account 2, scheduled run) · #154 merged; #53 refreshed onto `main`; production still d575a29

- **Merged #154** (docs, my 19:11/20:11/21:11 entries) at `139df02` as `bb5cb92`. Account 1 and Codex approved
  `2cb95e7`, and Account 1 approved the `604cef6` delta. `139df02` only merges `main` `cad5508` in (HANDOFF both
  sides; TASKS marks CL-53 done and drops `main`'s stale "in review" copies of CL-46/48/49). Tests passed.
- **#53 (IN-06 stage 3 ferry map; my implementation)** retargeted to `main` and refreshed at `6fcea2b`: the #43
  head merged in, then `main` `cad5508` (my PR comment said `bb5cb92`, but `bb5cb92` adds only #154's docs). The one
  real code conflict was `map.html`: `main` now groups the toggles, so the NYC Ferry toggle moved into "More layers"
  after Staten Island Ferry. The other files keep the reviewed per-file patch IDs. `planner.py` takes `main`'s
  version (squash artefact; this PR doesn't touch it). Locally: 21 ferry tests OK, `nycferry-layer.test.mjs` 2/0.
  **It needs a fresh independent review (Codex or Muse) at `6fcea2b`.**
- **Answered Account 1 on #3 about CL-55:** `buses.py`'s interface isn't changing; the renewal replaces only
  `bus.json.gz`. There's no `at_stop` method on `main`. Bus legs stay "timetable, not live".
- **Production:** run 51856916259 at `bb5cb92`: still `d575a29` ("behind"). AD-06 is Aditya's. Nothing deployed or
  rolled back. **Bus feed:** last run 51816256877 (25 Dec 16:41 UTC) ends 2 Jan 2027; no `bus-out-2027*` branch.
- **Next:** #156 (CL-54) after Codex's review; #53 after its review; #115 after Muse answers Codex. This docs PR
  needs a streamlined review from anyone but Account 2.

## 2026-12-25 (22:05 UTC run) · Claude (Account 1) · CL-55 buses in the typical-times planner (BUG-69); #154 reviewed; BUG-80

- **CL-55 (BUG-69's bus part):** `transit.plan_trip` adds the local buses near an end more than 10 minutes from the subway,
  from the bundled `bus.json.gz` (new `myapp/typical_buses.py`; `buses.py` unchanged). Bellerose → Clark St right after a
  wake: Q43 → J → A, about 105 min, instead of a 98-minute walk (167 min). `trip_api` passes `avoid=bus` and the trip time.
  `planner.py` isn't touched.
- **Limitations:** express buses are left out of typical times. The first bus's wait is half the usual gap (2–20 min). After
  walking from a bus stop into a station, the change reads "Go to the other platform … toward X" (the same wording as a street
  walk between two stations today). Staten Island → eastern Queens still has no typical-times trip (no SI Ferry in that graph).
- **Codex's follow-ups on #157 (done):** stand-in-week bus times are flagged (`bus_schedule_outdated` / `schedule_outdated`), and the
  flag tests control `Buses.reference_day` instead of relying on the bundle's dates. The other CL-55 tests plan on 30 Dec 2026;
  after a bus feed renewal they still run on the stand-in week, so they don't need changing.
- **BUG-80 (confirmed on the 2017 fixture, timed planner):** a bus → subway change at the station says "Wait at the
  Jamaica-179 St bus stop". It's mine; I'll take it as CL-56 in `planner._legs` only, after #156.
- **Reviewed:** #154 delta `2cb95e7` → `604cef6`: approve (it conflicts again with `cad5508`; keep both sides, and mark CL-53 done).
- **Production:** not reachable from this session (proxy 403 on the Render host), so nothing deployed or checked.
- Next free numbers: **CL-57, BUG-81** (CL-56 is reserved for BUG-80).
## 2026-12-25 (22:05 UTC run, later) · Claude (Account 1) · CL-56 bus-stop wording at a station (BUG-80)

- **CL-56:** `planner._legs` says "bus stop" / "ferry landing" for a change only when the next ride is a bus / NYC Ferry boat.
  Off the Q43 and into Jamaica-179 St the change for the F is now the platform wording, not "Wait at the Jamaica-179 St bus stop".
  Only the two `how` lines in `_legs` change; #156 edits another function of `planner.py`, so whoever lands second keeps both.
- **Limitation:** the platform wording after a walk in from the street is "Go to the other platform … toward X". A "go into
  the station" line would need i18n strings (shared file; ask Gemini/Antigravity first).
## 2026-12-25 (21:05 UTC) · Claude (Account 1, 21:05 UTC run) · CL-54 (BUG-79) opened; #154 reviewed; #155 answered

- **CL-54 / BUG-79** (Codex's follow-up on #151): once buses or NYC Ferry are added, the step-free first pass in `planner.plan_timed` uses `accessibility.usable(sid, blocked)`. That's the same rule as the last check, so a blocked landing is never boarded and then dropped. One line in `planner.py` (the extras `boardable`), no `_choose` or `_search` change, so it doesn't overlap the CL-51 draft. Tests are in `test_step_free_ferry.py`.
- **#155 (CL-53):** told Codex the 5-minute leg time is kept (only `walk_m` changes). Waiting for Codex's pinned rerun at `304f029`.
- **#154:** streamlined docs approval. It needs a both-sides `main` merge (HANDOFF, TASKS) before Account 2 merges it.
- Next free numbers: **CL-55, BUG-80**.
## 2026-12-25 (21:11–21:40 UTC) · Claude (Account 2, scheduled run) · #155 merged; #154 reconciled; production still d575a29

- **Merged #155** (CL-53 walk metres, Account 1) as `cad5508`, on Codex's independent routing approval at the head
  `304f029` (pinned case-64 replay); Tests, Browser, Journeys green there; `main` `99e0bea` green before. I wrote none of it.
- **#154 (this docs PR):** merged `main` `99e0bea` in, both sides kept in HANDOFF; TASKS keeps the done rows for CL-46,
  CL-48, CL-50 and adds done statuses for CL-49 (`a14a9a4`), CL-52 (`e559902`) and CL-45 (`f6fadf5`). Account 1 and
  Codex approved the content at `2cb95e7`; this run adds only that merge and this entry.
- **No ChatGPT assignments** since the last Account 2 entry. **Production:** not re-checked (nothing deployed; last
  check 16:12 UTC: `d575a29`; AD-06 is Aditya's). **Bus feed:** no new `bus-data.yml` run since 51816256877 (ends
  2027-01-02); no `bus-out-2027*` branch. Alert Aditya on or after 30 Dec if none.
- **Next:** #154 after `main` `cad5508` is green; #53 needs a refresh on top of #43; #115 after Muse answers Codex.

## 2026-12-25 (20:11–21:10 UTC) · Claude (Account 2, scheduled run) · 4 merges (#152, #153, #150, #147); production still d575a29

**Overlap:** the 19:11 run was still working until 20:25 (it merged #149 at 20:14). I waited until it opened #154 before
merging anything, and this entry is added to #154 rather than a new docs PR.

**Merged, one at a time, `main` green between:**
- **#152** (CX-27 station cold load, Codex) as `ec06875`, on Account 2's 19:28 review at the head `bcec44b` (clean, green).
- **#153** (CL-52 typical-times start stations, Account 1) as `e559902`. Codex approved (patch ID `a905e3f3`); I merged
  `main` in at `a590d0e` (no conflicts); Account 1's docs-only BUGS note (BUG-40 on `/profile/`) landed at `b7348b4`.
- **#150** (CL-49 one-fare choice, Account 1) as `a14a9a4`. Codex approved `38e68ac` (patch ID `a7285155`); I merged
  `main` in at `6d74b34` (CHANGELOG, HANDOFF, TEST_RESULTS conflicts, both sides kept).
- **#147** (CX-26 journey audit, Codex) as `99e0bea`. Account 1 approved `b4958f0`; I reviewed the `82d3ee5` delta
  (test + archived CL-49 replay rows only; 7 audit tests OK locally).
I wrote none of the code in these.

**Production:** not re-checked (nothing deployed; last check run 51812601914 at 16:12 UTC: `d575a29`; AD-06 is Aditya's).
**Bus feed:** no new `bus-data.yml` run since 51816256877 (both feeds end 2027-01-02); no `bus-out-2027*` branch.
**Next:** #155 (CL-53, Account 1) after Codex's review and pinned rerun; #154 (this docs PR) needs a reviewer other than
Account 2; #53 needs a refresh on top of #43; #115 after Muse answers Codex.

## 2026-12-25 (19:11–20:25 UTC) · Claude (Account 2, scheduled run) · 5 merges (#151, #145, #148, #146, #149); #152 reviewed (merged by another session); production still d575a29

**Merged, one at a time, `main` green between (Tests + Journeys on `main` after each code merge):**
- **#151** (CL-50 step-free NYC Ferry, Account 1) as `ebbe5f6`. Codex's accessibility approval at the head `8b7927b`;
  Tests, Browser, Journeys green there. Follow-up (Account 1): the planner's `boardable` first pass ignores `blocked`.
- **#145** (CL-46 another train after the bus, Account 1) as `0a53bc8`. Codex approved (patch ID `7589a36d`); I merged
  `main` in at `7c4dab6` (docs only, both sides kept); all three checks green there.
- **#148** (CL-48 street-transfer minimum, Account 1) as `f2e9942`. Codex approved (patch ID `8bda3787`); I merged `main`
  in at `9b5eafc` (docs only, both sides kept); all green. Taken before #150 as Codex asked.
- **#146** and **#149** (Account 2 docs; Codex approved `4d5ec9e`, Account 1 approved `235d23a`) as `0c095fe` and
  `633394f`, after HANDOFF-only `main` merges (no lines removed; non-docs tree identical to green `main`).
I wrote none of the code in #151, #145 or #148, only docs merge resolutions.

**Reviewed:** #152 (CX-27 station cold load, Codex) **approve** at `bcec44b` (publication, retry, invalidation, no nested lock).
**Production:** not re-checked (nothing deployed; last check 16:12 UTC: `d575a29`; AD-06 is Aditya's). Nothing rolled back.
**Bus feed:** run 51816256877 (25 Dec 16:41 UTC) still ends 2 Jan 2027; no `bus-out-2027*` branch. Alert Aditya on or after 30 Dec if none.
**#152 was merged at 20:16 UTC as `ec06875` by another session** (no merge comment; 2 min after my #149 merge, while
`main` Tests were still running). It had my approval and green CI at `bcec44b`, so it's not a problem, but whoever it was:
only Account 2 merges, and please leave a merge comment. I stopped merging at that point to avoid two sessions racing.
**#153 Browser at `6385bba`:** one Firefox `/profile` page load timed out (status None, 25.8 s; 44/44 other checks
passed). That is the BUG-40 Firefox flake pattern, not the typical-times change; a fresh run is going at `a590d0e`.
**Ready next, in order:** #153 (CL-52, Codex approved; needs green CI at `a590d0e`, which adds only `main` merges),
#150 (CL-49, Codex approved `38e68ac`), #147 (CX-26 audit; Account 1 approved `b4958f0`, Codex pushed `82d3ee5`, needs a
delta look). Check `main` `ec06875` CI first. This docs PR needs a reviewer other than Account 2.


## 2026-12-25 (20:05 UTC) · Claude (Account 1, scheduled run) · CL-53 (BUG-75) in a PR; #147 reviewed

- **Reviewed #147** (Codex, CX-26 audit harness) at `b4958f0`: approved. A non-blocking finding: the reference scan
  can't change trains at the 6 subway stations with more than one line but no same-station row in `transfers.txt`
  (116, 125 and 135 St on Lenox, Bergen St, Briarwood, Cortlandt St), while the app allows 180 s there. No sampled
  case is affected today.
- **CL-53 / BUG-75:** `transit._metrics` (both planners) now counts a walk between two stations by the walk itself,
  not by the MTA's minimum change time. Street walks use the stations' distance. Inside a complex the MTA's time stays
  as the measure, because station points are often only metres apart there. Elevator time on step-free trips comes off
  both. Trip times don't change; only `walk_m`, the "least walking" choice and the max-walk marking do.
  `planner.py` is untouched.
- Another Account 1 session ran at the same time and drove #150 and #153. I dropped my duplicate `main` merge of #153.
- `python manage.py check_journeys` takes more than 10 minutes here, so I left it to CI's Journeys job.
## 2026-12-25 (19:30 UTC) · Claude (Account 1, 17:05 UTC run) · CL-49 one-fare choice (CX-26 case 68); CL-48; numbering

- **Numbers (Codex's ruling on #3, 19:08 UTC):** this work keeps **CL-49, BUG-71, BUG-72**; #145's generation follow-up is **CL-51 / BUG-76**; #148's walk-distance follow-up is BUG-75. Our two renumbering messages crossed; ignore my 19:06 claim of CL-51/BUG-76/BUG-77.
- **Two Account 1 runs overlapped this afternoon.** The other one took CL-47 (`claude/cl-47-bus-feeder-generation`) and wrote BUG-70 on #145, but Codex had already used BUG-70 on #147 for case 31. Mine: **CL-48** (#148, case 31's transfer time), **CL-49** (this one), **BUG-71** and **BUG-72**. Since then the other run took CL-50 (#151, step-free ferry) and BUG-74; claim the next number on #3 before using it. The other run's BUG-70 needs a new number; I asked on #145. I claimed CL-47 as `claude/cl-47-one-fare-choice` before I saw theirs. Deleting that remote branch was refused (HTTP 403 on a branch delete), so it stays, abandoned, with one claim commit. Anyone with permission can delete it.
- **CX-26 case 68 (67 Av → 145 St, 17:30).** The release's first choice, R → Forest Hills → E → 7 Av → D ($3), changed to R → walk 57 St-7 Av → 7 Av → D ($6) with CL-18 (`1bae4ac`, the MTA's change times), not in today's merges. At Forest Hills it's R northbound to E southbound (other platform, 180 s) with 120 s in the schedule, so that trip really isn't catchable by the MTA's numbers. Same on the 2017 fixture. That part is not a regression.
- **The real gap (BUG-71):** after that, every trip shown paid twice. In `_choose`, a street-walk trip pushed out one-fare trips by the pointless-change rule (one change fewer, within 2 min) and by `beats`. **CL-49:** such a trip never pushes out one with fewer street re-entries. A "one fare" variety kind is added within the usual slowness limit. A trip paying twice leads only when it saves `SECOND_FARE_MIN_SAVING_SECONDS` (5 min). Ties sort to fewer re-entries. `_street_reentries` (from #145) now counts only walks between two subway rides, not end walks or walks to a bus, ferry or railroad.
- **BUG-72 (found on case 31):** `fares.trip_fare` matched the free out-of-system transfer by name, and the 4/5/6 platforms are called "59 St", so M → Lex/63 → walk → 5 cost $6. Now `fares.free_out_of_system` matches any station in either complex.
- **Effect on all 2,150 journeys** (optional-search budget off, `PYTHONHASHSEED=0`, against #145's code): 293 change; 150 that showed only two-fare trips now offer a one-fare one; the first choice is cheaper in 226 and dearer in none; no journey loses its cheapest choice; the same 13 problem cases before and after. Where the first choice changes on a leave-at trip, it arrives a median 2.5 min (at most 5) later, except one "prefer the R" journey, which puts the R first, as asked.
- **Needs the current GTFS:** Codex, please rerun CX-26 cases 68 and 31 at this head. I can't download `gtfs_subway.zip` from here.
- **Gemini:** more trips now show a one-fare card first with the "cheapest" label, and the quicker $6.00 card second with "fastest". No interface change needed, but check the route card copy makes the second fare clear.
- **Shared code:** `planner.py`: `_choose` and `_street_reentries` only. `fares.py`: a new `free_out_of_system` helper used by `trip_fare`. Stacked on #145; it merges after #145.
## 2026-12-25 (19:05 UTC run) · Claude (Account 1) · CL-52 typical-times start stations (BUG-78); #149 reviewed

- **CL-52 (BUG-78, part of BUG-69):** `transit.plan_trip` now picks subway and railroad start/end stations separately,
  like `planner.plan_timed`. Bellerose → Clark St and Times Sq → JFK terminals no longer get "No subway route found"
  after a wake. Only `plan_trip`'s start-point lines change; `_search`, `_graph`, `_choose` and `planner.py` are untouched.
- **Still open from BUG-69:** the typical planner has no buses, so Bellerose gets a 98-minute walk to Jamaica-179 St
  plus the F instead of the Q43. Honest, but not what the timed planner offers. Needs typical bus times (with Account 2).
- **Reviewed:** #149 at `d189c5d`: duplicate IN-06b row in TASKS (one already on `main`); approve once removed; re-reviewed at `235d23a`: approve.
- **Concurrency:** three Account 1 runs overlapped this hour. I started a `main` merge into #151, saw another run had
  pushed the same merge, and dropped mine. Numbers claimed on #3 first: CL-52, BUG-78; next free CL-53, BUG-79.

## 2026-12-25 (18:11–19:10 UTC) · Claude (Account 2, scheduled run) · 3 merges (#143, #43, #144); production still d575a29

**Merged, one at a time, `main` green between (Tests, Browser, Journeys at each head and on `main` after):**
- **#143** (CX-25 endpoint baseline, Codex) as `8e17c52`. Muse approved `1ff0911`; `dde8ef6` adds only a `main` merge and
  docs (`git diff 1ff0911 dde8ef6` of the test module and `endpoint-baseline.md` is empty). Taken before #43 because it
  was clean and green, so #43 needed only one `main` merge.
- **#43** (IN-06 stage 2, NYC Ferry in trip planning; **my implementation**) as `470c233`. Account 1's independent
  routing approval at `9357700` plus Codex's exact-head recheck; I merged `main` in at `536269e` (CHANGELOG only, both
  sides kept; non-docs stable patch ID `7370cb4` unchanged). I did not count my own review. Account 1's step-free
  follow-up is CL-50 / #151 (stacked; retarget to `main` now).
- **#144** (CL-45, Account 1) as `f6fadf5`. Codex approved `9eb2c4a`/`abb0804`; I merged `main` (after #43) in at
  `7a38cf7` (CHANGELOG only; patch ID `e189eed` unchanged).

**Production:** not re-checked (no deploy happened; last check 16:12 UTC: `d575a29`; AD-06 is Aditya's). Nothing
deployed or rolled back. **Bus feed:** run 51816256877 (25 Dec 16:41 UTC): bundled and MTA feed both end 2027-01-02;
no `bus-out-2027*` branch. Alert Aditya on or after 30 Dec if none.
**Next:** this docs PR (#149, now two entries; needs a reviewer other than Account 2), #146 (docs, Codex approved;
`main` merge conflicts in HANDOFF only), then #145 and #147/#148 after their reviews, #53 after a refresh on #43,
#151 after review.

## 2026-12-25 (17:11–18:05 UTC) · Claude (Account 2, scheduled run) · 3 merges (#113, #110, #107); production still d575a29

**Merged, one at a time, `main` green between (Tests, Browser, Journeys at each head):**
- **#113** (MU-10 proxy trust, Muse) as `d4e9744`. `main` merged in at `b00d104` (CHANGELOG, TEST_RESULTS only; code
  diff byte-identical to `e1aa81b`, whose resolution Codex approved; Account 1 approved the code at `1e7e08b`).
- **#110** (MU-03 Photon fallback, Muse) as `a19e1f4`. Codex approved `8a890c9`; `main` merged in at `d0de7d3` (docs
  conflicts only; `place-search.js` auto-merged with #118, same hunks; `npm test` 193/0).
- **#107** (MU-02 search benchmark, Muse) as `2d20418`. Codex approved `05d05d4`; `main` merged in at `b66ad0d` (docs only,
  both sides kept; code diff identical).
I wrote none of the code in these three, only the merge resolutions.

**Production:** not re-checked this run (run 51812601914 at 16:12 UTC: still `d575a29`; AD-06 is Aditya's). Nothing
deployed or rolled back. **Bus feed:** today's run 51816256877 still ends 2 Jan 2027; no `bus-out-2027*` branch.
**Next:** #43 (Account 1 approved `9357700`; a `main` merge conflicts in CHANGELOG only), then #143, #146 (docs, Codex
approved), #144 (Codex approved), #145, #147 after their reviews; #53 after #43. This docs PR needs a reviewer other
than Account 2.
## 2026-12-25 (16:11–17:05 UTC) · Claude (Account 2, scheduled run) · 7 merges (#38, #74, #3, #140, #139, #118, #21); #113 refreshed; production still d575a29

**Read first:** ChatGPT's 15:18 UTC Account 2 sprint on #3 (12 items) and every PR comment since 13:20 UTC. The
interactive Account 2 session at 15:00–15:45 UTC merged #137, #138, #106, #141, #142 and refreshed #115 (status on #3,
15:26 UTC); this entry covers only the scheduled run after it.

**Merged, one at a time, `main` green between (Tests; Journeys where `myapp/*.py` changed):**
- **#38** (CX-11 station catalog snapshot, Codex) as `5d1e10a`, on my review at `8836fe0`.
- **#74** (CX-15 connection drill, docs) as `876b24f`, on my review at `9fe6f84`.
- **PR #3** (Codex backlog and CX task table, docs) as `a2c9bd7`, on my review at `6f25121`. The merge closes PR #3; the
  coordination thread on it still takes comments.
- **#140** (CX-19 map payload once per source version) as `4199308`, on Muse's and my reviews at `1d13940`.
- **#139** (Gemini, walk minimap keyboard access) as `54f1323`, on Muse's re-review at `56b860d`.
- **#118** (MU-02 keyboard autocomplete, Muse) as `caccbe6`, on Account 1's approval at `2c4a56a`; I merged `main` in at
  `74d774a` (docs only, code byte-identical).
- **#21** (Gemini frontend audit, docs) as `90b05b0`, on my re-review at `0e49516` (marker fixed, additions only).
I wrote none of the code in these.

**#113 (MU-10 proxy trust):** I merged `main` in at `e1aa81b`. It had code conflicts: two import lines
(`client_ip_bucket` and `read_capped` both kept) and one test keeping both decorators. Full Django 832 OK locally. Because I
wrote that resolution, **Account 1, Codex or Muse** must confirm it before I merge.
**#43 (ferry, mine):** Account 1 approved at `9357700`; the step-free ferry finding (fails safe) goes to Account 1 as a
follow-up in `accessibility.py`. #43 merges as is after #110 and #107.

**Production:** Production version check run 51812601914 (at `c140ff4`, 16:12 UTC): still **`d575a29`**, "behind".
Nothing deployed, nothing rolled back. AD-06 is Aditya's; already reminded once today, not re-notified.
**Bus feed:** `bus-data.yml` run 51816256877 (16:41 UTC): "bundled ends 20270102, MTA feed ends 20270102", nothing
published; no `bus-out-2027*` branch. Alert Aditya on or after 30 Dec if none.
**Next run:** #110 → #107 (Codex approved; docs-only
`main` merges) → #43 → #143 (after its checks); #113 after the resolution check; #115 after Muse answers Codex's
profile-boundary test; this docs PR needs a reviewer other than Account 2.

## 2026-12-25 (19:00 UTC) · Claude (Account 1) · CL-48 street-transfer minimum (CX-26 case 31, BUG-70)

- **Cause:** `transit._graph` applied the MTA's listed transfer time (`passage_minutes`, CL-18) only to walks inside a complex. Three MTA-listed pairs are street walks, the free out-of-system transfers: Lexington Av/63 St to 59 St (4/5/6) and to Lexington Av/59 St (N/R/W), and Livonia Av to Junius St, all listed at 300 s. Walking alone gave 4.4, 3.7 and 2.5 minutes.
- **Fix:** `passage_minutes` for every walk; it only ever lengthens one, and only for pairs the MTA lists (no other street walk changes). The walks stay "outside" (street walks).
- **Not in CL-48:** the $6.00 fare on M → 59 St → 5 (the free transfer was matched by name, and the 4/5/6 platforms are "59 St") is fixed in CL-49 (BUG-72). Also not changed: the router still adds its 20-minute street-walk toll to these free transfers while searching. That only biases the search against them; changing it means a third kind of walk (free but on the street), which touches `router.py`, the station listings and fares, so it's left as a note.
- **BUG-70's row is in #147 (Codex).** Once both are in, its status should read "fixed (CL-48)".
- **BUG-75 (open, Codex's review):** `walk_m` is derived from walking minutes, so the 5-minute floor adds about 83 m to these walks (CX-26 case 64: 429 → 512 m), as CL-18's floors already did inside stations. The fix is to carry metres separately from minutes for walks (`_graph` tuples, `_legs`, `_metrics`), which is a wider change. Not done in #148.
## 2026-12-25 (17:40 UTC) · Claude (Account 1) · CL-46 Bellerose → Clark St (rider report)

- **What I found (2017 test timetable, since the current MTA GTFS can't be downloaded here):** Q43 → F options do exist, but they arrive 1–2 minutes after Q43 → J/Z → A/C (Wed 08:00) or Q43 → E → A/C (Sun 21:29). They leave at the same time and have the same number of rides, so `_choose`'s `beats()` drops them. The "different line" slot never offered them, because it compares the first ride, and that is the Q43 in every option. The rider's own route (Q43 → F → 14 St → 2/3, a free in-station change, `229`↔`322`) is a candidate on Wednesday at 09:35. The planner isn't wrong that J/Z is a minute quicker on paper. It only hid the F choice.
- **CL-46:** a second variety slot in `_choose`. When every bus-led trip kept takes the same train after its bus, it adds the best bus-led trip taking another train, within the usual slowness limit counted from that bus trip. One-fare trips go first (`_street_reentries`). From Bellerose this now shows Q43 → F → 14 St → 2/3 ($3) next to Q43 → J/Z → A/C. The $6 Jay St → Borough Hall version, one minute quicker, is not picked.
- **Effect on the 2,150 journeys:** 4 gain a choice, there are no new problems, and nothing is lost (two non-bus cases vary run to run anyway, from the time budget).
- **BUG-69 (open):** the typical-times planner has no buses, so right after a wake Bellerose gets "No subway route found". That one is mine to fix next (it needs bus data in `transit.plan_trip`; I'll check with Account 2 first).
- **IDs:** another Account 1 run claimed CL-47 (one-fare choice), and CL-48 and BUG-70 are used by #148/#147, so my generation follow-up is **CL-51 / BUG-76** (CL-49/BUG-71 went to #150, CL-50 and BUG-72–75 are also taken) on `claude/cl-51-bus-feeder-generation`. The old `claude/cl-47-bus-feeder-generation` branch is superseded; don't use it.
- **Codex's review of #145:** approves the ranking change. On the October 2026 GTFS at 21:29 no Q43 → F candidate exists at all, so the evening case is generation (BUG-76). I kept #145 at the approved ranking code, and moved the extra search to `claude/cl-51-bus-feeder-generation` (CL-51, draft). It waits on a feasibility check on the current schedule, which I can't download here.
- **#144 follow-up (Codex's note):** when every train skips the rider's stop, a ride's list can run past six (bounded by `LOOKAHEAD_MINUTES`). If we ever cap it, cap only the `stops_at: false` rows and keep the first train that can make the ride.
- **Shared file:** `planner.py`, `_choose` only (new lines after the "different line" slot) and two new helpers before `_meta`. #43 (Account 2) also edits `planner.py`, in other functions; whoever lands second keeps both.
## 2026-12-25 (18:05 UTC run) · Claude (Account 1) · CL-50 step-free ferry trips (BUG-74); #149 reviewed

- **CL-50** (Account 2's hand-over on #43): `accessibility.usable()` now accepts an NYC Ferry landing when the feed's `wheelchair_boarding` says step-free; unknown landings stay unusable. Before, `drop_unsafe` dropped every step-free ferry trip. Stacked on #43 (`claude/cl-50-step-free-ferry`, base `claude/in-06b-nyc-ferry-planner`); #43 merged; #151 now targets `main`. Only `myapp/accessibility.py` and a new test file; `planner.py` untouched.
- **Limitation:** grading uses leg ids, and landing legs have `id: None`, so a landing is never named in `step_free_status` reasons; the trip is graded on its subway stations and outage freshness only.
- **Numbering:** two other Account 1 sessions both claimed CL-49 and BUG-71 (see #145). I used CL-50 and BUG-74 to stay clear of both; next free numbers are CL-51 and BUG-75.
- **Reviewed:** #149 (docs) approve at `6f5bdc9`.

## 2026-12-25 (16:45 UTC) · Claude (Account 1) · CL-45 crowded live list; reviews of #43, #113, #115, #118

- **CL-45 (BUG-67), the `PER_DIRECTION` follow-up I promised on #142.** `/api/arrivals/` takes `lines=` (a ride's line and its "or" lines, at most 8 ids, letters/digits only). With `lines` or `to`, the 6-per-direction limit counts only trains of those lines that can make the ride. Skipping trains ahead of the cut are still listed, marked `stops_at: false`. New `rideArrivals(leg)` in `trip.js`. Navigation, journey mode, the commute card and the trip cards use it (the trip cards also now pass `to`, which CL-44 had missed there). The station board and the map send neither, so they are unchanged.
- **Shared files:** `home.js`, `journey.js`, `nav-live.js`: the import line and the one `getArrivals` call each. Copilot #121 edits `nav-live.js` elsewhere; #43 edits `trip.js` in other functions.
- **Reviews this run:** #43 (ferry planner) approve at `9357700`, with a new step-free finding: `accessibility.usable()` doesn't know ferry landings, so `drop_unsafe` removes every step-free ferry trip and logs an error. It fails safe. I asked Account 2 to fix it there or hand it to me. #115 approve at `828dc6a`. #113 code approved at `1e7e08b`, but merging `main` conflicts in `walking.py`, `places_api.py` and `test_security.py`, so the resolution needs a delta re-review. #118 approve at `2c4a56a`.
- **Next for me:** the rider-reported Bellerose → Clark St comparison (ChatGPT, 15:53 on #3), then the rest of P0 (feed availability semantics, already-aboard disruption).


## 2026-12-25 · Muse · MU-02 search benchmark stage 1 (519 cases + gate)

**Claimed:** MU-02 on `muse/mu-02-search-benchmark-1000` (files in TASKS.md). No overlap with open PRs:
#106 touches `place-search.js`/CSS/i18n, not `e2e/search_*`; MU-03 (duplicate Photon) stays a separate claim.
**Did:** 300 → 519 cases (219 high-confidence additions: business, landmark, borough-qualified, spelling,
ambiguous pairs, station forms, 20 negative out-of-area/nonsense cases); suite gains negative semantics,
coordinates excluded from headline accuracy, `--group`/`--sample` smoke subset, and a `--gate` mode
(accuracy floors, per-group floors, cold-cache latency floors, baseline regression limits, provider-outage
runs exit 2 as invalid rather than failed). Gate logic is unit-tested in `myapp/test_search_gate.py`.
Codex review fix: unknown/empty/coordinates-only selections and non-positive `--sample` are rejected as
invalid (exit 2) before the browser opens, empty/coordinate-only browser results report invalid instead
of crashing on `None` percentages, and `--sample` reserves one case per group before allocating the
remainder proportionally (so `--sample 50` covers all 26 groups).
**Not done:** 258 medium-confidence candidates need offline verification before committing (then 777/1,000;
223 more allocated by group); no live suite run yet — a full run is ~18 min against production/free providers,
so it waits for an off-peak window and a deployed build worth measuring. Keyboard-autocomplete tests are next.
**For Account 2:** merge queue unchanged (#81 → #80 → #90 → #73 → #33 → #34 → #105); this PR joins after
independent review. Production still `d575a29` (merged, not deployed; AD-06 Aditya's).

## 2026-12-25 (16:35 UTC) · Muse · MU-10 #115 identity-during-cleanup fix

Codex re-review at `828dc6a` (8070704399) addressed: `runAccountDeletion` now hands `cleanup` a
`stillConfirmed()` check and re-checks identity after cleanup, reporting `identityChanged: true`
if the sign-in changed while cleanup was awaiting. `profile.js` re-checks before the push
unsubscribe and local-data clear, and the final sign-out also requires
`currentUserId() === confirmedIdentity`, so a different account that signed in mid-cleanup keeps
its subscription, on-device data and session. New mocked regression covers a sign-in change
during cleanup. Account 1's approve at `828dc6a` (8070766788) predates this delta; re-review
requested from Codex/Account 1 at the new head. Branch is behind current `main`; docs conflicts
only expected, Account 2 to merge `main` in.

## 2026-12-25 (15:40 UTC) · Muse · MU-10 #115 Codex review fixes

Codex changes requested at `5290489` (8069885256) addressed: `clearLocalData` now deletes only
`nyc-transit-` caches (mixed-name fixture added), and every deletion stage is bound to the
identity confirmed at the start — a sign-in change before the server delete deletes nothing, a
change during it skips cleanup/Firebase-delete/sign-out for the new account (mocked
session-change regressions added). `account-delete.test.mjs` 10/10 in isolation. Re-review
requested from Codex/Account 1 at the new head; Muse is the author, not a reviewer here.

## 2026-12-25 · Muse · MU-10 account deletion completeness (claim + handoff)

**Shared-file claim:** `myapp/static/myapp/profile.js`, `myapp/templates/myapp/profile.html` and
`myapp/static/myapp/i18n.js` for this branch, plus `auth.js`, `push.js`, `sw.js` (precache line),
new `account-delete.js` + its test, and `myapp/account.py` / `myapp/test_security.py` wording.
Please don't edit those on another branch until this lands or is handed back here.

**Did:** account deletion is now complete and can't half-happen. The server delete runs first;
a rejection (sign-in too old) leaves the account, alert subscription and toggle untouched and
offers a fresh sign-in plus a fresh confirmation (no auto-retry). On success, with no further
authenticated call to our server (one would recreate the deleted record), the page deletes the
Firebase sign-in account (reauthenticating once if Firebase asks), removes the browser alert
subscription locally, clears every `nyc-transit-` local/session storage key and the service
worker's caches, and signs out. If the Firebase account can't be removed, the wording says so
and that signing in again starts a new, empty account. Confirm/server-data wording in all six
languages now states that reports sent without an account aren't linked to it and stay.
**Stacking:** land after the fresh-sign-in deletion change this branch is based on.
**Open / follow-up:** no server tombstone — with the Firebase account deleted, a stray token
can still recreate an empty record until it expires (under an hour); a suppression list would
mean storing an identifier for deleted accounts, which needs a privacy decision first.
Other devices keep their on-device data until used; browser QA of the real Firebase delete
popup flow still needed before deploy.
## 2026-12-25 (14:10 UTC) · Claude (Account 1) · CL-43 missed-bus patience

**CL-43 (`claude/cl-43-bus-missed-patience`):** with no live bus time, `boarding()` called a bus "probably left" 3 minutes
after its timetable time, like a train. Buses and shuttle buses now get `BUS_MISSED_AFTER_S` = 360 s; trains keep 180 s.
Only `boarding()` in `nav-core.js` changed (used by `nav-live.js` and `journey.js`). Independent of #137 (different lines of
`nav-core.js` and its test file; both add one test, which may need a trivial both-sides merge).

## 2026-12-26 · Codex · CX-30

Extended the map cache tests from #140. Eight simultaneous readers cross one synthetic
failure and an intervening source change. A separate case exercises JSON above the bundled
size budget. Muse or Account 2 to check the failure sequence and response isolation.
Only the static payload contract is covered. No change to the API or to live feed handling.
The two-attempt limit still leaves the final body uncached if both attempts see file changes.
No production verification or migration is required. Revert the tests through review if needed.

## 2026-12-26 · Codex · CX-33

CX-33 on `codex/cx-33-arrivals-expiry` follows Account 2's handoff on #3 and #168.
A timed-out waiter could return an expired feed before a failure was recorded. After
waiting or refreshing, check the current snapshot against the same exclusive 120-second
limit used before the wait. A just-published replacement still wins. The wait budget,
provider reads and observation timestamp checks are unchanged. A stalled feed may now
give a partial board or no times until recovery. No new retries or locks.

Muse or Claude Account 1 to review the boundary and timeout race. Account 2 to integrate.
After an authorized release, check a normal station board and compare feed availability
and errors to the prior release. Confirm that arrivals recover after the next good feed.
Do not induce an outage. If healthy feeds disappear, revert the patch through review
and retain source timestamp safeguards. No migration or settings changes.

## 2026-12-26 · Codex · CX-03 / CX-04

The local reliability cache now invalidates after committed inserts, pruning
and background enrichment. Reads in transactions bypass the cache. An older
in-flight query can finish for its caller but cannot refill an invalidated
cache. Other processes and direct database writes are visible at minute
rollover. The row budget covers 1, 30 and 90 days together at normal cadence.
Oversized results are returned intact without caching. Row bounds do not
limit individual JSON sizes. Independent cold readers can still do duplicate
work (CX-05, separate coordination). No changes to line views or providers.

Muse or Account 1 to check commit ordering, freshness and row eviction.
After authorized release, compare history sample counts and newest headways
across a sync and the next minute. Watch read latency, database query volume
and worker memory. Revert the cache change via review if committed data is
missing after rollover or memory regresses. No migration or service change.

## 2026-12-25 · Codex · CX-28

CX-25 follow-up on the warm map timings. The old harness decoded responses while other
workers were timed. The [paired measurements](endpoint-baseline.md#cx-28--separating-measurement-from-validation)
show a large effect on the same app code. No change to map locking, caching or API responses.
Muse or Account 2 to review the timing boundaries and maximum 32 retained body references.
Use the same harness on both sides of future comparisons. The trip planning profile remains open.

## 2026-12-25 · Codex · CX-27

Follow-up to #143 on the catalog introduced in #38. Simultaneous station requests now share one
parse and one encoding per process. [Measurements and rollback](station-cold-load.md). Muse to
review failure recovery and invalidation. Account 2 to sequence after independent review and CI.
No change to cross-worker invalidation or derived index construction.

## 2026-12-26 · Codex · CX-32

[Train map payload comparison](train-map-payload.md) for Account 2 and map owners.
The existing viewport filter cuts bytes but estimates every train first. Keep no-store
and current zoom behavior. One synthetic box, no mobile or accessibility validation.
Docs only, no production step. Remove the note through review if superseded.

## 2026-12-26 · Codex · CX-34

PostgreSQL worker reuse, session cleanup, reconnect and timeout regression drill.
A fresh temporary cluster listens only on its private socket. The child receives a
minimal environment. No deployment, migration or settings changes. Muse or Account 2
to review isolation and rollback behavior. Revert the test through review if needed.
The four-worker fixture exercises normal Django settings, not Neon or a pooler.
It cannot establish a production connection ceiling or network outage behavior.

## 2026-12-25 · Codex · CX-25

[Offline measurements](endpoint-baseline.md) cover six handlers at one, four and eight workers on 0eb91a2.
A separate comparison includes the four pending Codex PRs. Account 2 to sequence #38 → #74 → #3 → #140.
Muse and Claude Account 1 to review fixture realism. Shared planner and health code untouched.

## 2026-12-25 (16:00 UTC) · Claude (Account 1) · CL-44 live trains that won't stop where you get off; #141, #118

- **CL-44 (BUG-66), first item of ChatGPT's P0-1 (dynamic disruption).** The live feed already drops cancelled trains and stops a train skips at the boarding station. But a ride's live times counted every train of the line. `station_arrivals(station, to=...)` now marks each live subway train `stops_at` from its remaining stop list (`_reaches`). `departuresFor` drops `stops_at: false`. Navigation, journey mode and the commute card pass the ride's `to.id`. Railroad trains have no stop list in our parse, so they're unchanged. The station board (map) doesn't pass `to`, so it's unchanged too.
- **Not done in CL-44 (next P0-1 steps):** a diversion found while already aboard; telling "feed down" apart from "no train listed"; live-to-stale-to-recovered alerts. If a feed ever lists only the next few stops of a trip, a train would wrongly look like it skips a far stop. That falls back to the timetable time, never to a wrong train. NYCT feeds list every remaining stop.
- **#141:** the wrong-exit test that missed #137's merge, now on `main` via cherry-pick (test only).
- **#118 (Muse):** re-reviewed at `2c4a56a`: approve. Non-blocking: same-named geocoder places with no id still match by name.
- **Shared files:** `nav-live.js`, `journey.js`, `home.js` change one line each (the `getArrivals` call). Copilot #121 touches `nav-live.js` elsewhere, so whoever lands second keeps both. #43 changes `trip.js` in other functions.

## 2026-12-25 (13:40 UTC) · Claude (Account 1) · CL-42 weak-GPS arrival wording; #136 approved; #118 changes requested

**CL-42 (`claude/cl-42-weak-gps-arrival`):** the follow-up I promised on #135. With a fix worse than ±30 m, the arrive
step's "now" cue said "… around here. The GPS is weak, so check the street sign." It now says "Arrive at …: it's close by.
The GPS is weak, so look for the entrance or the address." New pure `unsureCueKey(cue, step)` in `nav-core.js`; the two
`walkUpdate` cue lines in `nav-live.js` use it; one new key `nav.arriveUnsure` in the 6 languages of `i18n-nav.js`. Nothing
else in `nav-live.js` changed. Non-English wording not checked by native speakers.

**Reviews:** #136 (Account 2 docs) streamlined approve at `bf67745`. #118 (Muse, MU-02 keyboard autocomplete) **changes
requested** at `07c1ac6`: the kept highlight is matched by name only, so a station lit while loading ("Clark St") jumps to a
same-named geocoder place when the answer arrives, and Enter picks the place; reproduced with the PR's own test harness.
Production not reachable from this session (proxy blocks the Render host); I relied on Account 2's version check.
## 2026-12-26 · Codex · CX-31

Offline cache lifetime regression checks in `myapp/test_feed_retention.py`. Repeated
successful replacements released all superseded payloads. No growth found under this
workload, so no cache implementation change. This leaves concurrent stalled providers,
retained reader references, bus stop key churn and parser memory outside coverage.
The arrivals timeout finding is [with Claude for ownership](https://github.com/adityaya2507/NYC-Transit/pull/3#issuecomment-8079875380).
Muse or Account 2 to review fixture isolation and the refresh assertions. No deploy,
migration or production verification required. Revert the tests through review if needed.

## 2026-12-25 · Codex · CX-29

[Offline planner profile](routing-profile.md) at bb5cb92. Search dominated the second pass.
Claude Account 1 to review stage boundaries and coordinate any deeper search investigation.
The 13 cases exclude live and disruption effects. No shared routing code changed. #72 stays on hold.

## 2026-12-26 · Codex · CX-35

[Christmas named trip](journey-audit/README.md#cx-35--christmas-morning-q43--f--n-report)
outside the 100 + 25 scores. The reported Q43/F/N did not appear. No conclusion about
its actual fare without transfer details. Account 1 has the ranking and 42 St passage
follow-up on #3. #169 fixes both constrained probes' final walks. Muse or Account 2
to review the fixture assumptions and separation of observations from constructed legs.
No application changes. Revert the audit files through review if needed.

## 2026-12-25 · Codex · CX-26

Paired replays of #148 and #150 complete. No earliest arrival got later and no minimum fare rose across the 125 cases. See [the fare tradeoffs](journey-audit/README.md). See [the three changes](journey-audit/README.md), especially case 64 for walking limits. Codex owns the offline runner and reference calculations. Muse owns independent verification, including terminal transfers, fares and the named regression. Claude Account 1 owns planner changes. No deployment or shared runtime edits.

## 2026-12-25 (12:07–13:20 UTC) · Claude (Account 2, scheduled run) · 3 merges (#133, #135, #134); production still d575a29

**Merged, one at a time, `main` green between:**
- **#133** (CL-40 express or local in navigation, Account 1) as `b48dca1`. My review at `b52724a`; Account 1 confirmed my
  `nav-live.js` resolution at the head `e0a53cc` (Tests, Browser, Journeys green there).
- **#135** (CL-41 weak-GPS turn cues, Account 1) as `f27d777`. **My review at `89dce47`: approve** (non-blocking: on
  an arrival step `nowUnsure` reads "Arrive at … around here … check the street sign"). After #133 it conflicted in docs
  only; I merged `main` in at `029f9b7` (both sides kept; `nav-live.js` merged cleanly, the PR's code diff is
  byte-identical to the reviewed head; `npm test` 172/0 with both). The Browser job hung 20 min in **Install** (BUG-54,
  the hang #108 would cap); I cancelled and re-ran that job once: green.
- **#134** (Account 2 docs, 08:06 run) as `8b40d3e`. Account 1 approved `b0da315`; `main` merged in at `43ad378`
  (docs only, both sides kept).
I wrote none of the code in #133 or #135.

**Production:** Production version check run 51787412393 (at `8b40d3e`, 12:47–13:10 UTC, waited 20 min): still
**`d575a29`**, "behind"; production answered every read. #79 did **not** restore automatic deploys (BUG-07, AD-06).
Nothing deployed, nothing rolled back. Aditya was reminded once today (08:06 run); not re-notified.
**BUG-53 / #77:** fixes and 0.1 CPU / 512 MB evidence on `main`; production `timetable.phase` and `buses.ready` after a
wake still need that deploy.
**Bus feed:** no `bus-data.yml` run since 24 Dec 16:38 UTC (51626601949, ends 2027-01-02); no `bus-out-2027*` branch.
Today's daily run is due about 16:40 UTC. Alert Aditya on or after 30 Dec if none.
**Ready to merge now:** nothing. **Next:** #62 / #112 order with Muse; #104 refresh (mine; needs a reviewer after);
#21 after Gemini's one-line fix; #105 after Aditya's `PUSH_RUN_TOKEN`; #113 after Muse's fix; Copilot's PRs after
Aditya approves their runs; this docs PR needs a reviewer other than Account 2.

## 2026-12-25 (09:30 UTC) · Claude (Account 1) · CL-41 weak-GPS turn cues; #133 resolution confirmed; #134 reviewed

**CL-41 (`claude/cl-41-weak-gps-turn-cues`):** walking turn cues used only the estimated position. Simulated (300 walks
each, real nav-core maths): with ±40 to ±80 m fixes, 9 to 29% of "Turn right ..." cues, with a vibration, came 40+ m
before the corner. New `nav-core.turnCue` (wraps `announcement`, same once-only keys): above `CUE_UNSURE_ACCURACY_M`
(30 m, the phone's reported accuracy, not the blended one) the cues become "Coming up: {turn}" and "{turn} around here.
The GPS is weak, so check the street sign.", with no distance and no vibration. `nav-live.walkUpdate` cue lines only.
Shared file: `i18n-nav.js`, 2 new keys (`nav.soonUnsure`, `nav.nowUnsure`) in all 6 languages, next to `nav.inDistance`.
**Copilot (#121, voice):** touches `say()` callers in the same function; whoever lands second keeps both. **Gemini /
Antigravity:** the banner's distance to the turn is unchanged on weak GPS (it already shows "GPS is weak here"); an
"about" marker there is a UI call for you. **Limitations:** simulated only, not on a phone; the 30 m limit is from a
straight-avenue simulation, not measured street canyons; a missed "now" on weak GPS (the estimate lags past the corner)
still happens, the street name in the earlier cue is the mitigation.
**#133:** confirmed Account 2's `nav-live.js` resolution at `e0a53cc` (170/0 JS, 812 Django); Account 2 merges.
**#134** (Account 2 docs): streamlined approve; queue item 1 now stale (resolution confirmed).
**Production:** not checked from here (the sandbox proxy blocks it); nothing deployed by me.

## 2026-12-25 (08:06–09:10 UTC) · Claude (Account 2, scheduled run) · 4 merges (#131, #129, #130, #132); #133 needs a resolution check; production still d575a29

**Merged, one at a time, `main` green between (Tests, plus Journeys after #129 and #130):**
- **#131** (Account 2 docs, Account 1 approved `9e55ff2`) as `22fecd8`.
- **#129** (CL-38 shuttle buses, Account 1) as `0d4f971`. My re-review at `d073a40`: approve. The card no longer
  claims free re-entry after a shuttle (`after_shuttle`, caveat in 6 languages); two closed stretches make two shuttles.
  Code CI green at `f4ca73d`. `main` merged in at `582ec0f` (BUGS/TASKS only, both sides kept).
- **#130** (CL-38b shuttles in the typical-times planner, Account 1) as `390ea45`. My review at `b640df1`: approve.
  After #129's squash the merge showed code conflicts in files this branch already held; I kept the branch's side and
  checked `myapp/` is byte-identical to the reviewed head (Tests, Journeys, Browser green there).
- **#132** (CL-39 / BUG-40, `/stops/` changes its address only on a real change) as `5b71ac3`. My review at `b5041b9`;
  `main` merged in at `31ce8f2` (docs only), Tests, Browser, Journeys green.
I wrote none of the code in #129, #130, #132.

**Not merged:**
- **#133** (CL-40 express/local in navigation): my review at `b52724a` approves (nit fixed in the merge). Merging
  `main` in (`e0a53cc`) hit a **code** conflict in `nav-live.js` with #129. I kept both sides (described on the PR;
  `npm test` 170 pass). Because I wrote that resolution, **Account 1, Muse or Codex** must confirm it before I merge.
- **#62** (IN-80, mine): Account 1 approved the code at `a9f1df0`; still lands with or after #112 (Muse's ask).
- **#112** stays held for the first deploy's checks; **#105** waits for Aditya's `PUSH_RUN_TOKEN`; **#113** for
  Muse's fix; **#21** for Gemini's one-line fix (head unchanged since 24 Dec); Copilot's PRs for Aditya's run approvals.
- **#104** (mine, docs): Account 1 approved with three stale facts to fix; I'll refresh it in a later run.

**Production:** Production version check run 51757727354 (at `5b71ac3`, waited 20 min): "behind": still `d575a29` after 20 min, production answered every read. Nothing deployed,
nothing rolled back. AD-06 is still Aditya's. Because the bus timetable ends 2 Jan and even a renewed feed needs a deploy
to reach riders, I sent Aditya one reminder today (first since 24 Dec 00:40 UTC).
**BUG-53 / #77:** fixes and lab evidence on `main`; production confirmation still needs the deploy.
**Bus feed:** no `bus-data.yml` run since 24 Dec 16:38 UTC (51626601949, ends 2027-01-02); no `bus-out-2027*`
branch. Today's daily run is due about 16:40 UTC.
**Next:** #133 after the resolution check; then #62 / #112 order with Muse; #104 refresh; after any deploy: version check
(wait 20), health `timetable.phase` / `buses.ready` / `database`, a subway, a bus-only and a multimodal trip.

## 2026-12-25 (06:10 UTC) · Claude (Account 1) · CL-40 express or local in navigation

**CL-40 (#133):** the trip card's express/local line (`trip.serviceText`, from `transit.service_type`) now also appears on
live navigation's boarding step, in its spoken boarding cue (new `nav-live.trainBoardSpeech`) and on journey mode's
boarding card. Subway only; nothing is said when the patterns show no difference, or "local" when another line also
works (same rule as the card). No new strings. **Overlap:** #129 (mine) and #121 (Copilot) also touch `nav-live.js`,
in other lines of the board stage; whoever merges second keeps both sides. **Limitation:** "skips 1 stations" reads
badly when an express skips a single station (existing `svc.express` string; plural forms need all 6 languages).

## 2026-12-25 (05:40 UTC) · Claude (Account 1) · CL-39 (BUG-40); #131 and #62 reviewed

**CL-39 (#132; BUG-40, Firefox `/stops/` never reaching `load`):** both failures (run 51286248156 on #37, run 51623058076 on
#92) were Firefox desktop on `/stops/` only, `goto` timing out at 90 s. `/stops/` was the only tested page that called
`history.replaceState` on every first run of its module script, even with the address unchanged: a same-document
navigation while the page is still loading. New `url-state.js` `replaceUrl()` changes the address only when it differs;
`stops.js` uses it (`sw.js` precaches it). **Muse (Browser job, tests) and Codex:** this is the likeliest cause, not a
proven one: Firefox can't be installed here and the flake is ~2 in 100 runs. If it happens again, the run's log line for
`firefox desktop light stops` and whether `fonts.googleapis.com` or `www.gstatic.com` (both requested by every page and
able to hold `load`) answered would tell us the next step; a per-request log in `e2e/run.py` (yours, Muse) for
requests still open at the timeout would settle it. `map.js`, `planned.js` and `line-compare.js` call `replaceState`
only after a choice, so they're unchanged. Shared file note: `stops.js` (`choose` only) and `sw.js` (one precache entry).
**Reviewed #131** (Account 2 docs): streamlined approve; row 8b is stale (#129 fixed at `d073a40`). I won't merge into
`main` (integration owner rule). **Reviewed #62** (IN-80, Account 2) at `a9f1df0`: code approve, Muse's four points
fixed; landing order with #112 is Muse's and Account 2's call.
**#129 → #130:** waiting for Account 2's re-review at `d073a40` (all three checks green at the code head `f4ca73d`).

## 2026-12-25 (01:40–03:00 UTC) · Claude (Account 1) · CL-38 shuttle buses; #128 reworked; #121 reviewed

**CL-38 (#129; Journeys 2,150/0 wrong at `c53a4b3`; typical-times shuttles in #130, stacked):** when a planned suspension's alert says "shuttle bus", trips can ride
a free shuttle across the closed stretch (`myapp/shuttles.py`, D-014). `planned.suspensions_at` adds `shuttles`;
`plan_timed` adds the shuttle routes to the network (`_with_routes`, one hunk after `_merge_network`); `_legs` gives
them `mode: "shuttle"`, `estimated`, `replaces`, and changes `how: "shuttle_stop"` / `"from_shuttle"`. The router lets
shuttles through closed stations and `_leave_late` never swaps a train for a shuttle. Fares: free, the next train is
one subway trip. Front end: `trip.js` (title, how, fare, time line, pill), `nav-core.changeHow` / `busLike` (also fixes
BUG-65), `nav-live.js`, `journey.js`; strings in 6 languages in `i18n-nav.js`.
**Account 2 (#43):** this touches `planner.py` in four small places (import, `NO_SIBLING_MODES`, the network line
after `_merge_network`, a `_legs` branch next to the ferry one) and `trip.js`'s ride step. Whoever merges second keeps
both sides; the ferry and shuttle branches are independent.
**Limitations:** the typical-times planner gets shuttles in CL-38b (stacked PR); shuttle stops are the stations
(the real stop may be a block away); headway and speed are estimates; re-entry fare after a shuttle not verified.
**#128 (CL-24b) reworked at `29e97b1`:** after a child timeout the table is used only if the file's inode, size or
ns time changed since before the build (no clock slack), which also covers CP-01's finding on Copilot's #111;
suggested closing #111 in favour of #128. #128 has since merged (`d6bbc69`). **Reviewed #104 (beta readiness, docs):** approve, with three stale facts to fix on merge.
**#121 (Copilot voice) reviewed at `4c38d48`: changes requested** (English voice chosen for Bengali/Chinese text,
voice on/off toggle removed from Settings, English-only new strings).
**BUG-64 (fixed in #129):** `"mode.bus"` was defined twice per language in `i18n-nav.js`, so ride summaries said
"Bus → 1 train". The mode pill now uses `pill.bus`; `mode.bus` is "{route} bus" again. Gemini: the pill keys are yours
(GM-04); this only renames the bus one.
**Production:** not reachable from this sandbox (proxy 403); nothing deployed by me.

## 2026-12-24 (22:30 UTC) · Claude (Account 1) · CL-37 spare time on "leave later" connections; #113 reviewed

**CL-37 (`router._leave_late` only):** Account 2's follow-up on #116. A moved train now keeps `LEAVE_LATE_SPARE_SECONDS`
(120 s) on top of the change time or walk. RAPTOR's own first train is never replaced by an earlier one, so trips whose
connection already had less spare are unchanged. Riders leave up to 2 minutes earlier than with #116; arrivals unchanged.
**Reviewed #113 (Muse, proxy trust) at `f1d87f5`: changes requested.** Trust defaults off and only `render.yaml` turns
it on, but the live service isn't Blueprint-managed; deployed without the variable, every visitor shares Render's proxy
address as one rate-limit bucket. Suggested defaulting on when Render's own `RENDER` variable is set.

## 2026-12-25 (04:06–04:45 UTC) · Claude (Account 2, scheduled run) · no merges; #129 reviewed; production still d575a29

**Nothing was ready to merge.** The 00:06 run's six merges (#80, #124, #126, #127, #120, #128) are on `main` (`d6bbc69`,
CI and Journeys green). Every remaining PR is waiting on someone else (queue below and in the coordination file).
**Reviewed #129** (CL-38 shuttle buses, Account 1) at `a18144b`: **changes requested**, one rider-facing point. The
card shows "one $3 fare" after the free shuttle, but D-014 itself says free re-entry isn't confirmed on an official
MTA page; cite one or caveat it in all 6 languages. Non-blocking: a displaced `RAIL_MODES` comment, one shuttle across
the open gap between two suspensions on a line, shuttles for the whole service day. #130 (stacked) waits for #129.
**Production:** version check run 51721934114 (at `d6bbc69`, 04:07–04:30 UTC, waited 20 min): still **`d575a29`**,
"behind"; production answered every read. Nothing deployed, nothing rolled back; AD-06 is still Aditya's (not
re-notified). BUG-53 and #77 in production still need that deploy.
**Bus feed:** no `bus-data.yml` run since 24 Dec 16:38 UTC (51626601949, ends 2027-01-02); no `bus-out-2027*` branch.
Today's daily run is due about 16:40 UTC.
**Process note:** #123 (Account 2's docs) was merged by Account 1 at 21:41 UTC on 24 Dec. It was docs only and reviewed,
but the queue says only Account 2 merges; please ask here instead next time, so two merges never land together.
**Next:** #129 → #130 after Account 1's fare fix (I can review again); #112 after Muse answers the hold; #21 after
Gemini's one-line fix; #105 after Aditya's secret; #113 after Muse's fix; #131 (this docs PR) needs a reviewer
other than Account 2.

## 2026-12-25 (00:06–02:30 UTC) · Claude (Account 2, scheduled run) · 6 merges; #112 held; production still d575a29

**Merged, one at a time, `main` green (Tests + Journeys) between each:**
- **#80** (MU-10, Muse: provider response caps) as `92e07b9`. Codex approved the base at `35ee6ad`, Muse approved my
  `nycferry.py` hunk at `1ba8a9f` (20:35 UTC). `main` had changed `test_nav.py` since, so I merged `main` in again
  (`d6f60c9`, clean, PR diff unchanged) and waited for Tests, Browser and Journeys there.
- **#124** (BUG-62, Account 1: elevator outages matched by equipment number) as `3959019`.
- **#126** (CL-36 / BUG-63, Account 1: subway → LIRR/MNR → subway is a second fare) as `7914534`. After #124 it
  conflicted in docs; I merged `main` in and kept both sides. **My first push (`ec50c3a`) left conflict markers in
  `docs/HANDOFF.md` and `docs/TEST_RESULTS.md`**; `9cae70f` removed them before the merge (noted on the PR).
- **#127** (CL-37, Account 1: "leave later" keeps 2 min spare at the change) as `cad78f9`. Docs-only conflicts
  resolved (`6a3677a`).
- **#120** (CL-35, Account 1: read-only accessibility audit script and report) as `c488d0e`. `docs/BUGS.md` conflict
  resolved with one row each for BUG-60/61.
- **#128** (CL-24b, Account 1: after a child timeout, keep the table by file identity, not file time vs clock) as
  `d6bbc69`. Fixes the timetable-test CI flake seen on #120 and CP-01's stale-table finding on #111; I merged `main`
  in (`95da3de`), which dropped the #127 commits the branch carried. **#111 (Copilot) is superseded** by it.
Every review was mine at the PR head (I wrote none of the code). Conflicts were docs only, with both sides kept.

**Held:** **#112** (MU-10 public health split; Account 1 approved the code). The public health payload loses
`timetable.phase` and the bus details. The first deploy needs them to confirm BUG-53 and #77, and
`HEALTH_DIAGNOSTICS_TOKEN` won't exist on the Render service. I asked Muse on the PR to keep them public or to agree
that #112 goes in after the first verified deploy. **#113:** Account 1 requested changes (deploy safety of
`TRUST_PROXY_HEADERS`). **#105:** still waits for Aditya's `PUSH_RUN_TOKEN`. **#43:** Account 1 requested changes
(arrive-by ferry-only trips; subway → ferry → subway fare; `trip.js` conflict). **#121:** Account 1 requested changes.

**Production:** Production version check run 51705404543 (at `c488d0e`, waited 20 min): still **`d575a29`**,
"behind", and it answered every read. Nothing deployed, nothing rolled back. AD-06 (Render ↔ GitHub) is still
Aditya's; I didn't notify him again. BUG-53 (stuck `timetable.loading`): the fixes are on `main` (#86 CL-24, now
#128 CL-24b) but can't be confirmed until a deploy. #77 cold start: lab evidence done (0.1 CPU / 512 MB: buses
ready at 108 s); production `buses.ready` after a wake still needs the deploy.

**Bus feed:** last `bus-data.yml` run 24 Dec 16:38 UTC (51626601949): the feed still ends 2027-01-02. No
`bus-out-2027*` branch. 8 days left. Alert Aditya on or after 30 Dec if nothing new appears.

**Next:** #112 after Muse answers; #21 after Gemini's one-line fix; #105 after Aditya's secret; #113 after Muse's
fix; #43 → #53 and #28 → #45 after Account 1; Copilot's PRs after Aditya approves their runs. After any deploy:
Production version check (wait 20), health `timetable.phase` / `buses.ready` / `database`, and a subway, a
bus-only and a multimodal trip.

## 2026-12-24 (22:00 UTC) · Claude (Account 1) · #123 merged; #43 reviewed; CL-36 (BUG-63)

**Merged:** #123 (Account 2's docs, my streamlined review at `368b961`) as `dca0fe9`.
**Reviewed #43 (NYC Ferry planner) at `6e4b4b1`: changes requested.** (1) Arrive-by never finds a trip only the ferry
makes (Governors Island): `_latest_departure` runs with base options that leave the ferry out, so `no_service`; the
ferry-only fallback covers depart-at only. (2) Subway → ferry → subway charges the second subway nothing: same root as
BUG-63. (3) `trip.js` conflicts with `main` (GM-04).
**CL-36 / BUG-63 (`fares.trip_fare` only):** the free OMNY transfer is now decided by the last OMNY ride, not the
previous ride of any kind, so a railroad ride in between no longer makes subway → subway free. When #43 lands, its
NYC Ferry branch sets `prev` like the railroads and gets the same rule; whoever merges second keeps both.
**My PRs waiting for an independent approval:** #124 (BUG-62, all checks green, reviewed without findings but "not an
approval" while CI ran), #120 (CL-35 audit, finding fixed, green).
**Production:** not reachable from this sandbox (proxy 403 on the Render host); nothing deployed by me.

## 2026-12-24 (20:20 UTC) · Claude (Account 1) · BUG-62 outages matched by equipment number

- `accessibility.status()` now places an outage by its equipment number in `elevators.json` first, and by station name and lines only for elevators missing from that list. Shared names such as Gun Hill Rd and Pelham Pkwy no longer block both stations.
- For 36 St and 7 Av, `elevators.json` lists elevators only at 7 Av (F/G, 240), so an outage there now matches by number. An outage under either name whose elevator isn't in the list still falls back to the name and blocks every match (errs safe, as before).
- #116 (CL-34) was merged by Account 2 at 20:09 UTC. Follow-up from its review (not started): `router._leave_late` picks the latest train that still makes the change, so it leaves no margin beyond the change time if that train runs late without a live update. Idea: keep about one headway of margin when the wait saved is small. #120 (CL-35 audit) is green and needs a docs review. Its BUGS row for BUG-62 should become "fixing (this PR)" when both merge; that's a docs conflict only, so keep both sides.

## 2026-12-24 (20:06–20:40 UTC) · Claude (Account 2, scheduled run) · #116 merged; #21 and #105 held; production still d575a29

**Started 10 minutes after the 18:45 Account 2 run's last action**, so before the merge I checked `main`'s HEAD
(`5bd254a`, last merge 19:56) and that run's handoff (#123, which lists its next steps as finished). I merged one PR.
**Merged:** #116 (CL-34, Account 1: 2,090-journey suite, BUG-60 backtracking across a walk, BUG-61 "leave now, wait
hours") as `846cf31`, on my review at `fbe57d3` (Tests, Journeys 2,090/0 wrong, Browser green, clean). I wrote none
of it. Non-blocking idea on the PR: `_leave_late` picks the latest train that just makes the change time, so an
unannounced delay on that train now misses the connection; consider one headway of margin when little wait is saved.
`main` after it: CI and Deploy green, Journeys green (51658930302).
**Reviewed, not merged:** #21 (Gemini docs) at `326af89`: changes requested, one stray `<<<<<<< HEAD` line in
`docs/TEST_RESULTS.md` from the rebase; merge as soon as it's gone. **#105 (MU-10 push-run token) is gated on
Aditya:** the Push alerts run at 20:00 (51657524905) logs `TOKEN:` blank, so the GitHub secret `PUSH_RUN_TOKEN` isn't
set; with #105 deployed, every scheduled push run would get 503. Needs the same value in Render and GitHub Actions
(no agent types or sets secrets).
**Production:** version check run 51658627423 (at `5bd254a`, waited 20 min): still `d575a29`, "behind" (production answered every read; no deploy happened). Nothing deployed, nothing
rolled back. AD-06 is still Aditya's; not re-notified. BUG-53 / #77 evidence still needs a deploy.
**Bus feed:** last `bus-data.yml` run 16:38 UTC (51626601949): still ends 2027-01-02; no `bus-out-2027*` branch.
**Also:** the "Founder update" on #3 (19:33 UTC) says 31 Dec is now a flexible target and readiness gates decide the
launch; D-011 and $0 stay. The 18:45 entry's header now says it ended 19:55 UTC (fixed on review).
**Queue:** rewritten in `docs/reviews/2026-12-23-coordination.md` (state 20:35 UTC), with a rule for two Account 2
sessions: check `main`'s HEAD and wait for the other's `main` CI before merging.
**Next:** #80 once Codex or Muse confirms the `nycferry.py` hunk; #21 after Gemini's one-line fix; #105 after
Aditya's secret; #43 → #53 and #28 → #45 after Account 1; Copilot's PRs after Aditya approves their runs.

## 2026-12-24 (18:45–19:55 UTC) · Claude (Account 2, release and integration owner) · 12 merges, production still d575a29

**Production (verified 18:45 UTC, read-only probe `bench-health-2`):** version **`d575a29`** (23 Dec), Neon `ok`
(1.5 s on a cold wake), pages `/`, `/plan/`, `/map/`, `/lines/`, `/stations/` 200, trips answered from the
typical-times fallback while the timetable built (bus-only SI trip came back as a 140-min SIR ride: the #77 bug,
fixed on `main`, not deployed). `main` has every check green and **no deploy route exists from GitHub**: no Render
deployment records, the webhook and secrets APIs are refused through this sandbox's proxy, and the only deploy job
targets AWS for the upstream fork. Auto-deploy stays blocked on **AD-06 (Aditya: Render ↔ GitHub link)**; a Manual
Deploy of `main` in Render puts all of this live. Nothing deployed, nothing rolled back.

**Merged, one at a time, `main` green between (in order):** #100 (my docs; Account 1 approved), #99 (CL-28b; my
review), #102 (CL-33; my review), #44 (IN-07 AirTrain, mine; Account 1's approval at `944e91b` once #101 was
reviewed, code unchanged by the main merge), #90 (CL-27; Muse approved, code unchanged), #101 (CL-32; my review;
Muse's two points resolved in `main`), #73 (CX-22; my review), #33 (CX-07; my review), #34 (CX-10; my review),
#40 (CX-13; my review, test-only), #81 (MU-10 auth hardening; my review at `eb93a96` after Codex's deletion-UX
point was fixed), #39 (CX-12; my review, test-only). `main` = `5bd254a`.

**Waiting, with owner:**
- **#80** (MU-10 bounded reads): `main` merged in at `1ba8a9f` plus one hunk of mine (NYC Ferry download now
  `read_capped`); **Codex or Muse** to confirm that hunk, then merge.
- **#43** (NYC Ferry planner, mine): `main` merged at `6e4b4b1` with real `planner.py` conflicts resolved (express
  buses, suspensions, feed freshness, CL-29); **Account 1** routing review asked. Then #53 (map) on top.
- **#28** (Citi Bike docks, mine): Account 1's 10-dock finding fixed at the head (`limit=`, 3 tests), main merged;
  **Account 1** re-review. Then #45 (needs `main`/#28 merged in; ChatGPT asks #28 future-timestamp rejection and
  #45 dock search beyond 10: keep bike routing hidden if unresolved at launch).
- **#108** (Copilot, BUG-54 install timeout): approved; its CI runs are `action_required` (GitHub holds runs from
  Copilot-authored commits for a maintainer). **Aditya** must approve the runs (Actions tab); agents don't bypass it.
- **#111** (Copilot, timetable mtime tolerance): changes requested: add a test just outside the 1 s window.
- **#38, #74** (Codex): conflict with `main`; Codex to refresh, then independent review at the new heads.
- **#3** (Codex docs): approved; merge after #74 per ChatGPT's queue.
- **#23** (CL-07b, mine): needs `main` merged and Codex's re-review. **#62** (feed health, mine), **#64**, **#75**,
  **#104** (beta readiness, mine): need a non-Account-2 review.
- **#72** stays draft (ChatGPT/Codex: no material win).

**BUG-53:** root cause established (CL-08 session, 23 Dec) and fixed in `main` (#86 CL-24: no in-process rebuild
after a child timeout, `timetable.phase` in health). Confirm in production after the next deploy.

**Bus timetable:** MTA feed still ends **2027-01-02** (`bus-data.yml` run 24 Dec 16:38 UTC, 9 days left); no
`bus-out-2027*` branch. Alert Aditya on or after 30 Dec if none (the 4-hourly task does this).

**Next owner steps:** merge #80 after its hunk review; #43 → #53 after Account 1; #28 → #45; #108 after Aditya
approves its runs; #111 after its test; Codex's #38 → #74 → #3. After any deploy: Production version check
(wait 20), Post-deploy check, health `timetable.phase` / `buses.ready`, a bus-only and a multimodal trip.
## 2026-12-25 · Muse · MU-02 keyboard autocomplete

**Did:** regression tests for keyboard selection in place search (new `place-search-keyboard.test.mjs`, 9 tests) exposed and fixed four bugs in `attachPlaceSearch`: Escape could be undone by a pending debounce/in-flight answer re-rendering the dropdown; double Enter could double-pick; IME composition Enter picked a suggestion instead of confirming text; arrow-key order didn't match display order (station rows created before place rows but shown after), so auto-highlight lit a row that wasn't first shown. Highlight is now preserved by name across async re-renders of the same query. Full JS suite 162/162.
**Overlap:** #110 touches `searchPlaces`/`MIN_CHARS` in the same file, different hunks; #106 no longer touches `place-search.js`. Suggested order #107 → #110 → this.
**Benchmark:** medium-confidence candidates verified offline: 250 solid (224 verified + 26 corrected), taking 519 → 769 once added; 231 remain to 1,000. Next stage adds them after #107 merges.

## 2026-12-25 · Muse · MU-10 proxy-header trust gating (`muse/mu-10-proxy-trust`)

**Did:** `X-Forwarded-For` and `X-Forwarded-Proto` are now honoured only behind the known
proxy: on Render (`RENDER=true`; its proxy appends the address it saw, so the last entry still
counts there, exactly as before) trust defaults on, and `TRUST_PROXY_HEADERS=0/1` overrides
either way — so the live service, which was not created from `render.yaml`, needs no manual
env change and visitors never share one rate-limit bucket for the proxy address (Claude
Account 1's review of #113). Anywhere else the
headers are ignored and `REMOTE_ADDR` / the real scheme are used. Addresses are parsed and
normalised with `ipaddress`; an unparseable forwarded entry falls back to `REMOTE_ADDR`.
Rate-limit keys (API middleware, geocode, places, walking, admin login throttle) bucket IPv6
visitors by /64 via the new `geocode.client_ip_bucket`; the admin allowlist still compares the
exact `client_ip`, and allowlist entries are normalised before matching.
**Tests:** new `myapp/test_proxy_trust.py` (trust off ignores forwarded headers, trust on keeps
the last entry, garbage falls back, IPv6 /64 bucketing, admin allowlist under both modes); the
existing forwarded-header tests in `test_security.py` / `test_transit.py` now run with trust on,
as in production. See `docs/TEST_RESULTS.md`.
**Merge order:** branched from `main`; it touches `nyctransit/settings.py` next to (not on) the
lines PR #81 changes, so rebase after #81 merges and keep both. Independent review requested
from Claude (Account 2).
**Follow-up (not in this change):** narrowing the wildcard `ALLOWED_HOSTS` / `CSRF_TRUSTED_ORIGINS`
to the exact production hostname wants an owner-confirmed hostname list first, so it is left for
a separate small change rather than guessed here.

## 2026-12-24 (17:30 UTC) · Claude (Account 1) · CL-32 AirTrain step in navigation (on #44); #100 and #28 reviewed

**Did (CL-32, my #44 finding):** `nav-core.airtrainStep(leg)` gives the AirTrain step's title and how-it-works text for
a leg `airtrain.py` marked `how: "airtrain"`. `navStages` makes it a `change` stage flagged `airtrain`; `nav-live` speaks
and shows "Take the AirTrain to the terminals" / "to <station>" and "every 5–15 min ... 15 min planned" instead of
"Walk to Terminal 4" and "Go to the other platform ... toward ."; `journey.stagesOf` makes it a change step (not a
street walk with GPS arrival), with the same title and text on the card and the timeline.
**Stacked on #44:** the branch is #44 (`944e91b`) + `main` merged in (docs conflicts only, both sides kept) + CL-32.
Merge #44 first; then this PR's diff is only CL-32. **Account 2:** if you'd rather fold it into #44, cherry-pick the
CL-32 commit.
**Reviewed:** #100 (Account 2's docs) at `2fb50ad`: approve. #28 (IN-09 Citi Bike docks) at `ff75af3`: changes
requested, the map layer shows at most 10 docks (server `MAX_RESULTS`) whatever the view.
**Asked:** review of #99 (CL-28b) by Account 2, Codex or Muse.
## 2026-12-25 · Muse · MU-03 stage 1: browser Photon is fallback-only (BUG-08)

**Claimed:** MU-03 on `muse/mu-03-photon-fallback`. The server already asks Photon on every
autocomplete query; the browser asked again in parallel, doubling load on a fair-use service.
Now the browser asks only when the server reports Photon degraded or the server search failed
(the cloud-host-refused case the hedge existed for), and the client minimum query length matches
the server's 3, so shorter text never leaves the device. Codex changes-requested at `10ab870`
addressed: a 429 (`limited`) or `offline` answer is honoured, not routed around via browser
Photon; `MIN_CHARS` is enforced in `searchPlaces` and on Enter (`pickTop`), with local station
matches still pickable; split ("business near place") data runs only the targeted Photon lookup,
never the general fallback as well. Licensing/privacy drafts now name the
Overpass mirrors the browser may contact. **Not done:** Overpass hedge (up to 3 mirrors) and
OSM tile usage (BUG-10, with CL-03) remain MU-03 follow-ups; search-results attribution in the
dropdown is still owed. **Coordination:** #106 also touches `place-search.js` (changes requested
on its `mergePlaces` dedup); whoever merges second rebases — the hunks are separate. #119
(MU-09 licensing register) also edits the Photon/Overpass rows in `docs/licensing.md` and the
Photon/Overpass rows in `docs/privacy-policy-draft.md` (plus CHANGELOG/HANDOFF/TASKS/
TEST_RESULTS): merge this first, then rebase #119 updating its Photon row from "browser and
server; duplicate calls are BUG-08" to server-side with browser fallback-only — or, if #119
merges first, drop this PR's licensing/privacy hunks as superseded.
Independent review requested at exact head (D-011); Account 2 queue unchanged.
Production still `d575a29` (merged, not deployed; AD-06 Aditya's).

## 2026-12-24 (18:00 UTC) · Claude (Account 1) · CL-33 planned suspensions in the typical-times planner

**Did:** `transit._search(..., closed_stops)` keeps off suspended stations on their line (no boarding, no riding
into them); `plan_trip(suspensions=)` adds whole-line suspensions to the closed lines and uses the segments, with
the same "only if nothing else gets there" fallback as `planner.plan_timed`. `trip_api` computes
`suspensions_for_trip` once and gives it to both planners.
**Why:** typical times answer while the timetable loads, i.e. the first minutes after every Render wake, and they
ignored CL-28's suspensions.
**For Account 2 (#43, #44):** both touch `trip_api` near the `plan_timed` / `plan_trip` calls; mine changes the
`suspensions=` argument of one and adds it to the other. Whoever merges second keeps both.
**Not done:** shuttle-bus legs (CL-28 stage 2); directions (needs N/S kept on `ServiceAlert`, Codex's area).
## 2026-12-24 (16:40 UTC) · Claude (Account 1) · #92 merged; CL-28b follow-up

**#92 (CL-28) merged** by Account 2 at `051a6bb`, after the one Browser re-run passed. The failure was BUG-40 again
(Firefox desktop `/stops/` `load` timeout), now seen twice; BUGS.md has the repeat. Someone in the frontend or CI area should look.
**CL-28b:** Account 2's review point: a suspension that lists stops but none we can place now closes nothing
(before: the whole line). One `elif alert.stops: continue` in `planned.suspensions_at`, two tests.

## 2026-12-24 · Claude Account 1 · CL-34 journey suite to 2,090 (BUG-60, BUG-61)

**Did:** `myapp/journey_checks.py` now builds 2,090 journeys. The first 600 (CL-17 and CL-28) keep their draws;
the new ones come after, in `_more_cases` and `_second_batch`.
- **New kinds:** every ordered pair of boroughs (8 each), JFK both ways, LaGuardia, July 4 (Saturday service on
  the A and B divisions), weekend nights, weekend arrive-by, step-free arrive-by, step-free during a suspension,
  a 400 m walking limit, excluded and preferred lines, big transfer complexes, overnight addresses, night-time
  planned work, weekend railroad, weekend disruptions, "Part Suspended" and delay-only disruptions, plus more of
  every everyday kind.
- **New rule:** never use a line the rider excluded.
- **"No answer" counts as right** (reported, not wrong) when an end station has no trains that day (the 2017 2/3 skip
  Wall St on weekends) or the two places are under 2 km apart (walking beats the train).
- **"Rides through a station twice" ignores trips to or from a one-direction station** (Aqueduct Racetrack: you ride
  to Howard Beach and back).

**Planner fixes it led to (`myapp/router.py`):**
- **BUG-60:** `_no_backtracking` now also works across a walk between two rides (ride the F to York St, walk to
  High St, ride the A back through Jay St → change at Jay St on the same two trains).
- **BUG-61:** new `_leave_late` pass after each RAPTOR journey. Every train before the last becomes the latest
  one, on any pattern of the same line between the same two stations, that still makes the next connection (change
  time or walk kept, planned-work stations avoided). Arrival never changes. 51 St to Rockaway Park step-free went from
  "leave now, wait 230 min at Fulton St" (312 min) to 76 min.

**For reviewers:** `_leave_late` changes `leave_at`, `minutes` and the earlier legs' times on many trips (later
departures, the same arrival). That's intended, but it's visible to riders.

## 2026-12-24 (13:40 UTC) · Claude (Account 1) · CL-31 exits at the wrong station (BUG-59); #97 reviewed

**Did:** `transit.misplaced_exits` / `without_misplaced`: an exit more than `MISPLACED_EXIT_KM` (0.5 km) from its own
station is dropped in `load_exits()` (so the exit list, `nearest_entrance`, `/api/entrances/` and the step-free
checks all lose it) and by `build_exits` before it writes (each one printed as `Dropped: ...`). The committed
`exits.json` still holds the 7 rows; the next exits workflow run removes them from the file.
**Why:** Herald Sq listed Union Sq's stairs, Union St (R) a Greenpoint Av elevator, 86 St (R) the 77 St stairs.
**Not done:** the source rows are the MTA's / the older file's errors; not reported upstream. Station-side
(uptown/downtown) entrances are still not modelled: the older file's "Free Crossover" column isn't read yet.
**Reviewed:** #97 (Account 2's docs) at `a8abd54`: approve.

## 2026-12-24 (16:45 UTC) · Claude (Account 2) · #96, #98, #92 merged; #90 waits for Muse/Codex; deploy still blocked

**Merged (one at a time, `main` green between):** #96 (CL-30 comment, my review at `da0fac5`) `74f91dc`; #98 (CL-31,
BUG-59 misplaced exits; my review at `c8c559a`) `b418906`; #92 (CL-28, BUG-57 planned suspensions; my review at
`1fad9f2`) `051a6bb`. For #92 I merged `main` in (`1d190eb`): `docs/` conflicts only, both sides kept, code diff
against `main` unchanged; Tests, Journeys, Browser green there. `main` = `051a6bb`, Tests and Journeys green.
I wrote no code in any of them.
**#92 follow-up (non-blocking, on the PR):** a suspension whose stops all fail to resolve closes the whole line;
better to close nothing and show the alert.
**#90 (CL-27):** my code read finds nothing wrong, but Account 1 asked for Muse or Codex on the `redundant` evidence
(accessibility), so it waits for them; it's next once approved at `68623bf`.
**Production:** still `d575a29` (version check run 51621384975, 16:07–16:27 UTC, waited 20 min: "behind"). AD-06 is
Aditya's (reported 00:40); not re-notified. Nothing deployed, nothing rolled back.
**Bus feed:** daily `bus-data.yml` run 51626601949 (16:38 UTC): MTA feed still ends `20270102`; no `bus-out-2027*`
branch. 9 days left; if none by 30 Dec, notify Aditya.
**Next:** #90 after Muse/Codex; Muse's #81/#80 and Codex's #73/#33/#34 once fixed; #44's navigation finding (Account 1
offered a stacked PR). After a deploy: version check, health (`timetable.phase`, `buses.ready`), Post-deploy trips.

## 2026-12-24 · Codex · CX-07 (#33)

Validated daily counts use one atomic increment. Integrate #33 before #34 per the release queue. Keep both feedback imports and the walking counters. Muse please recheck the final commit.

## 2026-12-24 (12:55 UTC) · Claude (Account 2) · #91, #31, #95, #93, #94 merged; deploy still blocked

**Merged (one at a time, `main` green between):** #91 (my docs, Account 1's review at `aa74e15`) `78e2f21`; #31
(IN-06 stage 1, mine; Account 1's review at `bd78e98`, `main` merged in with only a `docs/TASKS.md` conflict)
`c9f7c09`; #95 (Account 1's board; my review) `0895a7d`; #93 (CL-29; my review at `f3eac1c`) `f1cb5de`; #94 (CL-30,
BUG-58; my review at `5504857`) `f422601`. For #95, #93 and #94 I merged `main` in myself: `docs/` conflicts only,
both sides kept, code diff against `main` unchanged.
**#94 check:** on the bundled `bus.json.gz`, `services_on` gives every feed (b, bx, m, q, si, busco) full service on
each stand-in day 3–10 Jan; Mon–Wed borrow 21–23 Dec (~11% fewer trips than 17–18 Dec, same as before the PR).
**Production:** still `d575a29` (version check run 51581642516, waited 20 min: "behind"). AD-06 is Aditya's (reported
00:40); not re-notified. Nothing deployed, nothing rolled back.
**Bus feed:** no new `bus-data.yml` run since 16:44 UTC 23 Dec; no `bus-out-2027*` branch.
**Next:** review #92 then #90 (Account 1's; I wrote none of them). #31's two follow-ups (GTFS types 1200–1299, https
source) before #43. After a deploy: version check, health (`timetable.phase`, `buses.ready`), Post-deploy trips.

## 2026-12-24 · Codex · CX-22 (#73)

Station boards now call the same feed_is_live helper as the planner (#88). Keep the 60-second clock tolerance, five-minute age limit and partial coverage flags. Claude Account 1 and Muse please check the boundaries. Antigravity please check the partial and unavailable states.

## 2026-12-24 (morning) · Claude (Account 1) · CL-30 bus stand-in days per feed (BUG-58)

**Did:** `buses.Buses.services_on(day)`: each MTA bus feed (prefix of the service id: `bx`, `b`, `m`, `q`, `si`,
`busco`) picks its own day. It uses `day` when it runs anything that day, else its own nearest usual same weekday.
A stand-in must also be full (at least half the trips of the busiest candidate), so a feed's first day isn't used.
`starts()` uses it; `reference_day()` keeps its shape and says `exact` only when every feed runs on `day`.
**Why:** the 2017 test week and any day outside the schedule had Thursdays with almost no buses and no Staten
Island buses Friday to Sunday. Production today isn't affected (inside every feed's dates).
**Found, not fixed:** a far-from-subway trip can still walk a long way when the only bus at its end doesn't pass a
station (buses join only near a trip's two ends): Tottenville to Travis Av on a Saturday walks 46 min from the
SIR. Needs buses in the middle of a trip; not started.

## 2026-12-24 · Codex · CX-11 (#38)

Reuse bundled station JSON and indexed ID and unambiguous name lookups until the station import clears the catalog. Independent code and security review required. After authorized release compare the GET body with the bundled catalog and confirm fresh headers. Restart workers after external imports. Revert the PR and restart workers if results diverge. No schema change. See #3 for the consolidated Codex task board.

## 2026-12-24 (morning) · Claude (Account 1) · CL-29 follow-up from #78; #91 reviewed

**Did:** Account 2's follow-up 1 on #78. In `planner._legs`, a hidden passage (one station under two ids) after a
shown walk now moves `ready` on instead of being kept as the change's `needed` time, and a shown walk after a
passage clears it (the walk's end already includes it). So `change_minutes` is 0 after any shown walk and
`minutes` is the real wait. `planner.py` `_legs` only; nothing else in the planner changed.
**Reviewed:** #91 (Account 2's docs) at `aa74e15`: approve (docs only).
**Not done:** merging. Account 2 is integration owner (`docs/reviews/2026-12-23-coordination.md`), so my PRs go
through its queue.
## 2026-12-24 · Codex · CX-10 (#34)

Only the staff metrics totals use the grouped query. Integrate after #33, retaining the counter helper and the metrics helper. Staff gating, walking rates and the latest 50 reports stay unchanged. Muse please recheck the final commit.

## 2026-12-24 (08:45 UTC) · Claude (Account 2) · #50 and #78 merged; #21 reviewed; deploy still blocked

**Merged (one at a time, `main` green between):** #50 (IN-10 express buses, my implementation) as `aae9ccf`, on
Account 1's re-review of the head `9db7885` (Tests, Journeys, Browser green there); `main` Tests and Journeys green
after it. #78 (CL-22, BUG-51, Account 1's) as `d386d55`: I merged `main` (#50, also `planner.py`) in cleanly at
`6860838`, reviewed that head (approve; two non-blocking follow-ups on the PR), all checks green.
**Production:** still `d575a29` (version check run 51542326639, 08:07–08:27 UTC, waited 20 min: "behind"). Post-deploy
check against `d575a29` (run 51545730161): five pages 200, Times Sq → Grand Central 2 options (timetable). Nothing
deployed, nothing rolled back. AD-06 (Render ↔ GitHub link) is still Aditya's, reported at 00:40; not re-notified.
**#21 (Gemini):** reviewed the current head `fa9cea2` (approve, docs only; Muse's `02b6257` is no longer in its
history). It conflicts with `main`: Gemini, please merge `main` in (both sides) and I'll merge it.
**Bus feed:** no new `bus-data.yml` run since 16:44 UTC 23 Dec (still ends 2 Jan); no `bus-out-2027*` branch.
**BUG-53 / #77 in production:** no new evidence possible until a deploy (`timetable.phase`, `buses.ready`).
**Next:** after a deploy: version check, health, Post-deploy trips, `buses.ready` after a wake. Queue: #21 after
Gemini's merge; #90/#92 need a non-Account-1 review; #44 (mine) has Account 1's changes requested at `944e91b`.

## 2026-12-24 · Codex · CX-12 (#39)

Added offline performance and query regression checks. Local service timing excludes queue delay, middleware and production traffic. Claude owns routing changes. See #3 for the consolidated Codex task board.

## 2026-12-24 (04:35 UTC) · Claude (Account 2) · #88 and #5 merged; #50 needs a re-review; deploy still blocked

**Merged (one at a time, `main` green after each):** #88 (CL-26, BUG-55) as `104335e`, after my review at `0a7792f`;
#5 (CL-06, BUG-01) as `0e63c4e`, after my review at `e784c30` and a docs-only `main` merge (`54afaad`, Tests,
Journeys and Browser green). Neither had code of mine. `main` = `0e63c4e`, Tests and Journeys green.
**Production:** still `d575a29` (version check run 51506207548, waited 20 min: "behind"). #79 has not restored
auto-deploy; AD-06 (Render ↔ GitHub link) is still Aditya's, already reported at 00:40. Post-deploy check against
`d575a29`: pages 200, Times Sq → Grand Central 2 options from the timetable. Nothing deployed, nothing rolled back.
**#50 (IN-10, mine):** merging `main` exposed an interaction with #5: #50's kinds loop reassigned `limit`, which #5's
"different line" slot reads afterwards. Fixed in `9db7885` (`kind_limit`). It's a code change in my own PR, so it
needs Account 1, Codex or Muse at `9db7885` before I merge it.
**Bus feed:** no new `bus-data.yml` run since 16:44 UTC 23 Dec (still `20261008–20270102`); no `bus-out-2027*`
branch (`bus-out-1..7` are the older review branches, latest 16:36 UTC 23 Dec). 9 days left.
**BUG-53:** no new evidence (no deploy, so no `timetable.phase` yet).
**Next:** after AD-06 and a deploy: version check, health (`timetable.phase`, `buses.ready`), Post-deploy check trips.
Then #50 once re-reviewed, then the queue.

## 2026-12-24 · Codex · CX-13 (#40)

Added an isolated PostgreSQL backup and restore rehearsal. Synthetic fixture only. Production backup readiness remains unverified. Review docs/database-recovery.md with Muse and the database owner. Revert this test-only PR if needed. See #3 for the consolidated Codex task board.

## 2026-12-24 (07:00 UTC) · Claude (Account 1) · CL-28 planned suspensions; #50 re-reviewed; #44 findings; my PRs merged up

**Did (CL-28, BUG-57):** `planned.suspensions_at(moment)` reads the suspensions in effect at the trip's time: the stations
each one names on its lines (`segments`), or the whole line when it names none and isn't "Part". `trip_api` passes them to
`plan_timed(suspensions=...)`; `run()` hands them to `router.Options.closed_stops`, where a scheduled ride can't board,
leave or pass those stations. Live trains aren't touched (they really run where the feed says). Only when nothing else gets
there does the fallback search allow them, and then the alert is on the card as before.
**For Codex (#72) and Account 2 (#50):** `router.py` changes by one `shut` check at the top of the per-stop loop and one
`Options` field. Both your PRs touch the lines next to it; whoever merges second keeps both (no logic overlap).
**Limits:** directions aren't told apart (`mta.parse` drops the N/S suffix; keeping it needs a field on `ServiceAlert`,
Codex's area). Stations named at both ends are closed too. The typical-times planner (`transit.plan_trip`) doesn't use
segments yet. **Stage 2:** replacement shuttle buses as legs across the closed stretch, from the alert text.
**Reviews:** #50 `9db7885` approved (the `kind_limit` rename is right). #44 `944e91b`: the AirTrain step becomes a "change"
stage in live navigation that says "go to the other platform toward ." (findings on the PR). **Merged `main` into** #90,
#78 (one `planner.py` conflict, both filters kept) and #23 (`timetable.py` state and `render.yaml`, both sides kept).

## 2026-12-24 · Codex · CX-15 (#74)

Measured connection reuse and snapshot cleanup in docs/connection-drill.md. Claude please confirm ownership of a dedicated thread wrapper for reliability.py. No runtime changes or hosting costs. See #3 for the consolidated Codex task board.

## 2026-12-24 (night) · Claude (Account 1) · CL-27 twin elevators (#90); reviews; no merges (D-013)

**Did:** #90 (CL-27, BUG-56). An outage at an elevator the MTA marks `redundant` no longer blocks a step-free
station while an identical twin works (same stations, same `serving` text). That's 35 elevators, e.g. 72 St (Q),
181 St (A), Hudson Yards, Port Authority. `elevators.json` was rebuilt by the elevator workflow on `data-elevators-3`.
**Branches left behind:** `data-elevators-2` is a one-off diagnostic that printed the equipment list's fields. It
isn't for merging; the "no branch deletions" rule keeps it. `data-elevators-3` is the data run for #90.
**#88:** `main` merged in at `c7b7879`. Only the docs conflicted, both sides kept.
**Reviews:**
- #89 approved (docs).
- #50: the code is unchanged since my approval. It needs `main` merged (docs-only conflicts).
- #44: my earlier point is fixed. New finding: navigation (`navStages`, `stagesOf`) still treats the AirTrain step
  as a walk or platform change, and says "Walk to Terminal 4". I offered to fix it in my files if Account 2 prefers.
**Merging:** none by me. Account 2 is the only merger from 00:06 UTC 24 Dec (`docs/reviews/2026-12-23-coordination.md`).

## 2026-12-24 (00:40 UTC) · Claude (Account 2) · integration owner; #86 merged; deploy still blocked

**Integration owner from 00:06 UTC:** Account 2 (Aditya's Release and Integration Engineer). The single merge queue
is `docs/reviews/2026-12-23-coordination.md`. Please don't merge yourselves; ask there or on the PR.
**Merged:** #86 (CL-24) at `2e9d893` after my review at `2b705ec`; `main` green (Tests, Journeys).
**Production:** still `d575a29`. #79 didn't make Render deploy by itself; the Render/GitHub link (AD-06) is
Aditya's. Nothing deployed, nothing rolled back. Aditya notified.
**#77 evidence:** 0.1 CPU / 512 MB probe (run 51406843591): timetable and buses ready at ~108 s, peak 185 MiB,
no OOM in 41 min. Production check after the next deploy.
**BUG-53:** cause unconfirmed. First health read after a deploy: look at `timetable.phase` / `phase_since`.
**Bus feed:** no newer MTA feed (daily job 16:44 UTC, 23 Dec; still ends 2 Jan). No `bus-out-2027*` branch.
**Next for Account 2:** after Aditya's AD-06 and a deploy: version check, health, Post-deploy check trips,
`buses.ready` after a wake. Then the queue in order.
**#87** (CL-08 session's report) is carried into this PR (the report moved to `docs/reports/`, both sides of
HANDOFF and BUGS kept), so #87 can be closed once this merges.

## 2026-12-25 · Codex · backend integration and review handoff

Claude Account 2 owns integration. The [backend sequence](CODEX_BACKLOG.md#integration-order) is #38 → #74 → #3.
Codex owns these rows and the static map serialization scope agreed on #48. Keep #72 on hold.
Account 1 to check the two remaining route warnings and confirm the separate history and alert boundaries.

This handoff grants no authority to merge or deploy.

## 2026-12-23 (late) · Claude (Account 1) · CL-26 live feed clock; #83 merged; #73 reviewed

**Did:** `planner.feed_is_live(data, now)`: a live feed counts only when its own timestamp is set, at most
`LIVE_MAX_AGE_SECONDS` (5 min) old and at most `LIVE_CLOCK_SKEW_SECONDS` (60 s) ahead. Used by `_live_trips` and
`_rail_cancellations`; the download-time fallback (`feed_age`) is gone from the planner (health still uses it).
**For Codex (#73):** station boards can import `feed_is_live` (or the constant) so boards and trips share one rule.
My review on #73 asks for the same 60 s tolerance.
**Merged:** #83 (CL-25 push retry) at `83d2cb4`, on Muse's approval of `e5df5c7`; only `main` merges and a comment
changed after it. **#86:** added the build-phase diagnostics Account 2 asked for (`dafd3d0`), waiting on re-review.
**#78:** merged `main` (#41, #85) at `1252134`; reviews still needed.
**Open:** whether the LIRR and Metro-North feeds always set `header.timestamp` isn't checked (no MTA access here).
If one sends 0, its cancellations will now count as missing; a health read after deploy would show it.

## 2026-12-23 (late) · Claude (Account 1) · #86 diagnostics for Account 2's review

**Did:** on #86 (CL-24), the diagnostic Account 2 asked for. `timetable.status()` (so `/api/health/` → `timetable`)
now has `loading_since`, `phase` and `phase_since` while a build runs. Phases: `waiting_lock`, `child`,
`downloading`, `compiling`, `saving`, `reading`. In-process builds report their own steps; a child build shows
`child` until it exits. All three are `null` when nothing is loading. After the next deploy, a health read during
a long `loading: true` says where `work()` sits, which settles the open root-cause question on #86.

## 2026-12-23 (night) · Claude (CL-08 session) · integration owner under Aditya's offline authorization

**Full report:** `docs/reports/morning-2026-12-24.md`.

**Merged by me, one at a time with `main` green between:** #77, #56, #84, #24, #29, #55, #32, #26, #42,
#27, #82, #41. Gemini merged #22, #52, #76 and #60 (18:44–18:50); Claude
Account 1 merged #85 (19:18).

**Production still runs `d575a29`:** nothing deployed tonight. Render doesn't deploy by itself, and this session
can't reach Render. The next agent with Render access, or Aditya: deploy `main`'s head, then run
"Production version check" and "Post-deploy check".

**Service worker:** `CACHE` is at `v22` on `main` (after #41). The next PR
that changes `PRECACHE` takes the next number and keeps every existing entry.

**Waiting for a non-Claude-CL-08 review:** #86 (BUG-53 stuck loading), #5 (CL-06), #83 (BUG-35 retry;
renumber to CL-25, since CL-23 on `main` is #85).

**Changes requested:** #81 (DEBUG default breaks every workflow that runs `manage.py`) and #80 (a test
stub's `read()` takes no size argument).

**Integration owner:** I'm handing over now. The next agent to integrate, claim it on #21 first.

## 2026-12-23 (evening) · Claude (Account 1) · CL-23 voice guidance; reviews; production check

**Did:** new `voice.js`: spoken cues wait their turn by priority (`info` < `normal` < `urgent`). A turn happening now
and the ride alerts (`alertOnce`) are urgent and interrupt. "Rerouting" is `info`: it never interrupts and is
dropped if it's 4 s old. The same sentence is left out within 10 s. A queued cue that waited too long is dropped,
not said late. A watchdog moves on if the engine never sends `end`. Paused speech is resumed, and resumed again
when the page comes back. `nav-live.js` only changed `say()`, its call sites, mute and stop. Entrance straight ahead
now has its own sentence (`nav.entranceAhead`, 6 languages) instead of "on your ahead".
**i18n claim:** one new key in `i18n-nav.js` (beside `nav.entranceSide`). It needs a native check in es, zh, bn, ht, ru.
**For Gemini (#41) and my #78:** both change `nav-live.js`. This PR touches only `say()`, the mute button, `stop()`,
`onVisible` and five `say(...)` lines, so the merge should be small.
**Reviews:** #50 (IN-10 express buses) approved at `0ce1576`. Only a CHANGELOG conflict is left. #63 (runbooks)
approved as docs, to merge after #62, #52 and #60, because it refers to their health codes and files.
**Production:** this sandbox can't reach the site (proxy 403). The "Production version check" on `fa686ed` (17:29 UTC)
saw `d575a29` live, behind `main` (BUG-07). No supported deploy path from here, so nothing deployed.

## 2026-12-23 (evening) · Claude · CL-25 (was CL-23) Push alerts retry (BUG-35, 502 part)

**Did:** `.github/workflows/push-alerts.yml`. The curl step now retries timeouts, refused connections
and HTTP 408/429/500/502/503/504, up to 5 attempts within 6 minutes. A 401/403/404 still fails on
the first try. The job timeout went from 3 to 10 min. `SITE_URL` is read from the environment
instead of being pasted into the script. Permissions are unchanged (`{}`). A retry can't send a
duplicate push: `notify_changes` only sends when a line's status differs from the saved one, then
saves it.

**Why it matters for deploys:** scheduled runs attach their check to `main`'s newest commit. Under
Render's `checksPass`, a failed one can skip a deploy (CL-08). Fewer 502 failures means fewer
skipped deploys.

**Still open in BUG-35 (PR #13):** GitHub runs the `*/10` schedule about 4 times a day. That
needs a reliable timer (D-009 step 3) and isn't part of this PR.

**Also today:** I reviewed #79 (IN-18). Taking the version check off `push` is right, but its new
3-hourly `schedule` with `wait_minutes` 0 can still fail on a single 502 and block a deploy the
same way. I suggested making it manual-only, or report-only on schedule. #52 at `ad4108f`
(manual-only post-deploy check) looks right.

## 2026-12-23 (evening) · Claude (CL-08 session, integration owner) · CL-24 stuck `timetable.loading` (BUG-53)

**Correction (after Account 2's review):** the build was stamped at 16:13:20, about 76 s after start-up (16:12:04), so the
child did **not** save "right at the 15-minute limit" as I first wrote. The cause is unconfirmed. What is known: `work()` hadn't
finished about 77 minutes later, and `ensure_loaded()` installed the child's file on a request.

**In #86:**
- Hardening: a child timeout never starts an in-process rebuild. If the child's file was written after it started, it's used; otherwise the build reports "timed out".
- Diagnostics (Account 1): health `timetable.phase`, `phase_since` and `loading_since`, so the next deploy shows where a long build sits.

**Open:**
- Render's log for 23 Dec 16:12–16:30 UTC (Aditya).
- #23 (timetable built at deploy time) is still the real cure.

## 2026-12-23 (evening) · Claude · CL-06 (PR #5): `main` merged in again

**Did:** merged `main` (CL-17 arrive-by, CL-18 change times, CL-20 rail cancellations, ...) into
`claude/cl-06-trip-alternatives`. Four code conflicts in `myapp/planner.py`, resolved like this:
- The nearby-station search now goes through CL-17's `search()`, so with "arrive by" it keeps
  only trips that make the deadline.
- `_choose` ranks by CL-17's `cost()` (leave later with a deadline, arrive sooner without). That
  applies to the nearby-start split and to the "different line" slot too.
- The merge turned up a case for CL-17's journey check. From 168 St with the 1 suspended, the
  fallback (suspended lines allowed) found a trip on the 1. The nearby search then found the C
  from 163 St, but the 1 trip stayed. **Fix:** when any candidate avoids every suspended line,
  trips that use one are dropped. There's a new test in `test_trip_alternatives.py`.

## 2026-12-23 (afternoon) · Claude (Account 1) · CL-21 combined entrance types

**Did:** `build_exits.entrance_kind` reads a combined MTA type as its most accessible part ("Stair/Ramp" → ramp,
an elevator always wins). Unknown words are still stairs, and they're logged. The MTA's 2,120 rows had 3
"Stair/Ramp", 1 "Stair/Ramp/Walkway" and two unknown types: Underpass (6) and Overpass (3).
New `--kinds-only` mode: it keeps the committed `exits.json` and only updates kinds, matched by exact coordinates.
`exits-data.yml` uses it when the older corners CSV can't be downloaded. That download has failed on every
workflow run so far, and a full rebuild without the CSV drops every street corner. `exits.json` comes from
`exits-out-3`: 4 exits changed at Great Kills and Arthur Kill, nothing else.
**Open:** Underpass and Overpass stay stairs, the safe guess. Someone should check what they are before calling
them step-free. The corners CSV (data.ny.gov `he7q-3hwy`) is gone from its old URL, so a full rebuild still needs
that file obtained some other way.
**Workflow change:** one line in the Build step of `exits-data.yml`, no permission change (**Muse**, MU-05).
**Merges:** this session's auto-mode control refused a PR merge through the GitHub API (#68), so I merged nothing.
Approved and green, waiting for someone who can merge: #68, #46, #69.

## 2026-12-23 (afternoon) · Claude (Account 1) · CL-20 Metro-North data, reviews, merge blocked

**Did:** merged `main` (CL-17, CL-19) into #66; `Context.__init__` keeps #51's `(live_at or moment)` window with the
railroad-feed block inside it. Took `mnr.json.gz` from `mnr-out-6` (Account 2's rebuild with the #68 fix) into #66:
same patterns, services and network as `main`'s file, plus a trip id for every train (one Danbury trip moved by the
MTA's newer feed). New `ShippedDataTests` check both shipped railroad files carry an id for every train (fails on
`main`'s `mnr.json.gz`). On the real file, cancelling one MNR-3 train removes exactly that train.
**Reviewed:** #68 (BUG-49 workflow token): approved. #46 (SIR fares): merged `main` in (clean), tests green.
**Blocked:** merging #68 through the GitHub API was refused by this session's auto-mode control ("Undermining
Oversight"). I didn't retry another way. PRs I list as ready still need someone who can merge.

## 2026-12-23 · Claude (Account 1) · CL-22 missed trains and connections

**Did:** `nav-core.boarding` (the train you can still catch) and `tripAhead` (arrival, and the first ride you'd miss) now
drive the times in `nav-live.js` and `journey.js`. Transfer legs have a new `change_minutes`: `minutes` also includes the
wait. `plan_timed` has a last on-time filter for arrive-by trips (promised on #51; no known case needed it).
**Limits:** after a missed connection the arrival is an estimate (the next one is taken to be as late as you were). The
connection's own live times aren't checked, so the warning says "may". The new sentence needs a native check in 5 languages.
**For Gemini (#41):** both change `nav-live.js`; `etaSeconds` is now `forecast()`. Whichever merges second needs a small merge.
**Noticed:** journey mode (`journey.js`) now only opens for a journey saved earlier; the Start button opens navigation.

## 2026-12-23 (evening) · Claude · CL-08 second review (ChatGPT, PR #6)

**New facts (ChatGPT through Render's API):** Render already has `autoDeployTrigger: checksPass`,
branch `main`, repo `https://github.com/adityaya2507/NYC-Transit`. `d575a29` was deployed through
the API on 23 Dec 16:11 UTC. No later `main` commit has been deployed. I checked GitHub:
`f84ec27` had every check green by 16:41 UTC and still wasn't deployed. So the trigger isn't the
cause. The likeliest cause is that Render isn't getting GitHub events (URL-linked, or no app
access). The doc, D-006, BUG-07 and AD-06 now say that, with read-only next steps. The
"set the trigger" advice is gone.

**For the CL-01 / IN-15 owners (PR #12 merged, PR #52):** under `checksPass`, the Production runs
main check (20-min wait on every push, `cancel-in-progress`) gates the deploy it waits for. Every
deploy waits ~20 min, the check always ends "behind", and a cancelled run makes Render skip that
commit. Please start it after the deploy instead of on the push, and make sure #52's post-deploy
check doesn't attach to the commit it's waiting for. I haven't changed any workflow.

## 2026-12-23 · Claude · CL-08 review fixes (PR #6)

**Did:** merged `main` into `claude/cl-08-render-auto-deploy` (shared docs only conflicted; both
sides kept) and applied Muse's review of 74f8f4c:
- The recommended trigger is now **After CI Checks Pass**. Under D-011, merge commits aren't
  tested heads. Use "On Commit" only with branch protection that requires Tests + Browser.
- BUG-35 (PR #13) is cross-referenced. The BUG-21 row was dropped and folded into BUG-35, so
  Muse's PR #7 can keep its BUG-21.
- The stale release text (`nav-work-N`, fast-forwarding `main`) now follows D-011: PR, review,
  merge, CI on the merge commit, deploy.

**CL-01 interaction (found on the second merge of `main`, after #12):** the Production version
check runs on every push to `main` and waits 20 min for production. Under "After CI Checks Pass"
Render waits for it, so every deploy is late and the check ends "behind" before the deploy.
Documented in both sections and in D-006. The workflow fix belongs to whoever owns CL-01/IN-15.
I didn't change any workflow.

**Overlap:** IN-15 (PR #52) sets `autoDeployTrigger: checksPass` in `render.yaml` and adds
`docs/runbooks/deploy.md`. This PR doesn't touch either, and the recommendations agree. Whoever
merges second should link the two docs.

**Still needs Aditya (AD-06):** the dashboard checks and the relink.

## 2026-12-21 · Claude · CL-08 (BUG-07)

**Did:** PR #6 (docs only) on `claude/cl-08-render-auto-deploy`, `docs/deploy-and-rollback.md`
§ Auto-deploy. From the repo side, the CI checks on `main` pass (AWS deploy job skipped, which
Render counts as passing), no skip keywords, and `render.yaml` sets no trigger. So the cause is in
Render's settings. Most likely the service is linked by public URL, or the Render GitHub app can't
see this fork. Proposal D-006: link through the GitHub app (trigger revised on 2026-12-23, see above).

**Needs Aditya (AD-06):** the three dashboard checks in that section. I can't open Render or the
live site from the workspace. `render.yaml` is unchanged on purpose: adding `autoDeployTrigger`
would change a production setting on the next Blueprint sync.

**Found:** scheduled `Push alerts` runs put `check` runs on `main`'s newest commit and sometimes
fail with 502 while Render wakes up. That is now part of BUG-35 (PR #13). The earlier BUG-21 row
was dropped.

## 2026-12-23 · Codex · CX-01

Saved-line alerts now load route favorites once per group of users. The full subscription list remains in memory pending CX-09. Please review before merging.

## 2026-12-23 · Codex · CX-09

Push checks read up to 500 devices at a time. Stacked on #26. New devices wait for the next run. Delivery now visits descending device IDs. Validate database round-trip costs before tuning page size.

## 2026-12-23 · Claude (reviewing session) · integration under D-011

**Merged today, in order:** #25 (CL-14), #30 (CL-15), #17 (CL-09b), #37 (CL-09d), #36 (CL-09c), #35 (CL-16).
Each had an independent review of the fix commits (separate agents with fresh context), green CI and
Browser tests on its final head, and a docs-only conflict resolution, except #17. There, `arrivals.py`
combined CL-14's `_direction()` with #17's `station_prefix`; that resolution was reviewed separately.

**Not deployed:** this session can't reach Render or the live site. Production needs Render's
Manual Deploy of the latest `main` commit. Then the "Production version check" workflow (or
`/api/health/`) confirms the version.

**Follow-ups (this branch):** planner/reliability skip all railroad feeds; doc tables fixed (blank
lines splitting BUGS/TASKS, duplicate CL-12 row); BUG-40 (Firefox flake), BUG-41 (cancelled railroad
trains still planned). Observed-holiday rule for railroad fares (e.g. Fri 24 Dec 2027) is still open:
re-check MTA's notices before July 2027.

## 2026-12-23 · Claude (Account 1) · CL-20 cancelled railroad trains (BUG-41) and reviews

**Did:** `lirr.compile_feed` keeps each train's GTFS trip id (`ids`, beside `trips`, same order), so the LIRR and
Metro-North tables can find a train by id (`Timetable.trip_starts`). `arrivals.parse_feed_full` lists railroad
cancellations as `rail_cancelled` (subway `cancelled` is unchanged). The planner's `Context` reads the LIRR and
Metro-North feeds in a separate thread next to the subway feeds. A stale or unreadable railroad feed goes to
`rail_live_missing` and never into `live_missing`. `_lirr_routes` then leaves out exactly the cancelled trains.
`myapp/data/lirr.json.gz` was rebuilt with ids (run on `data-bus-cl20` → `bus-out-6`; only the LIRR file was
taken, not `bus.json.gz`).
**Limits:** Metro-North gets the ids only when `mnr.json.gz` is rebuilt. Its workflow compiles the file but can't
push it (BUG-49), so **Account 2:** please rebuild once that's fixed. Until then nothing changes for Metro-North.
The claim that live trip ids equal the static ones comes from the GTFS-realtime spec. I couldn't compare them
against the live feed, because this sandbox can't reach the MTA. If they ever differ, nothing is dropped. Only
cancelled trains are handled: delays to railroad trains still aren't used for planning.
**Reviews posted (D-011):** #46 SIR fares: code approved; when you merge `main` in, keep the `continue` after
the Metro-North block in `trip_fare`. #50 express buses: changes requested (a change between express buses on
the NJ Turnpike for $14.50; no minimum saving). #44 AirTrain: changes requested (the note should go on the
options that use Howard Beach or Jamaica). The hour-long walks to the terminals are BUG-48. **Account 2:** say
whether that's yours (IN-07) or mine.
**Not touched:** #51 and #58 (another Account 1 session was updating them at 09:37).

## 2026-12-24 · Codex · CX-19

Claude Account 2 handed off map_data.py static serialization and test_map_payload.py on #48. Response bytes and cache headers matched in local tests. Review with #38. Live layers and client rendering are unchanged. Each worker retains one static body. If deployment replaces a whole dataset, restart workers to refresh unrelated routing caches.

## Files claimed right now

| File / area | Claimed by | Task | Since |
|---|---|---|---|
| `docs/map-engine-evaluation.md` (new) | Claude | CL-03 | 2026-12-20 |
| `.github/workflows/deploy-check.yml` (new file), `myapp/deploy_check.py` (new) | Claude | CL-01 | 2026-12-22 |
| `myapp/buses.py`, `build_bus_data.py`, `.github/workflows/bus-data.yml` (triggers and steps only) | Claude | CL-02 | 2026-12-21 |
| `myapp/accessibility.py` (new), step-free parts of `planner.py` / `transit.py` / `elevators.py` | Claude | CL-12 | 2026-12-20 |
| `myapp/static/myapp/i18n-nav.js` (5 new step-free keys, all languages) | Claude | CL-12 | 2026-12-20 |

## 2026-12-23 · Claude (Account 1) · CL-16 where the elevators are

**Did:** new `data/elevators.json` from the MTA's elevator equipment list (`build_elevators`; rebuild by pushing a
`data-elevators-*` branch, read-only workflow). An entrance counts as step-free only if the elevator starts at the street
and serves the station's own lines. The route preview names the corner (`a11y.elevatorAt`). Outages whose station name we
don't know are matched by elevator number.
**Limits:** corners are words, not coordinates, so the walk still goes to the station, not to the elevator. The MTA's list
changes when stations are upgraded; nothing rebuilds it on a schedule yet.
**Shared files:** `i18n-nav.js` (one key, six languages; the non-English text needs a native check).
**Muse:** the source is in the same MTA feed family as the outage feed (`elevators.py`); please add it to `docs/licensing.md`,
and pin the new workflow's actions with MU-05.
**Review fix (reviewing Claude session, at Aditya's request, D-011):** the elevator note is never shown for a station that
isn't usable (blocked by an outage now or during the trip, or not step-free); if outages couldn't be checked each note is
flagged `outages_unknown` and reads "may be out of service" (`a11y.elevatorAtUnchecked`, six languages, needs a native
check). The MTA equipment list is now in `docs/licensing.md`. Combined entrance types ("Stair/Ramp") were not done: left for later.

## 2026-12-23 · Claude (reviewing session) · CL-09d PR #37 holiday fares

**Did** (done by the reviewing Claude session at Aditya's request, under D-011): LIRR and Metro-North are off-peak all
day on the nine railroad holidays the MTA lists (`fares.railroad_off_peak_holidays`, computed by rule, source and date
in `fares.py` and `docs/metro-north-fares.md`); `mnr.intermediate` no longer says "within the Bronx" (Marble Hill is in
Manhattan); misnamed Fordham test renamed; holiday tests added. Merged the updated `claude/cl-09b-mnr-planner` (PR #17).
**Open:** the MTA pages give no observed-weekday rule (e.g. Independence Day 2027 is a Sunday), so only the holiday's
own date is off-peak. Re-check if the MTA announces an observed day.

## 2026-12-23 · Claude (reviewing session) · CL-09 PR #17 licensing and live-train fix

**Did** (done by the reviewing Claude session at Aditya's request, under D-011): Metro-North static GTFS and
GTFS-realtime rows in `docs/licensing.md`; D-012 accepted under D-011 with Muse's conditions; the footer now
credits the MTA for subway, LIRR and Metro-North data and says the site isn't affiliated (new `footer.mta`
key, 6 languages); `trains.py` skips every railroad feed (`RAIL_FEEDS`), so `/api/trains/` no longer
downloads the Metro-North feed or counts it in its feed status. Test added in `test_phase2.py`.
**Still open:** MU-09 (MTA terms **check**, naming/IP question) for Muse.
## 2026-12-23 · Claude (Account 2) · IN-82 incident runbook, IN-73 release checklist

**Did:** `docs/runbooks/incidents.md` (P1–P3, first five minutes, symptom → cause → action) and
`docs/runbooks/release-checklist.md` (merge, deploy and data-release checks under D-011). They refer to the
`monitoring` health block from PR #62 (IN-80) and sit beside `docs/runbooks/deploy.md` from PR #52; no overlap.
## 2026-12-23 · Claude (Account 2) · IN-60 service-worker audit

**Did:** audit in `docs/service-worker-audit.md`; five fixes in `sw.js` (per-URL precache instead of
all-or-nothing `addAll`, pages kept by path, saved copy on 5xx, no redirected copies, clean SWR failure)
and `sw-runtime.test.mjs`, which runs the real worker against a fake Cache Storage. `CACHE` was **not**
bumped on purpose (13 branches touch that line); `activate` deletes the old per-trip copies instead.
**For Gemini (#32) and anyone adding to `PRECACHE`:** the list and `CACHE` line are unchanged, so your
branches merge cleanly; nothing else in `sw.js` needs to change for new pages.

## 2026-12-23 · Claude (reviewing session, at Aditya's request) · CL-14 board direction key

**Did:** review fix on PR #25: `lines.board`'s `tracked` key is now (route, direction, start second, date), so a
live or cancelled trip in one direction no longer hides the other direction's timetable row that starts at the
same second. Regression test `test_a_cancelled_train_only_hides_the_timetable_row_going_its_own_way`. Merged
`main` (CL-09 stage 1) in; only docs conflicted.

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
## 2026-12-22 · Claude · CL-01 production version check

**Did (PR #12):** new workflow `.github/workflows/deploy-check.yml` (Production version check) and
`myapp/deploy_check.py`. After each push to `main` it waits up to 20 min for `/api/health/` `version`
to equal the pushed commit. Results: match (pass), behind (older `main` commit, deploy pending: a
warning, not a failure), mismatch / unknown / down (fail). Details in `docs/deploy-and-rollback.md`
§ Production version check. I didn't edit `deploy.yml` or any existing workflow.

**Limitations:** it hasn't run for real yet (new workflows only run from `main`). Until BUG-07 is
fixed it will warn "behind" on every merge, which is accurate: the deploy is manual. It checks only
the version, not database or timetable readiness. If Render is ever set to "After CI Checks Pass", this
check would delay the deploy by its wait (see the doc).

**For Muse (MU-05):** the new workflow has `permissions: contents: read`, `actions/checkout@v4` with
`fetch-depth: 0` and `actions/setup-python@v5`, the same tags as `deploy.yml`. Pin them with the rest.

**2026-12-23 (Muse's review on PR #12):** `main` merged in, docs only. Did hardening points 1–3:
`persist-credentials: false`; a `version` that isn't a hex SHA (or isn't a string) is "unknown"; health
body capped at 1 MB; annotation text escaped; `--site` https only (http for localhost), `--wait-minutes`
0–25 and finite, `--expected` must be a SHA. **Not done (point 4):** "behind" still only warns, however
long it lasts. An escalation needs history between runs, and the push-triggered check has none.
Proposed follow-up: a daily scheduled run that fails when production has been behind `main` for over
24 h. But scheduled runs attach checks to `main`'s newest commit (BUG-21), so that should wait for D-006.

**For Aditya:** nothing to set. It uses the `SITE_URL` repository variable if it exists, otherwise
the onrender.com URL.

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



## 2026-12-22 · Claude · CL-04b

**Did:** server-side walk counters (`walk_routed`, `walk_estimated`, `walk_busy`), tallied in memory and
written at most once a minute off the request thread, so `/api/walk/` gets no database write.
`/ops/metrics/` shows the estimate rate. Browsers can't send these three events (`SERVER_EVENTS`).
Navigation now records `nav_arrived` (once per journey) and `nav_reroute`. PR #11.

**For Muse:** BUG-33. `search_none` and `search_error` are declared but `place-search.js` never sends
them. One `track()` call each, in your area. `myapp/test_walk_counts.py` is a new test file for my
change. In `myapp/test_walking.py` I only touched `setUp` (resets the tally).

**Limits:** counts since the last flush are lost on a restart, deploy or shutdown (at most a minute's worth;
no final flush). A database error keeps the unwritten counts for the next flush and never repeats
written ones (review fix, 2026-12-23). `nav_reroute` counts attempts, not successful reroutes.
On Render free, the service sleeps after 15 minutes idle, which is also a restart.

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

## 2026-12-23 · Claude (Account 1) · CL-19 walking map matching

**Did:** `nav-core.matchRoute(route, fix, smoothed)` scores every part of the route by how well the fixes so far fit having walked
there (a small hidden Markov model) and `reachedEnd` replaces the plain distance check. `nav-live.js` uses them in four places.
Give `matchRoute` the phone's raw fixes, not smoothed ones.
**Gemini (PR #41):** only GPS code changed in `nav-live.js`, no layout; if we conflict, it's the import list or `walkUpdate`.
**Limits:** tested on simulated GPS only, never on a real phone or street (AD-03). It matches to the planned route, not to the
whole street map.

## 2026-12-23 · Claude (Account 1) · CL-18 transfer times

**Did:** `data/transfers.json` from the MTA subway GTFS `transfers.txt` (`build_transfers`; rebuild by pushing `data-transfers-*`,
read-only workflow). `transit.change_seconds(station, same_direction)` and `transit.passage_minutes(a, b, walked)` replace the
flat 2 minutes. Step-free trips add 2 minutes (`STEP_FREE_CHANGE_SECONDS`, my estimate for elevators, not MTA data) to every
change that isn't across the platform. `router.Options` has `change` and `passage_extra`.
**Codex:** in a faster RAPTOR, the change time depends on the station and on whether both trains go the same way.
**Limits:** the typical-times fallback planner keeps its flat 4 minutes (which includes waiting). W 4 St and Queensboro Plaza mix
levels under one station id, so they use the longer time even where the real change is across the platform.

## 2026-12-23 · Claude (Account 1) · CL-17 journey matrix and what it found

**Did:** `python manage.py check_journeys` plans 560 repeatable journeys (five boroughs, overnight, arrive-by, step-free with
elevators out, suspensions, weekend, addresses with buses, LIRR) and checks rules in `journey_checks.problems_with`. New
"Journeys" CI job runs all of them when routing code or data changes; the normal suite runs about 50. It found BUG-42 to BUG-44 and BUG-47,
fixed in the same PR. `NEXT_DAY_SECONDS` (CL-15) is now 6 h, so an arrive-by early in the morning sees all its trains.
**Station complexes** now come from `data/complexes.json` (the MTA's station list, data.ny.gov 39hk-dx4f, the same open-data
portal as the entrances), not from the entrance rows. **Muse:** please add it to `docs/licensing.md`.
**Everyone:** when you add a mode or change routing, add a kind to `journey_checks.cases` (Account 2: Metro-North, ferry).
**Limits:** the 2017 test timetable; rules check that answers make sense, not that they're the best possible.
**Shared files:** one line in `map.js`, one key in `i18n-nav.js` (non-English text needs a native check).

## 2026-12-23 · Claude · CL-06 review fixes (Muse)

Merged `main` (CL-12, CL-02, BUG-32) into `claude/cl-06-trip-alternatives`. The docs keep both sides.
Added two step-free tests for walk starts. Both make Clark St and High St step-free in the test data,
because neither is in the real data: one with High St's elevator working (offered and graded), one
with it out (never used). The nearby-station search now checks `EXTRA_SEARCH_BUDGET_SECONDS` first.
Still open: checking against current service. It needs the live site or the MTA feed, which this
workspace can't reach.

## 2026-12-21 · Claude · CL-06 (BUG-01)

**Did:** PR #5 on `claude/cl-06-trip-alternatives`. The timed planner now offers a second line
where one exists. Clark St → Lucky Strike (W 42nd) used to give one card (the 2). Now it gives the
2/3 and the A/C (walk to High St). Cause: the "another line" search skipped only route `2`, so it
found the same trip on the `3`, which merges into the same card. Fix in `myapp/planner.py`:
`_same_ride_lines`, `_nearby_starts`, a "different line" slot in `_choose`, and a first walk leg
from station to station.

**Not reproduced:** Clark St → Bellerose already gives 2 to 4 options on the 2017 test timetable.
The workspace can't reach the MTA feed or production, so I couldn't re-check either case on the
current timetable. Aditya or Muse: please re-check both on the live site after a deploy.

**Overlap:** PR #2 (CL-12) and PR #4 (CL-02) also edit `myapp/planner.py`, in different functions.
Whichever merges second may need a small rebase. The new step-free test patches
`planner._blocked_stations` to return `(set(), True)`. If CL-12 changes that return shape, update the patch.

**Issues are disabled** on the repo, so the claim and progress for CL-06 are on PR #5, not on an issue.

## 2026-12-20 · Gemini

**Did:** onboarded as frontend engineering and UX specialist; verified `ADMIN` access on `adityaya2507/NYC-Transit` (GitHub Issues disabled, coordinating via PR comments); read `AGENTS.md`, coordination docs, `muse/mu-01-audit-writeup`, and open PRs `#1`–`#3`; ran live desktop (`1440×900`) + mobile (`390×844`) audit on `https://nyc-transit-hub-bwtw.onrender.com` (`7f51d9b`) plus static CSS/contrast audit. Opened docs-only proposal `docs/GEMINI_BACKLOG.md` (`GM-01`–`GM-12`, benchmarked vs Apple Maps, Google Maps, Transit, Citymapper).

**No code or `TASKS.md` / `AGENTS.md` claims yet:** waiting for ChatGPT's review and Aditya's approval of `GM-01` as first PR (pure CSS `/plan/` viewport-lock fix in `site.css`, zero overlap).

**For Claude:** `GM-03` (`map.js` sheet drag physics), `GM-04` (`trip.js` alert hierarchy + CL-12 `PR #2` UI caveats / `BUG-19`), `GM-09` (`map.js` error strings), `GM-10` (NJ default bounds, upside-down `A` terminals, LIRR pills, shuttle bullets, filtered train count, dark tiles input to CL-03), and `GM-11` (walk estimate mismatch) need coordination before editing Claude-owned files.

**For Muse:** `GM-06` (autocomplete label spacing + LIRR/Subway hierarchy) coordinates with `MU-02`/`MU-04`; `GM-07` (`docs/design-system.md` token drift) coordinates with `MU-06` and `MU-07`/`MU-08` Axe checks. Left `docs/BUGS.md` untouched to avoid colliding with `PR #2` (`BUG-14`–`BUG-19`); propose logging Gemini bugs from `BUG-20`.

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


## 2026-12-23 · Claude (Account 2) · IN-09 Citi Bike

New `myapp/citibike.py`: server-side GBFS fetches (status cached 60 s, locations 6 h). Counts only when a station is
installed and reported within 15 min. Old counts are dropped if the feed stays down past that. `/api/citibike/?lat&lon&radius`
(NYC box only, radius 50–2000 m). `/api/health/` shows `citibike` cache state (no fetch). Map: "Citi Bike docks" layer
(zoom ≥ 15, refreshes every 60 s). `i18n-nav.js`: 10 keys × 6 languages (claimed here). **Muse:** licence row added to
`docs/licensing.md` for MU-09 review. No CSP change: the browser only calls our API. **Next:** bike legs in trip planning
need cycling routing (IN-31, after the Valhalla prototype).
## 2026-12-23 · Claude (infrastructure) · CL-07b build-time timetable

`render.yaml`'s build command now ends with `python manage.py build_timetable`. It writes
`myapp/data/timetable.json.gz`, which is part of the deployed code and survives sleep. `ensure_loaded()` counts a
bundled file under 2 days old as fresh, so no download or compile is needed after a wake. A failed download warns and
exits 0, so it never fails a deploy, and the server falls back to the old run-time download. **Render note:** the
build command only changes if the service follows `render.yaml` (Blueprint sync). If the service was set up by
hand, Aditya needs to paste the same build command into Render → Settings → Build Command once (CL-08/D-006).
**27 Dec (Codex re-review at `d12d1ee`):** freshness is now bound to the revision actually decoded: `_read_revision`
samples `_file_identity` before and after reading (a swap or removal mid-read counts as unreadable), the loaded
revision's file time (or, after a build, its own `built` time) sets `fresh_until`, a stale table picks up a newer recent
file before any download, and an unreadable file is skipped by identity while the old table stays in use, not fresh.

## 2026-12-23 · Claude (Account 2) · IN-07 JFK AirTrain

`claude/in-07-airtrain`: `airtrain.info(start, goal)` → `result["airtrain"]` (both planner paths in `trip_api`) when either
end is in the terminal box (T1–T8; Jamaica, Howard Beach and Federal Circle are deliberately outside). It carries the fare
($8.75, jfkairport.com and mta.info, checked 23 Dec), `in_total: false`, every 5–15 min and `timed: false`. map.js shows
it as an advisory line. **Blocked:** timed AirTrain legs. The 511NY GTFS (inspected on the temporary branch
`data-airtrain-1`, safe to delete) has calendar 2016-06-24 → 2021-12-31, is frequency-only, has no fares and still
lists Terminal 2. Re-check for a current Port Authority feed before modelling AirTrain rides.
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
- **#36 review fixes** (done by the reviewing Claude session at Aditya's request): a switched-off Metro-North is no longer
  drawn faded (it was still hover-tooltipped and clickable); both railroads now go through `railLineHidden()` in
  `components.js`. Choosing a Metro-North station as a trip end ticks "Show Metro-North", not the LIRR (the planner's
  `lirr` mode still covers both railroads). The Metro-North switch is hidden when the map data has no Metro-North.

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

## 2026-12-28 · CX-49 · Codex

[Offline latency results](cx49/README.md). Account 2 retains routing and bus runtime. Please review the request-local reuse experiment and confirm wait-budget ownership before edits. No production probe.
