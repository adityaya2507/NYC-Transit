# Deploying and rolling back (Render)

## Normal release

1. Work on a branch; push it as `nav-work-N` (next unused number).
2. Wait for both GitHub workflows on that branch: **CI and Deploy** (Django checks, migrations,
   Python + JS unit tests, static collection) and **Browser tests** (Chromium/WebKit/Firefox,
   journeys, axe accessibility scan, navigation simulations).
3. Only when both pass: fast-forward `main` to that commit
   (`git merge-base --is-ancestor origin/main <sha> && git push origin <sha>:main`).
4. Render dashboard → **nyc-transit-hub** → **Manual Deploy** → **Deploy latest commit**.
   Render runs `pip install`, `collectstatic` and `migrate`, then starts gunicorn.
5. Check: `https://nyc-transit-hub-bwtw.onrender.com/api/health/` → `"version"` is the first 7
   characters of the commit, `"database": {"ok": true}`; `"timetable": {"ready": true}` within a few
   minutes (it downloads and compiles in a lower-priority child process). Open `/plan/`, plan a trip,
   and check the browser console has no Content-Security-Policy errors.

## Rolling back

- **Fastest:** Render dashboard → nyc-transit-hub → **Events** (or Deploys) → pick the last good
  deploy → **Rollback to this deploy**. This redeploys that build; `main` is unchanged, so fix
  forward on a branch afterwards.
- **Through git:** `git revert <bad sha>` on a branch, push as `nav-work-N`, wait for both
  workflows, fast-forward `main`, Manual Deploy. (Never force-push `main`.)
- **Migrations:** every migration so far only adds tables or columns, so the previous build runs
  against the newer database. If a migration ever removes or renames something, deploy the code
  that stops using it first, and the migration in a later release.
- **Emergency switches (Render → Environment, then redeploy):** `CSP_ENFORCE=0` (report-only CSP),
  `ADMIN_ENABLED=0` (hide /admin/), `TIMETABLE_BUILD_PROCESS=0` (build the timetable in-process),
  `TIMETABLE_DOWNLOAD=0` (no timetable download: typical travel times only).

## Data files

Bus and LIRR schedules (`data/bus.json.gz`, `data/lirr.json.gz`) and entrances (`data/exits.json`)
are built in GitHub Actions (`data-bus-*`, `data-exits-*` branches) and copied to `main` like code.
The bus schedule covers about three months: rebuild it each MTA "pick" (quarterly). The current one
ends 2027-01-02.

## Reading `monitoring` in `/api/health/` (IN-80)

`/api/health/` has a `monitoring` block next to the older `feed_ages` (kept for the deploy checks).
It never changes the HTTP status, which stays about the database.

- `status`: `ok`, or `degraded` when `problems` is not empty.
- `problems`, most urgent first: `schedule_expired:<buses|lirr|mnr>` (riders get estimated times),
  `feed_down:<feed>` (no copy of that MTA realtime feed at all), `feed_stale:<feed>` (older than the
  planner's 5-minute cut-off, so trips say "scheduled"), `elevators_stale` (older than the 30 minutes a
  step-free trip trusts), `schedule_expiring:<name>` (21 days or fewer left).
- `feeds`, `elevators`, `alerts`: `age_s` and `state` (`fresh` / `stale` / `down`, or `unknown` for a
  source this worker hasn't asked yet). Alerts are refreshed when pages are opened, so an old copy on a
  quiet night is reported but isn't a problem by itself.
- `schedules`: each bundled schedule's `last_day` and `days_left`.

What to do: `feed_down` for every feed at once is the MTA or our network, not a deploy; wait and
re-check. A `schedule_expir…` problem means rebuilding that data (`bus-data.yml`, `mnr-data.yml`,
`build_transit_data`) and deploying it. Nothing here costs anything or downloads extra: it reads what
the health check already fetched.
