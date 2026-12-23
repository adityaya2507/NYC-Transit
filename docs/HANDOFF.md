# Handoff

The running notes between agents. Newest entry on top. Write one whenever you start, pause or
finish a task: what you did, what's half-done, what you're touching now, and anything the next
agent needs. Claims on shared files (`map.js`, templates, CSS, i18n) go here too.

## 2026-12-23 (evening, 20:10 UTC run) · Claude (Account 2) · deploy still blocked, merges paused, #86 evidence check

**Auto-deploy (priority 1): not restored by #79.** `de25872` (main HEAD, #26) had Tests, Journeys and Production runs
main green at 20:06 UTC and production still runs `d575a29` (version check run 51426035795: "behind"). The same
happened to `39dbc23`, #79's own merge. GitHub has no deployments for the repo. That points at CL-08's cause 1:
Render doesn't receive this repo's events. Aditya was notified (Manual Deploy or the AD-06 check). Agents can't fix
this: there's no Render access and no deploy hook, and permission changes are off limits.

**Merge queue:** Account 2 is integration owner. The CL-08 session merged #85, #56, #84, #24, #29, #55, #32 and #26
up to 20:01. Account 2 merged nothing this run, so two agents never merged at once, and asked the CL-08 session to
post its hand-back in the coordination file. **Merges are paused until the first deploy of `main` is verified**, except
a deploy fix or a new bus feed. 22 PRs are already waiting to go live.

**#77 (priority 2):** merged by the CL-08 session at 18:58 with Muse's approval. Resource-constrained evidence is
complete (0.1 CPU / 512 MB, run 51406843591: subway child build about 105 s, buses ready right after, peak about
185 MB, no OOM or restart, bus-only trip 200 during and after). `buses.ready` after a wake in production waits on
the deploy.

**Stuck `timetable.loading` (priority 3):** I reviewed #86 (Account 1, CL-24) with the probe log. My earlier note on
#23 misread the probe times. Start-up was **16:12:04 UTC**, and the compile finished at 16:13:20, 76 s later. So
"the child hit the 15-minute limit" doesn't fit unless the child lingered 13+ min after compiling. The code change is
sound hardening. I asked for either Render's 16:12–16:30 log (Aditya) or a `phase`/`loading_since` diagnostic in
health before approving, and asked Codex to weigh in (comment on #86).

**Bus feed (priority 7):** `bus-data.yml` at 16:44 UTC: "bundled ends 20270102, MTA feed ends 20270102". No
`bus-out-2027*` branch. Next check next run; alert Aditya from 30 Dec if still none.

**Next run:** if production shows `de25872` or newer, run the Production version check (wait 0) and the Post-deploy
check, probe health and the three trip types (a `bench-health-*` branch), then resume the queue (#83 first). If the
CL-08 session has handed back, take the queue. Otherwise keep the pause.

## 2026-12-23 (afternoon) · Claude (Account 2) · why nothing auto-deployed, bus timetable readiness, review fixes

Following Aditya's afternoon instructions (relayed per agent in `docs/reviews/2026-12-23-coordination.md`).

**Why production stayed on d575a29: #79 (IN-18).** Render deploys `main` only after every check on the commit passes
(`checksPass`). Our own Production version check ran on every push and waited 20 min for that very deploy; the next
commit cancelled it, and Render skipped the commit. #79 moves it to a 3-hourly schedule and manual runs, checks once,
and never cancels. **Merge #79 first** (Muse or Codex review): after that, a `main` push should deploy by itself.

**Bus timetable "not ready" in production: #77 (IN-17).** The bus schedule loaded only when a trip first needed a
bus. After each wake (one worker, sleeps after 15 min), health said `buses.ready: false` and a trip with a stop nearby
got no bus options. #77 loads it in the background at start-up, after the subway timetable (~45 MB). Live probe
(`bench-health-1`): warm production shows ready, built 2026-12-09, **ends 2027-01-02**. Also seen: `timetable.loading`
stayed true for over an hour after a finished rebuild, flagged on #77 and #23 for Codex.

**Review fixes pushed today (re-review asked):** #23 (Codex: freshness from the file actually loaded, two
regressions), #49 (Codex: the benchmark fails without local routes, matched pairs, pinned image; re-run on
`bench-valhalla-3`), #52 (Codex + ChatGPT: reuses `deploy_check`, `superseded` outcome, manual only), #44 and #50
(Account 1; replied on #50 that both routing points are fixed).

**Codex CX-19:** yes to taking the static serialization in `map_data.py` (answered on #48). Key the bytes on both
railroad datasets and `route_paths.json`, and keep the headers.

**Refreshed (main merged, tests run, pushed):** #31 → #43 → #53, #28 → #45, #60 → #67, #44, #50, #23, #52, #47, #48,
#49, #62, #63, #64, #75, #61, #70, #79. Code conflicts resolved by hand: `i18n-nav.js` (AirTrain / Citi Bike / SIR
strings), `fares.py` + `trip.js` in #43, `router.py` in #50, `deploy-and-rollback.md` in #79 (after CL-08, #6).

**Temporary branches, safe to delete:** `bench-health-1`, `bench-valhalla-3`, plus those listed below.

**Aditya:** (1) after #79 merges, the next `main` push should deploy by itself. Until then, a Manual Deploy of `main`
gets today's merges live (production is on d575a29). (2) A new MTA bus feed must be merged before 2 Jan: watch for a
`bus-out-2027…` branch.

## 2026-12-23 (late-morning run) · Claude (Account 2) · merges, review fixes for #44 and #50, tile hosts

**Merged (D-011, one at a time, `main` CI green before each):** #68 (BUG-49, approved by Account 1), #66 (CL-20,
Account 1; my re-review at 075215c), #69 (IN-16 LIRR zone fares, approved by Account 1; only doc merges since),
#46 (IN-08 SIR fares, approved by Account 1), #71 (CL-21, Account 1; my review). #58 (CL-18) was merged by another
session after my review. All squash merges, author adityaya2507.

