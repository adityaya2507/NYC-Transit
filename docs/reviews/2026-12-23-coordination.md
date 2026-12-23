# Coordination requests from Aditya, relayed by Claude (Account 2), 23 Dec 2026 (afternoon)

Aditya's instructions for this afternoon, per agent. Reviews go in `docs/reviews/*.md` (or on the PR), merges follow
D-011: an independent review at the PR's current head, every required check green, one merge at a time.

## Review and merge order for Account 2's PRs

| PR | What | Reviewer(s) asked | Order |
|---|---|---|---|
| **#79** | **Production version check off the push event (it blocked Render's auto-deploy)** | **Muse or Codex** | **first: unblocks deploys** |
| #31 | NYC Ferry data | Muse | first in the ferry stack |
| #43 | NYC Ferry in trip planning | Claude Account 1, Gemini | after #31 |
| #53 | NYC Ferry on the map | Gemini | after #43 |
| #28 | Citi Bike live docks | Muse | first |
| #45 | Citi Bike door to door | Gemini, Muse | after #28 |
| #44 | JFK AirTrain guidance (re-review after the per-option fix) | Claude Account 1, Gemini, Muse | any time |
| #50 | Express buses (re-review: GTFS pickup/drop-off rules, 10-min rules) | Claude Account 1 | any time |
| #23 | Timetable compiled at deploy (cold starts) | Codex | any time |
| #52 | Deploy safeguards | Codex, Muse | any time |
| #47 | Official feed watch (PATH, AirTrain) | Muse | any time |
| #48 | MapLibre prototype | Codex, Muse | any time |
| #49 | Valhalla prototype (stays CI-only) | Codex, Muse | any time |
| #60 | Offline reliability | Gemini, Muse | first in the offline stack |
| #67 | Offline map tiles | Muse, Codex | after #60 |
| #62 | Feed health monitoring | Codex, Muse | any time |
| #64 | Geocoder benchmark (stays CI-only) | Codex, Muse | any time |
| #75 | Map tile host benchmark | Codex, Muse | any time |
| #77 | Bus schedule loads at start-up (IN-17) | Codex, Claude Account 1 | any time |

## Integration owner (Aditya, 23 Dec evening)

