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

## Production version check (CL-01)

The **Production version check** workflow (`.github/workflows/deploy-check.yml`) runs every 3 hours
and by hand from Actions → Production version check → Run workflow (it checks the branch you pick;
set "wait minutes" to wait for a deploy). It runs `myapp/deploy_check.py`, which reads `version` from
`/api/health/` (GET only, no secrets), every 30 s for the wait if one is given, through cold starts, and
compares it with `main`'s head. **It doesn't run on push** (IN-18): Render is set to deploy after CI
checks pass, and a check that waits for the deploy it is holding back blocked every deploy today.

| Result | Meaning | Run |
|---|---|---|
| match | production runs the pushed commit | passes |
| behind | production runs an older `main` commit: the deploy hasn't happened yet (today that's every release, BUG-07) | passes, with a warning on the run |
| mismatch | production runs a commit that isn't in `main`'s history (deployed from a branch, or `main` was rewritten) | fails |
| unknown | health has no `version` (`RENDER_GIT_COMMIT` isn't set) | fails |
| down | health couldn't be read for the whole wait | fails |

By hand, from a checkout: `python myapp/deploy_check.py --expected "$(git rev-parse origin/main)"
--wait-minutes 0`. It uses `SITE_URL` (the same repository variable as push alerts) when set,
otherwise the onrender.com address above.

"Behind" only warns. Render is set to **After CI Checks Pass** (`autoDeployTrigger: checksPass`, read by
ChatGPT for CL-08): when this check ran on every push it was one of the checks Render waited for, so each
deploy waited 20 minutes for itself, and commits less than 20 minutes apart cancelled the older run, which
Render counts as failed and skips. That is why nothing on 23 Dec deployed by itself after d575a29. Keep any
post-deploy check off the push event (#52 too).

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
