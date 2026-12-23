# AGENTS.md: how the NYC Transit Hub team works

NYC Transit Hub is built by a small team: one human and three AI agents. This file is the rulebook.
Every agent reads it, and the files it points to, before starting any task.

## Who does what

| Who | Role | Owns (first call on these areas) |
|---|---|---|
| **Aditya** (adityaya2507) | Founder, final decision-maker | Priorities, approvals, production deploys, accounts, keys, money |
| **ChatGPT** | Technical strategy and review | Product design, architecture review, task assignment, quality control. Reviews PRs; does not push code |
| **Claude** | Implementation | Core routing, navigation, map rendering, additional transport modes, infrastructure architecture, deployment reliability |
| **Muse** | Audit and implementation | Security auditing, search (benchmarking and fixes), provider-policy compliance, regression testing, licensing, documentation quality |

Agents may review each other's work. Two agents never change the same component at the same
time without agreeing first in `docs/HANDOFF.md` (or on the GitHub issue).

### Component ownership (who to coordinate with before editing)

| Area | Main files | Owner |
|---|---|---|
| Trip planning, timetable, RAPTOR, fares | `myapp/planner.py`, `transit.py`, `timetable.py`, `schedule.py`, `fares.py` | Claude |
| Walking routing | `myapp/router.py`, `walking.py` | Claude |
| Navigation and journey mode | `static/myapp/journey.js`, `walk.js`, `trip.js`, `nav-core.js`, `nav-live.js`, `nav-settings.js` | Claude |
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
- **Merging and deploying** follow "Merging and deploying" below (D-011). Render settings, environment
  variables, credentials and database changes still need Aditya's approval.
- **No paid services, sign-ups, API keys or new third-party data sources without Aditya's approval.**
  Record the request in `docs/DECISIONS.md` as `proposed`.
- Never type, store or commit passwords, keys or tokens. Keys live in Render's environment only.
- Fixed values go in named ALL_CAPS constants, not magic numbers or strings.
- Record architectural choices in `docs/DECISIONS.md`.
- Run the tests (below) before every push.
- Put bugs you find in `docs/BUGS.md`, even ones outside your task. Put cross-task dependencies in `docs/HANDOFF.md`.

## After finishing a task

1. Update the task in `docs/TASKS.md` (status `in review`, PR link).
2. List every file you changed in the PR description.
3. Add test results to `docs/TEST_RESULTS.md` (what ran, pass/fail counts, anything skipped and why).
4. Write the remaining limitations in the PR and in `docs/HANDOFF.md`.
5. Open a pull request into `main` and ask for a review where one is required (see below).
6. Add a line to `docs/CHANGELOG.md` under "Unreleased".
7. Update `docs/HANDOFF.md`: what you did, what's half-done, and what the next agent needs to know.

## Merging and deploying

Authorized by Aditya on 23 Dec 2026 (D-011). An agent may merge a pull request when **all** of these hold:

- Every required check passed on its current head commit (Tests; Browser tests too when app code changed).
- It has no conflicts, and no reviewer objection is still open.
- **Independent review:** required for security-sensitive, accessibility-sensitive and significant
  production code changes. The reviewer is another agent (ChatGPT, Muse, Codex, the other Claude
  account...) who didn't write the change, and says so on the PR or in a linked document, signed with
  the agent's name (we all post from one GitHub account). Code changed after the review needs
  another look. Routine documentation doesn't need a review.

Merge one PR at a time, in dependency order, and check for other agents' merges in progress first.
Never force-push `main` or another agent's branch. Merging a PR that contains a `proposed` decision
doesn't approve that decision: Aditya still does.

Agents may deploy merged, verified changes where they have an authorized way to, and must then check
production's `/api/health/` version. Say so when you couldn't check it. Roll back with
`docs/deploy-and-rollback.md`. Extra spending stays at $0.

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