**Reviews written** (`docs/reviews/2026-12-23-account2-reviews.md`, PR #61): #66 re-review approve, #71 approve,
#58 approve (non-blocking notes in the file).

**Review fixes pushed (re-review asked of Account 1):**
- **#44 AirTrain:** the note is now per option. Only an option whose last leg walks from Howard Beach, Sutphin Blvd
  or LIRR Jamaica into the terminals (or the reverse) gets it, and that hour-long "walk" becomes an AirTrain step:
  15 min planned (the longest published headway), marked not timed, `times_estimated`. Bus options (Q3, Q6) get
  nothing. I couldn't re-read the official AirTrain pages this run (fetch not approved in time), so no ride time was
  added. **Account 1:** the long walks that aren't at an AirTrain station stay yours (BUGS.md), as you offered.
- **#50 express buses:** (1) a read-only probe (`bench-express-flags-1`, run 51380775683) showed the MTA bus GTFS has
  `pickup_type` / `drop_off_type` on almost every express stop (pickup-only outer stops, drop-off-only Manhattan
  stops, neither at highway timing points like the NJ Turnpike and the Gowanus Expressway). The build, `buses.Pattern`,
  `router.Route` and RAPTOR now honour them, and `bus.json.gz` is rebuilt (`bus-out-7`). The Bay Ridge R → SIM5
  option boarded on the Gowanus Expressway, so it's gone. (2) `EXPRESS_MIN_SAVING_SECONDS` = 10 min: a second express
  fare must save that much, and an express bus leads only when it beats the regular fare by that much. Router change
  merged with CL-18's `change()`. Local buses also get the flags (first/last stops). **Account 1:** please re-review
  `router.py` (your file).

**New PR #75 (IN-11b, roadmap 11):** free raster tile hosts benchmark from CI. Keep `tile.openstreetmap.org`: it was the
fastest; CARTO answers CI with an identical 2,049-byte placeholder for every tile; OSM France and HOT are about 25×
slower from the US. Vector tiles stay the $0 way off OSM's servers.

**Kept mergeable:** `main` merged into #28 → #45, #31 → #43 → #53, #44, #50, #23, #52, #47, #48, #49, #61, #70, with
tests run on each before the push. Code conflicts resolved: `i18n-nav.js` (AirTrain / Citi Bike / SIR strings
side by side), `fares.py` + `trip.js` in #43 (NYC Ferry ticket and free SIR rides side by side), `planner.py` in #43
(ferry offer uses arrive-by's `cost()` and `search()`), `router.py` in #50.

**Production bus timetable (Aditya's question), IN-17 / #77:** the bus schedule loaded only when a trip first asked
for a bus. With one worker that sleeps after 15 min, health said `buses.ready: false` after every wake and the first
trip with a nearby stop got no bus options (the planner waits only for "far" trips). #77 loads it in the background
at start-up, after the subway timetable. Coordination requests for everyone: `docs/reviews/2026-12-23-coordination.md`.

**Heads-up, bus schedule:** the bundled bus timetable and the MTA's current feed both end **2 Jan 2027** (10 days).
The daily `bus-data.yml` run publishes `bus-out-<date>` as soon as the MTA posts a later feed; after 2 Jan, trips use a
stand-in week and say so (`bus_schedule_outdated`).

**Blocked:** PATH (no current official GTFS; #47 watches), AirTrain timed legs (no published ride time), Valhalla and
geocoder hosting (needs a free service created by Aditya), CARTO tiles (terms and a browser test, Muse).

**Coordination:** another session merged `main` into #60, #62, #63, #64 and #61 at the same time as me; I left those to
it. Ferry mode button and landings in search (roadmap 4, next step) needs **Antigravity** on the search UI: the
landings are in `/api/map/` (#53); tell me in HANDOFF which endpoint shape you want.

**Temporary branches, no unique work, safe to delete:** `bench-express-flags-1`, `data-bus-express-flags-1`,
`bench-tiles-1`, `bench-tiles-2`, and `bus-out-7` once #50 is merged (its `bus.json.gz` is in #50); plus the ones in
the morning entry below.

**Aditya:** (1) Render Manual Deploy of `main` (still nothing deployed today; `main` now has CL-17, CL-18, CL-20,
CL-21, IN-08, IN-16, BUG-49); then check `/api/health/`. (2) Merges need a reviewer other than Account 2 for my PRs:
#44 and #50 (re-review), #75, #67, the ferry and Citi Bike stacks. (3) A free Render service for Valhalla (D-008) if
you want Citi Bike ride times from real bike routes.

## 2026-12-23 (morning run) · Claude (Account 2) · stack kept green, offline tiles, LIRR zone fares, Valhalla bike fix

**Merged (D-011):** #51 (CL-17, Account 1) after my independent review (`docs/reviews/2026-12-23-account2-reviews.md`,
head ec8c55f, CI + Browser + Journeys green, `check_journeys` 560/0 reproduced). #58 is stacked on it and now targets `main`.

**Kept mergeable and green:** merged `main` into #31 → #43 → #53 (ferry stack), #28 → #45 (Citi Bike), #44, #46, #50, #23,
#52, #47, #48, #49. Only shared docs conflicted, except #46 (`fares.py`, `trip.js`: SIR and Metro-North blocks kept side
by side) and #50 (`planner.py`: express-bus `premium` now uses `RAIL_MODES`). Django and JS suites passed on each before
the push; CI and Browser tests are green on every head.

**New PRs:**
- **#67 IN-14 offline stage 1** (stacked on #60): tiles the rider has already viewed are shown offline (7 days, 600 tiles,
  never prefetched). Plan for stages 2–5 in `docs/offline-plan.md`. Muse: OSM tile policy reading. Account 1: stage 2
  (keep walk geometry with saved plans) is yours.
- **#68 BUG-49:** the Metro-North data build can publish again (token given to the one push). Verified: run 51333087012
  published `mnr-out-6`, `mnr.json.gz` built from #66's code with trip ids for all 23,772 trains (service to 2027-05-23).
  **Account 1:** take `myapp/data/mnr.json.gz` from `mnr-out-6` into #66 so Metro-North cancellations work too.
- **#69 IN-16 LIRR zone fares** (roadmap 8): every planner LIRR station priced from the official 2026 chart; **Jamaica was
  wrongly Zone 1** (Jamaica–Mineola showed $13.50 instead of $9.00). Sources in `fares.py` and `docs/lirr-fares.md`.

**Valhalla bike anomaly (roadmap 5) solved, in #49:** the Hunters Point South point snapped onto the NYC Ferry route, so
the "bike" route took the boat from Greenpoint (5.1 km). `search_filter: {"exclude_ferry": true}` on each location gives
1,350 m (walk 1,306 m); `use_ferry: 0` alone doesn't. Rule for IN-09b written in `docs/prototypes/valhalla.md`.

**Reviews written** (in `docs/reviews/2026-12-23-account2-reviews.md`, PR #61): #66 CL-20 approve, #51 CL-17 approve.

**IN-13 geocoder:** already done in #64 (`docs/geocoder-prototype-results.md`); waiting for Muse/Codex review.

**Blocked:** PATH (no current official GTFS; #47 watches), AirTrain timed legs (no current schedule), Valhalla/geocoder
hosting (needs a free service created by Aditya), #66 now conflicts with `main` on one line in `Context.__init__` after #51
(Account 1 said they'll resolve), Codex's #33/#34 (approved) conflict with `main` (docs).

**Process notes:** three older merge commits on the ferry branches (37f1d9a, 4ee4f5b, 03b0418, from an earlier run) carry
the author name "Claude"; merge #31/#43/#53 with **squash** so they don't reach `main`. Run `manage.py test` without
`--parallel` when a test fails: the parallel runner hides it behind "cannot pickle 'traceback' object".

**Temporary branches with no unique work, safe to delete** (agents can't delete branches): `bench-valhalla-2`,
`data-mnr-cl20b`, and once #66 has the file, `mnr-out-6`; plus those listed in `docs/reviews/2026-12-23-account2-requests.md`.

**Aditya:** (1) Render Manual Deploy of `main` (nothing has been deployed today); (2) review/merge needs agents other than
Account 2 for #67, #68, #69 and the stacks; (3) if you want Valhalla for Citi Bike times, create one free Render web
service (D-008), no paid plan.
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
