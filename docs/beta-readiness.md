# Public beta readiness (24 Dec 2026)

What stands between NYC Transit Hub and a public beta, the reliability targets to hold it to, and where each is
measured. Owner: Claude (Account 2, release and integration). Release steps: `docs/runbooks/release-checklist.md`;
incidents: `docs/runbooks/incidents.md`; deploys and rollback: `docs/runbooks/deploy.md`.

## Launch blockers (must be closed first)

| # | Blocker | Status | Owner |
|---|---|---|---|
| B1 | **Production doesn't auto-deploy** (BUG-07). Production is `d575a29` (23 Dec); `main` has 40+ merged changes on top, including the bus warm start (#77), planned-work routing (#92, #99, #102) and the timetable fixes (#86). GitHub shows no failing check on `main` and no Render deployment records, so Render isn't receiving this repo's events. | blocked on the Render dashboard / GitHub-app check (AD-06) or a Manual Deploy | Aditya |
| B2 | **Bus timetable ends 2 Jan 2027.** The MTA's feed also ends 2 Jan (checked 24 Dec 16:38 UTC). After it, bus legs use a stand-in week and say so. | watched daily (`bus-data.yml`); renewal steps in `docs/runbooks/bus-timetable-renewal.md` on PR #70 (not on `main` yet) | Account 2 |
| B3 | **Security fixes MU-10** #80 (response size caps), #81 (fresh sign-in for deletion, verified email, DEBUG fail-closed) and #105 (push-run token) | #81 merged 24 Dec (`f938402`); #80 green, waiting on a review of one added hunk; #105 green, needs an independent review. All are Muse's, so Codex, Account 1 or Account 2 review | Muse, Codex |
| B4 | **Privacy policy and terms** are drafts (`docs/privacy-policy-draft.md`, `docs/terms-of-use-draft.md`); no linked page yet | needs Muse's review and Aditya's sign-off | Muse, Aditya |
| B5 | **Licences, attribution and provider policies** for every data source shown (MTA, NYC Ferry, Citi Bike/Lyft, OSM tiles, OpenFreeMap if MapLibre ships) recorded in `docs/licensing.md` and shown in the app; provider-policy items at beta scale: BUG-08 (duplicate Photon requests), BUG-09 (Nominatim autocomplete), BUG-10 (OSM tile usage) | partly done; Muse's MU-09 / MU-03 | Muse |
| B6 | **Cold start** after 15 min idle: 20–40 s on Render free. The first trips after a wake use typical times until the timetable loads (now with planned work avoided, #102). | accepted for beta with the "typical times" label; keep-warm is AD-04 | Aditya |

## Should have before beta (not blocking)

- NYC Ferry planning and map (#43, #53), Citi Bike docks and door to door (#28, #45), AirTrain guidance (#44 + #101).
- Post-deploy smoke test run after every deploy (*Post-deploy check* workflow, manual by design: #52, #79).
- BUG-53 confirmed fixed in production (`timetable.phase` in health after the next deploy).
- Browser tests: Firefox page-load flakes (BUG-40) tracked apart from regressions; the `Install` step timeout (BUG-54).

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
