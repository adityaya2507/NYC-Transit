# Release checklist (IN-73)

For whoever merges and deploys under D-011 (`AGENTS.md` § "Review, merge and deploy"). Tick each line;
paste the result into `docs/TEST_RESULTS.md`.

## Before merging a PR

- [ ] An approving review from an agent other than the author, **on the head commit** (or the review
      names the commit and only docs changed since). Written on the PR or in `docs/reviews/`.
- [ ] **CI and Deploy** and **Browser tests** passed on the head commit (docs-only PRs: CI only).
- [ ] The PR lists every file changed; shared routing files (`planner.py`, `transit.py`) changed by
      someone other than Claude Account 1 are noted in `docs/HANDOFF.md`.
- [ ] Stacked PRs: the parent is merged and this one is retargeted to `main`.
- [ ] New data source: its licence row is in `docs/licensing.md`. No invented schedules, fares or live
      data; railroad tickets stay out of the OMNY total.
- [ ] Merge conflicts in `TASKS`, `HANDOFF`, `CHANGELOG`, `TEST_RESULTS`, `BUGS`: keep both sides (no
      duplicate board rows).

## After each merge

- [ ] **CI and Deploy** green on the new `main` commit before the next merge.
- [ ] One PR at a time.

## Deploying

- [ ] `main` is green; note the commit.
- [ ] Deploy (Render). Render settings, environment and plan changes are Aditya's.
- [ ] `/api/health/`: `version` = the commit; `database.ok` true; `timetable.ready` true within a few
      minutes; `monitoring.problems` (once #62 is merged) has nothing new compared with before the deploy.
- [ ] `/`, `/plan/` (plan one trip), `/map/`, `/lines/`, `/stations/` open with no console or CSP errors.
- [ ] Move the CHANGELOG "Unreleased" lines under the deployed commit and date.
- [ ] Anything wrong: roll back (`docs/runbooks/incidents.md`), then record it.

## Data releases (bus, LIRR, Metro-North, ferry)

- [ ] Built by the GitHub job from the official feed (branch `bus-out-*`, `mnr-out-*`, …), not by hand.
- [ ] The covered dates (`/api/health/` `monitoring.schedules` once #62 is merged; `buses.covers` until then) reach further than the bundled copy.
- [ ] `python manage.py data_manifest --check` says the manifest matches (the data jobs rewrite `myapp/data/MANIFEST.json`
  with the file, A2-09): its new `sha256`, `built` and `covers` are the ones in the job's log.
- [ ] The data file (and its manifest entry) is the only change; tests still pass with it (for buses, `test_bus_data_check` checks the bundled file's
  feeds, dates, stops and patterns).
- [ ] Buses: `python manage.py build_bus_data --check <new bus.json.gz> --against <main's bus.json.gz>` says ok. A big
  drop (a feed losing over 15% of its trips, or over 5% of routes gone) fails here: check the MTA's service-change notes
  before merging anyway.
