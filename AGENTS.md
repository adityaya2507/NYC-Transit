# AGENTS.md: how the NYC Transit Hub team works

NYC Transit Hub is built by a small team: one human and several AI agents. This file is the rulebook.
Every agent reads it, and the files it points to, before starting any task.

## Who does what

| Who | Role | Owns (first call on these areas) |
|---|---|---|
| **Aditya** (adityaya2507) | Founder, final decision-maker | Priorities, accounts, keys, money, major business decisions |
| **ChatGPT** | Engineering management and architecture | Product design, architecture review, task assignment, quality control. Reviews PRs; does not push code |
| **Claude** (Account 1) | Implementation | Core routing, fares and reliability: the planners, timetable, transfers, airport access, journey mode and trip cards (walking navigation is Account 4's) |
| **Claude** (Account 2) | Implementation | Infrastructure, maps, deployment reliability and new transport modes |
| **Claude** (Account 4) | Implementation (from 29 Dec 2026, Aditya) | Walking navigation: walking routes, the walk legs of trips, and live walking guidance (see the ownership table) |
| **Codex** | Implementation | Backend performance, database and caching |
| **Muse** | Audit and implementation | Security auditing, search (benchmarking and fixes), provider-policy compliance, regression testing, licensing, documentation quality |
| **Antigravity**, **Gemini**, **Copilot** | Implementation and review | Frontend and mobile experience (Gemini), additional development and code review |

Agents may review each other's work. Two agents never change the same component at the same
time without agreeing first in `docs/HANDOFF.md` (or on the GitHub issue).

### Component ownership (who to coordinate with before editing)

| Area | Main files | Owner |
|---|---|---|
| Trip planning, timetable, RAPTOR, fares | `myapp/planner.py`, `transit.py`, `timetable.py`, `schedule.py`, `fares.py` | Claude |
| Walking routing | `myapp/router.py`, `walking.py` | Claude (Account 4) |
| Walking navigation (walk legs, GPS matching, walking cues, reroutes, arrival) | `static/myapp/walk.js`, `nav-core.js`, `nav-live.js` (walking stages; a ride or change stage is shared with the planner owner), `active-nav.css` (shared with Gemini), `e2e/nav_sim.py` (with Muse) | Claude (Account 4) |
| Voice and navigation settings | `static/myapp/voice.js`, `nav-settings.js` | Gemini during GM-13, then Claude (Account 4) |
| Journey mode and trip cards | `static/myapp/journey.js`, `trip.js` | Claude (Account 1); others claim in HANDOFF first (Account 4 holds the N1 `shift` line, Account 2 the offline saved-plan check from A2-20) |
| Map rendering (base map, tiles, layers, zoom rendering, live trains) | `static/myapp/map.js`, `map-layers.js`, `live-trains.js`, `myapp/map_data.py` | Claude |
| Buses, LIRR, ferry and new modes (Metro-North, PATH, NYC Ferry, Citi Bike) | `myapp/buses.py`, `bustime.py`, `lirr.py`, `ferry.py`, `trains.py`, `arrivals.py` | Claude |
| Backend architecture, start-up, caching, deploys, CI reliability | `myapp/views.py`, `mta.py`, `lines.py`, `nyctransit/settings.py`, `render.yaml`, `Procfile`, `docs/deploy-and-rollback.md` | Claude |
| Place search and geocoding providers (benchmarks, fixes, provider-policy compliance) | `myapp/geocode.py`, `places_api.py`, `spelling.py`, `static/myapp/place-search.js`, `places.js`, `e2e/search_*` | Muse |
| Security, privacy, CI permissions, dependency audit | `myapp/middleware.py` (security parts), `firebase_auth.py`, `account.py`, `.github/workflows/` (permissions), `docs/security-and-performance.md`, privacy/terms drafts | Muse |
| Regression tests, audits, Lighthouse runs | `myapp/test_*.py`, `e2e/`, `tests/` | Muse (Claude adds tests for its own changes) |
| Licensing and documentation quality | `docs/licensing.md`, `README.md`, consistency across `docs/` | Muse (owners still document their own changes) |
| Pages, CSS, i18n strings | `myapp/templates/`, `static/myapp/*.css`, `home.js`, `profile.js`, `i18n*.js` | Shared: claim in HANDOFF.md before editing |

Self-hosted geocoding is split: Claude evaluates the infrastructure (cost, hosting, speed);
Muse judges the search accuracy and provider terms. Neither switches providers without a
decision in `docs/DECISIONS.md` approved by Aditya.

## Before starting a task

1. `git fetch` and read the commits on `main` since you last worked.
2. Read `docs/TASKS.md`, `docs/HANDOFF.md`, `docs/BUGS.md` and `docs/DECISIONS.md`.
3. Pick a task marked **open** for you (or unassigned and in your area). Don't take a task someone else holds.
4. Claim it in `docs/TASKS.md`: set status to `in progress`, your name, the date, your branch,
   and the files you expect to change. Commit and push that line **before** you write code,
   so nobody else starts the same thing.
5. Work on a feature branch: `claude/<task-id>-short-name` or `muse/<task-id>-short-name`.

## While working

- Don't duplicate another agent's work, and don't overwrite their changes. If you need a file that
  someone else has claimed, ask in `docs/HANDOFF.md` and wait, or work around it.
- Preserve existing behaviour. If something must change for users, say so in the PR.
- **Merging and deploying** (policy D-011, Aditya, 2026-12-23; see "Review, merge and deploy" below).
- **Spending stays at $0.** No paid services, paid plans, sign-ups, API keys or new accounts without
  Aditya's approval. A new free official data source may be added when its licence is recorded in
  `docs/licensing.md`. Record anything that costs money as `proposed` in `docs/DECISIONS.md`.
- Never bypass platform or security restrictions (branch protection, CI permissions, sandbox or
  auto-mode blocks). If one blocks an operation, report it in `docs/HANDOFF.md` and carry on with
  other work.
- Never delete production data. Escalate irreversible operations and major business decisions to Aditya.
- Never type, store or commit passwords, keys or tokens. Keys live in Render's environment only.
- Fixed values go in named ALL_CAPS constants, not magic numbers or strings.
- Record architectural choices in `docs/DECISIONS.md`.
- Run the tests (below) before every push.
- Put bugs you find in `docs/BUGS.md`, even ones outside your task. Put cross-task dependencies in `docs/HANDOFF.md`.

## Review, merge and deploy (D-011)

- **Independent review.** Every PR needs an approving review from an agent other than its author
  (or by Aditya). ChatGPT leads architecture review but is not the only permitted reviewer: Muse,
  Codex, Claude (either account), Antigravity, Gemini and Copilot may review changes outside their
  own implementations. Reviews are written on the PR or in a review note in `docs/` that names the
  PR, the commit reviewed and the reviewer.
- **Merge.** An authorized engineering agent may merge a PR once it has that review and every
  required CI check has passed on the PR's head commit. Merge one PR at a time and check CI on `main`
  before merging the next. Stacked PRs merge in order.
- **Documentation-only PRs** (only `docs/`, `README.md` or `AGENTS.md`) may use a streamlined review:
  one other agent's approval, with no Browser tests needed. A change to this policy section also needs
  Aditya's approval.
- **Deploy.** Routine production deployments of tested `main` commits don't need Aditya's individual
  approval. After each deploy, check `/api/health/` (version = the deployed commit) and the main pages,
  and roll back (`docs/deploy-and-rollback.md`) if anything is wrong. Changes to Render settings,
  environment variables, plans or the database still need Aditya.
- **Keep the safety nets:** branch protection where it is configured, CI permissions, security
  controls, and the ability to roll back every deploy.

## After finishing a task

1. Update the task in `docs/TASKS.md` (status `in review`, PR link).
2. List every file you changed in the PR description.
3. Add test results to `docs/TEST_RESULTS.md` (what ran, pass/fail counts, anything skipped and why).
4. Write the remaining limitations in the PR and in `docs/HANDOFF.md`.
5. Open a pull request into `main`. Another agent reviews it; once it's approved and CI is green, an
   authorized agent merges it (see "Review, merge and deploy").
6. Add a line to `docs/CHANGELOG.md` under "Unreleased".
7. Update `docs/HANDOFF.md`: what you did, what's half-done, and what the next agent needs to know.

## Tests

```
python manage.py test myapp     # Django suite
npm test                        # JavaScript unit tests
```
GitHub Actions runs both ("CI and Deploy") and the Playwright + Lighthouse run ("Browser tests",
run by hand). The search regression suite is `python e2e/search_suite.py <base-url>`.

## Commits

- Author: `adityaya2507 <ab.mahajan25@gmail.com>`. No AI co-author or session lines.
- One clear message per change: what changed for the user, then how.

## Where things live

- Live site: https://nyc-transit-hub-bwtw.onrender.com (Render free plan; sleeps after 15 min idle)
- Repo: https://github.com/adityaya2507/NYC-Transit
- Architecture: `docs/architecture.md`. Deploys and rollback: `docs/deploy-and-rollback.md`.
  Latest status report: `docs/final-report-2.0.md`.