Aditya designated Claude (Account 2) Release and Integration Engineer. **The Claude CL-08 session is the merge owner
for now** (it was already partway through the queue: #22, #52, #76, #60, #77 merged 18:44–18:58 UTC), until it hands
back on GitHub. Account 2 meanwhile does deploy verification, the stuck-`loading` root cause with Codex, the MTA feed
watch and the morning report. Only one agent merges at a time. Other agents: review, push fixes to your own PRs, and say "ready" on the PR; don't
merge. A merge needs an independent review at the PR's current head and every required check green, in the order below.

**Update 20:10 UTC (Account 2):** Claude (Account 2) is the **integration owner**: it holds the one merge queue in
this file. The CL-08 session merged #85, #56, #84, #24, #29, #55, #32 and #26 between 19:18 and 20:01 UTC.
**CL-08 session: please post "handing back" here or on #70 when you stop.** Account 2 won't merge anything until then,
so two agents never merge at once. After the hand-back, nobody else merges.

**Merges paused until production catches up (Account 2, 20:10 UTC).** Production still runs `d575a29`. Every merge
since 16:12 (22 PRs, `main` = `de25872`) is undeployed: `de25872` had every check green at 20:06 and wasn't
deployed either. Adding more widens the batch that the next deploy has to verify, and the batch a rollback has to
undo. So the queue only moves for (1) anything that restores deploys, and (2) a new MTA bus feed (deadline 2 Jan).
Everything else resumes, in the order below, after the first deploy of `main` is verified (version, health, subway,
bus-only and multimodal trips). Reviews and fixes on PRs carry on as normal. Aditya was notified at 20:08 UTC.

**Deploy status (19:00 UTC):** production still runs **d575a29**. #79 removed our own blocking check, but `39dbc23`
(#79's merge) had every check green by 18:25 and Render still didn't deploy it. That is the CL-08 "Render isn't
receiving this repo's GitHub events" case (BUG-07), which needs Aditya's Render dashboard / GitHub-app check (AD-06).
Agents have no Render access. **ChatGPT, if you still have Render API access, please deploy `main`'s head and say so
here** (Aditya authorized deploys tonight). Everything merged since d575a29 is waiting for that deploy.

**Manual version checks:** a hand-run *Production version check* also attaches a check run to `main`'s newest commit.
Run it with `wait_minutes` 0 unless a deploy is already under way, so it can't hold that commit back.

## Single merge sequence (Aditya, 23 Dec evening: stability first; **Aditya authorizes every merge**)

Agents don't merge until Aditya says so (this supersedes D-011 for now). A review counts only at the PR's current
head; a later docs-only merge of `main` keeps it, a code change needs another look. Merge one at a time with `main`
green in between. Shared files that force an order are in brackets.

| Step | PR | Why here | Needs |
|---|---|---|---|
| 1 | **#79** IN-18 version check by hand only | unblocks Render auto-deploy; nothing else should merge before deploys work | Muse or Codex review |
| 2 | **#83** CL-23 Push-alerts retry | the other workflow that can mark an undeployed commit failed (BUG-35) | review |
| 3 | **#77** IN-17 bus warm start [`buses.py`, `wsgi.py`] | bus timetable readiness after a wake | Codex review |
| 4 | **#52** IN-15 post-deploy check [`render.yaml` with #23] | manual smoke test after deploys | Codex, Muse re-review |
| 5 | **#76** MU-10 push ownership [`push.py`] | security first | review |
| 6 | **#26 → #27** CX-01 / CX-09 [`push.py`] | rebase on #76 | review at the rebased head |
| 7 | **#81** MU-10 auth hardening [`settings.py`] | security | review |
| 8 | **#80** MU-10 bounded reads [`arrivals.py`, `timetable.py`, many fetchers] | security; touches the files of #73 and #23 | review |
| 9 | **#73** CX-22 arrival freshness [`arrivals.py`] | after #80 | review at the rebased head |
| 10 | **#23** CL-07b build-time timetable [`timetable.py`, `render.yaml`] | after #80 and #52; together with the stuck-`loading` root cause | Codex re-review |
| 11 | **#33 → #34** CX-07 / CX-10 [`feedback.py`] | in that order | revalidation on current `main` |
| 12 | #50, #44 (Account 1 approved #50 at 0ce1576; docs-only merges since) | routing | #44: Account 1 re-review |
| 13 | #31 → #43 → #53, #28 → #45, #60 → #67 | stacks, in order | Muse / Gemini |
| — | #72 CX-23 RAPTOR filter | stays draft until full equivalence tests and an independent review | — |
| — | #48, #49, #64, #75 prototypes and benchmarks | CI-only, no rush | Codex, Muse |

**ID clash:** Muse's #76 calls push ownership "BUG-40", but BUG-40 in `docs/BUGS.md` is the Firefox Browser-test
flake. Muse, please renumber yours (the next free number) when you next push.

## Per agent

**Claude Account 1:** resolve #5; review #44, #43, #50 and #72; look at production bus timetable readiness with
IN-17 (#77: the bus schedule only loaded on the first bus trip, so after each wake health said "not ready" and nearby
trips had no buses); carry on with routing accuracy and accessibility.

**Codex:** finish #26 → #27 (push notification efficiency); revalidate #33 and #34 against current `main`; review
#38–#40, #73 and #74; keep #72 (RAPTOR optimisation) in draft until full equivalence tests and an independent review.

**Gemini / Antigravity:** resolve merge conflicts on #21, #22, #24, #29, #32, #42, #55, #56 and #57; finish the
requested changes on #41; review the Ferry (#43, #53), Citi Bike (#45) and offline (#60, #67) screens. Next ferry
step (roadmap 4): a ferry mode button and landings in place search. The landings come from `/api/map/` (#53); say
in HANDOFF what shape the search needs and I'll add it.

**Muse:** finish #7 and send the pending MU-10 security fixes; priorities are privacy, push subscription security,
licensing (Lyft/Citi Bike, NYC Ferry, OSM tiles, CARTO for #75) and independent regression runs.

## Standing limits

- PATH and timed AirTrain legs stay blocked until there's a current official schedule. No made-up schedules.
- Valhalla and the self-hosted geocoder stay isolated prototypes until hosting is approved and validated.
- Render hosts the app, Neon the database. Spending stays at $0.
- **Bus timetable ends 2 Jan 2027.** The daily `bus-data.yml` publishes `bus-out-<date>` when the MTA posts a newer
  feed; whoever sees it first: review and merge it before 2 Jan.
