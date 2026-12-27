# Deploying and rolling back (Render)

## Normal release

Policy: D-011 and `AGENTS.md` § "Review, merge and deploy".

1. Work on a feature branch (`claude/<task-id>-…`, `muse/<task-id>-…`) and open a pull request
   into `main`.
2. Wait for **CI and Deploy** (Django checks, migrations, Python + JS unit tests, static
   collection) to pass on the PR's head commit. For code changes, also run **Browser tests**
   (Chromium/WebKit/Firefox, journeys, axe accessibility scan, navigation simulations).
   Documentation-only PRs don't need Browser tests.
3. Get an approving review from someone other than the author. Then an authorized agent merges it,
   one PR at a time. The merge commit on `main` is a new commit that CI hasn't tested yet. Wait for
   **CI and Deploy** to pass on it before the next merge or a deploy.
4. Deploy. For now: Render dashboard → **nyc-transit-hub** → **Manual Deploy** → **Deploy latest
   commit**. Render runs `pip install`, `collectstatic` and `migrate`, then starts gunicorn. This
   step is manual because auto-deploy doesn't fire (BUG-07, "Auto-deploy" below). Once that's
   fixed, watch the service's **Events** page instead. Under D-011 a routine deploy of a tested
   `main` commit doesn't need Aditya's individual approval, but Render settings still do.
5. Check: `https://nyc-transit-hub-bwtw.onrender.com/api/health/` → `"version"` is the first 7
   characters of the commit, `"database": {"ok": true}`; `"timetable": {"ready": true}` within a few
   minutes (it downloads and compiles in a lower-priority child process). Open `/plan/`, plan a trip,
   and check the browser console has no Content-Security-Policy errors.

## Production version check (CL-01)

The **Production version check** workflow (`.github/workflows/deploy-check.yml`) runs **by hand only**,
from Actions → Production version check → Run workflow (it checks the branch you pick; set "wait minutes"
to wait for a deploy). Whoever deploys runs it afterwards (D-011). It runs `myapp/deploy_check.py`, which reads `version` from
`/api/health/` (GET only, no secrets), every 30 s for the wait if one is given, through cold starts, and
compares it with `main`'s head. **It never runs on push or on a schedule** (IN-18): Render deploys a commit only after every check run on
it passes, and both kinds of run attach to `main`'s newest commit, so one that waits for, or fails before,
the deploy holds it back (a test in `test_deploy_check.py` keeps it manual).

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

"Behind" only warns: the deploy may simply not have happened yet. Render **is** set to **After CI Checks Pass** (observed 2026-12-23). While this check ran on every push it was one
of the checks Render waited for: Render deployed only after its 20-minute wait, the check always ended "behind"
before the deploy could happen, and when a newer push cancelled it Render skipped that commit. **Done in IN-18
(#79):** it runs by hand only, checks once by default, and is never cancelled ("Auto-deploy", **Next
steps**, item 2).

## Rolling back

- **Fastest:** Render dashboard → nyc-transit-hub → **Events** (or Deploys) → pick the last good
  deploy → **Rollback to this deploy**. This redeploys that build; `main` is unchanged, so fix
  forward on a branch afterwards.
- **Through git:** `git revert <bad sha>` on a branch, open a PR, and follow the release steps
  above (CI, review, merge, deploy). Never force-push `main`.
- **Migrations:** every migration so far only adds tables or columns, so the previous build runs
  against the newer database. If a migration ever removes or renames something, deploy the code
  that stops using it first, and the migration in a later release.
- **Emergency switches (Render → Environment, then redeploy):** `CSP_ENFORCE=0` (report-only CSP),
  `ADMIN_ENABLED=0` (hide /admin/), `TIMETABLE_BUILD_PROCESS=0` (build the timetable in-process),
  `TIMETABLE_DOWNLOAD=0` (no timetable download: typical travel times only).

## Auto-deploy (CL-08, BUG-07)

**Symptom:** since at least 8 Dec 2026 (the day after `adityaya2507/NYC-Transit` was created as a
fork), Render hasn't deployed by itself when `main` moved. Releases have been deployed by hand or
through Render's API.

**Render's configuration as observed** (ChatGPT, through Render's API, 2026-12-23, PR #6 review):

| Setting | Value |
|---|---|
| Service | `nyc-transit-hub`, repository `https://github.com/adityaya2507/NYC-Transit`, branch `main` |
| Auto-deploy | `autoDeploy: yes`, `autoDeployTrigger: checksPass`. **"After CI Checks Pass" is already on** |
| Deploys | `7f51d9b` by hand on 10 Dec. `d575a29` triggered through the API on 23 Dec 16:11 UTC, live 16:12 (version, Neon and a subway trip checked after). No later `main` commit in the deploy list as of 17:29 UTC |
| Not visible through the API | Whether Render's GitHub app has access to the repo, and whether the service is linked by URL or through the app |

So the trigger isn't the problem, and turning on "After CI Checks Pass" again won't fix it. The
branch is right and auto-deploy isn't Off. **The cause is still unconfirmed.**

**What GitHub shows** (check runs on `main`, 2026-12-21 and 2026-12-23):

