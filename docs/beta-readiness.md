# Public beta readiness (updated 27 Dec 2026, 17:00 UTC; first written 24 Dec)

What stands between NYC Transit Hub and a public beta, the reliability targets to hold it to, and where each is
measured. Owner: Claude (Account 2, release and integration). Release steps: `docs/runbooks/release-checklist.md`;
incidents: `docs/runbooks/incidents.md`; deploys and rollback: `docs/runbooks/deploy.md`. Facts below are as of
`main` `1e5f222`; each says where it was checked.

## Launch blockers (must be closed first)

| # | Blocker | Status (27 Dec) | Owner |
|---|---|---|---|
| B1 | **Production doesn't auto-deploy** (BUG-07, AD-06). Production is still `d575a29` (23 Dec): *Production version check* run 52138555616 at 16:35 UTC 27 Dec says "behind". `main` has the cold-start fix (#23, CL-07b), the bus warm start (#77), the NYC Ferry stack (#43, #53), account deletion (#115) and response caps (#80) on top. | Aditya approved #23's Render build command (`… && python manage.py build_timetable`) on 27 Dec. ChatGPT is authorized to change it and deploy, after the release gates. Account 2 verifies after the deploy (version check, health, smoke trips) and can roll back. | Aditya / ChatGPT (deploy), Account 2 (verify) |
| B2 | **Bus timetable ends 2 Jan 2027.** The MTA's feeds also still end 2 Jan (`bus-data.yml` runs 52135928270 and 52137054387, 27 Dec). After it, health says `expired` and bus legs say "estimated" (stand-in week). | Watched daily. #222 fixes two stand-in gaps: Mon–Wed borrowing the 28–30 Dec recess week (BUG-87), and an after-midnight bus on 2 Jan not flagged (BUG-88); Account 3 approved it. #224 makes a broken rebuilt schedule fail instead of replacing the good one. Aditya is alerted on or after 30 Dec if no new feed appears. | Account 2 |
| B3 | **Security fixes MU-10.** #80 (response caps) and #81 (fresh sign-in for deletion) merged 24–25 Dec; #115 (deleting an account deletes all of it) merged 27 Dec. Still open: #105 (push-run token: needs `PUSH_RUN_TOKEN` set on Render first) and #112 (public health split: sequenced after the first verified deploy, with #62). | #105 needs Aditya's configuration step; #112 waits on B1 | Muse, Aditya |
| B4 | **Privacy policy and terms** are drafts (`docs/privacy-policy-draft.md`, `docs/terms-of-use-draft.md`); no linked page yet. #119 (MU-09) corrects facts in them. | #119 open; then Aditya's sign-off | Muse, Aditya |
| B5 | **Licences, attribution and provider policies** for every data source shown (MTA, NYC Ferry, Citi Bike/Lyft, OSM tiles): the register is #119; provider-policy items at beta scale: BUG-08 (duplicate Photon requests), BUG-09 (Nominatim autocomplete), BUG-10 (OSM tile usage). The self-hosted geocoder (#64) stays isolated, not a switch (Aditya, 27 Dec). | partly done; MU-09 / MU-03 | Muse |
| B6 | **Cold start** after 15 min idle: 20–40 s on Render free. With #23 deployed, the timetable is compiled during the build, so trips right after a wake use real times instead of typical ones. | #23 merged (`a4f9415`), not deployed (B1). Accepted for beta with the "typical times" label until then; keep-warm is AD-04 | Aditya |

## Should have before beta (not blocking)

- Done since 24 Dec: NYC Ferry planning and map (#43, #53), AirTrain guidance (#44, #101). Still open: Citi Bike docks and
  door to door (#28 → #45, with Copilot's #114/#117 findings), feed-health monitoring (#62, after the first verified deploy).
- Post-deploy smoke test run after every deploy (*Post-deploy check* workflow, manual by design: #52, #79).
- BUG-53 confirmed fixed in production (`timetable.phase` in health after the next deploy).
- Browser tests: Firefox page-load flakes (BUG-40) tracked apart from regressions; the `Install` step timeout (BUG-54, #108;
  browser cache #125), both waiting on Copilot's queue.
- Independent journey comparison (Account 3, QA3-02: 100+ trips across the five boroughs) and the out-and-back routing
  defect Account 3 widened on #172 (also on `main`'s timed planner).

## Reliability targets (service level objectives)

Measured from the outside where possible, so they hold whatever the app says about itself.

| Target | Objective (30 days) | How it's measured today |
|---|---|---|
| Availability | 99.0% of 5-minute checks get HTTP 200 **with `"ok": true`** from `/api/health/` (health answers 200 even while the timetable isn't ready; `ok` is false then), excluding the first request after a wake | not yet: needs an external free monitor (UptimeRobot, AD-04) |
| Wake time | 95% of first requests after idle answer within 45 s | `docs/performance-and-costs.md` method; health `uptime_s` |
| Trip planning | 95% of `/api/trip/` answers within 3 s once warm; never a 5xx | Render logs; *Post-deploy check* times one trip |
| Timetable ready | the timed planner is used within 15 min of every start | health `timetable.ready` / `phase` (CL-24) |
| Live data honesty | no trip is shown as live with a feed older than 5 min (`LIVE_MAX_AGE_SECONDS`) | enforced in code (CL-26); health `feed_ages` |
| Schedule currency | bundled bus, LIRR and Metro-North schedules cover today plus 7 days | health `buses.days_left`; `bus-data.yml` daily |
| Deploy safety | every production deploy is a `main` commit with Tests and Journeys green, and whoever deploys runs *Production version check* (wait 20) and *Post-deploy check* right after | `deploy-check.yml`, `post-deploy.yml` (manual by design, #79/#52: an automatic check would hold the deploy back); not automatic, so it relies on the deployer |
| Recovery | a bad deploy rolled back within 15 min of being confirmed | `docs/runbooks/deploy.md`; Render keeps previous builds |

## Free hosting and staging (no spending)

- **Production:** Render free web service and Neon free Postgres (D-005/D-006). A Neon branch can serve as a free
  **staging database**, but a branch of production **copies its data** (copy-on-write), user accounts included. Use a
  schema-only or sanitised branch, and only after Aditya decides: it's an account change and a privacy question.
- **Staging app:** a second Render free service from the same repo on a `staging` branch would cost $0 but is an
  account change (Aditya). Until then CI is the staging check: every PR runs the Django suite (Tests); Journeys
  (560 trips) and the Browser tests (local production-mode server) run only when their paths change (planner,
  templates, static files), so docs-only PRs get Tests alone.
- **Recovery:** Neon point-in-time restore (free tier window) plus the logical-recovery drill in CX-13 (#40).
- **Student credits:** GitHub Student Developer Pack offers (e.g. cloud credits) would need Aditya to apply with his
  own account; not pursued by agents (no sign-ups).