| Finding | What it means |
|---|---|
| **`f84ec27` had every check green by 16:40:56 UTC on 23 Dec** (Tests, Journeys, Production runs main; AWS job skipped). It still wasn't in Render's deploy list about 50 min later | With `checksPass` on and nothing failing, Render should have deployed it. The strongest sign that Render isn't receiving or acting on GitHub's events for this repo (linking or app access, below) |
| **Production runs main** (CL-01) waits up to 20 min for production to show the pushed commit, so it finishes ~20 min after the push | Under `checksPass`, Render can't deploy until this check finishes. Every deploy waits ~20 min, and the check always ends "behind", because it finishes before the deploy can start. It can't confirm anything |
| The same check is **cancelled** on most `main` commits that land within 20 min of the next one (`concurrency: cancel-in-progress`), e.g. `1bae4ac`, `dea3211`, `408b33f`, `4317224`, `ac02e66` | Render counts only success, neutral and skipped as passing, so it skips those commits. That's harmless while the newest commit's check passes, but deploys only happen in quiet spells |
| Scheduled `Push alerts` runs attach a `check` run to `main`'s newest commit. Six failed on `7f51d9b` (HTTP 502 while Render woke up, no retry). GitHub runs the `*/10` schedule only about 4 times a day (BUG-35, PR #13) | A failed one on the newest commit would block that deploy |
| The daily `Rebuild bus and LIRR schedule data` run (09:23 UTC, `bus-data.yml`) also attaches to `main`'s newest commit. It normally stops in seconds; on the days it downloads the MTA feeds, a failed download would fail it (IN-18 review) | Rare, same effect: a failed run on an undeployed commit would skip that deploy |
| Older checks: `Tests` success, `Deploy to AWS` skipped (Render counts skipped as passing since 2025-06-24). No `[skip render]`/`[skip deploy]`/`[skip cd]` in commit messages. `render.yaml` sets no trigger | Rules out a failing CI job, skip keywords and the Blueprint |
| Repo created 2026-12-07 as a fork of `strangesybil/NYC-Transit`. No GitHub deployments recorded | Points at how Render is linked to this fork (weak sign only) |

**Remaining likely causes, most likely first:**

1. **Render isn't receiving this repo's GitHub events.** Either the service is linked by public Git
   URL rather than through Render's GitHub app (no auto-deploy for those), or the app can't see the
   fork (installed for "Only select repositories" without `NYC-Transit`, or on another account).
   This fits `f84ec27`.
2. **A check that doesn't pass on the newest commit:** a cancelled or not-yet-finished Production
   runs main, or a failed `Push alerts` run (BUG-35). This can delay or skip a deploy, but it
   doesn't explain `f84ec27`.

**Next steps (read-only first):**

1. **Aditya (AD-06), 5 minutes, changes nothing:**
   - GitHub → **Settings** → **Applications** → **Installed GitHub Apps** → **Render** →
     **Configure** → *Repository access*. Is `NYC-Transit` included?
   - Render → nyc-transit-hub → **Settings**: does the repository show as connected through
     GitHub (with the GitHub mark), or as a public URL?
   - Render → **Events**: is there an "auto-deploy skipped" entry for `f84ec27` or `fa686ed`, and
     what reason does it give?
2. **CL-01 / IN-15 owners** (done: #79 for `deploy-check.yml`, #52 for `post-deploy.yml`, both off the push
   event): stop the post-deploy checks from gating the deploy they wait for.
   Start them after the deploy (for example from a Render deploy event or a manual dispatch)
   instead of on the push, or give them no wait on push. Also consider not cancelling
   in-progress runs. Muse (MU-05) reviews any workflow permission change.
3. **BUG-35:** a retry on 502/503 in `Push alerts`, or a timer that doesn't attach checks to `main`.

**Not without a need and Aditya's approval:** no relinking, no changes to the GitHub app's access,
no recreated service, no Render settings changes. If relinking does turn out to be needed, connect
the existing service through GitHub in its Settings. Recreating it from the Blueprint is a last
resort. In that case, copy every environment value over first, above all `DJANGO_SECRET_KEY`,
`PUSH_VAPID_SECRET` and `DATABASE_URL`. The Blueprint would generate new secrets, which signs
everyone out and breaks every saved push subscription. The URL would change too, along with
`SITE_URL`.

**Trigger:** keep **After CI Checks Pass**. Under D-011 the merge commit on `main` isn't a tested
PR head, so Render should wait for CI on it (Muse's review of PR #6). "On Commit" would only be
safe with branch protection requiring Tests and Browser and up-to-date branches. A deploy hook from
GitHub Actions is the fallback only if the GitHub link can't be fixed. Never pass `ref=`, which
turns auto-deploy off.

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
  `feed_down:<feed>` (no copy of that MTA realtime feed could be read: none yet, or refreshing it
  keeps failing), `feed_stale:<feed>` (older than the planner's 5-minute cut-off, or stamped more than a
  minute in the future, so trips say "scheduled"), `elevators_stale` (older than the 30 minutes a
  step-free trip trusts), `schedule_expiring:<name>` (21 days or fewer left), `schedule_not_loaded:<name>`
  (the bus or LIRR table isn't loaded yet, normal for a minute or two after a start), `monitoring_error`
  (the block itself couldn't be built; health still answers).
- `feeds`, `elevators`, `alerts`: `age_s` and `state` (`fresh` / `stale` / `down`, or `unknown` for a
  source this worker hasn't asked yet). Alerts are refreshed when pages are opened, so an old copy on a
  quiet night is reported but isn't a problem by itself.
- `schedules`: each bundled schedule's `loaded`, `last_day` and `days_left` (Metro-North is loaded for this, as
  `mnr.status()` already does, so it is listed the same way before and after a cold start).
- **Public or not:** Muse's health split (#112) decides which of these fields stay on the public endpoint;
  this PR is meant to land with or after it.

What to do: `feed_down` for every feed at once is the MTA or our network, not a deploy; wait and
re-check. A `schedule_expir…` problem means rebuilding that data (`bus-data.yml`, `mnr-data.yml`,
`build_transit_data`) and deploying it. Nothing here costs anything or downloads extra: it reads what
the health check already fetched.
