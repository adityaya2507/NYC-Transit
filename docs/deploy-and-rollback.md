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

The **Production version check** workflow (`.github/workflows/deploy-check.yml`) runs after every
push to `main`, and by hand from Actions → Production version check → Run workflow (it checks the
branch you pick). It runs `myapp/deploy_check.py`, which reads `version` from `/api/health/` (GET
only, no secrets) every 30 s for up to 20 minutes, through cold starts, and compares it with the
pushed commit:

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

"Behind" only warns, because the release step that would fix it (Manual Deploy) needs Aditya. If
Render is set to **After CI Checks Pass** (D-006 option a), this check is one of the checks Render
waits for. Render would then deploy only after the check's 20-minute wait, and the check would
always end "behind" before the deploy had happened. So under (a), first stop this check from
running as a check on the pushed commit: for example, start it from a deploy event, or wait
outside the run. See "Auto-deploy", **Which trigger**.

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
fork), Render hasn't deployed by itself when `main` moved. Every release has needed Manual Deploy.

**What the repository shows** (checked 2026-12-21; the Render dashboard isn't visible from the
agents' workspace, so the last step needs Aditya):

| Check | Finding | Rules out |
|---|---|---|
| Repo history | Created 2026-12-07 as a fork of `strangesybil/NYC-Transit`. BUG-07 was first seen the next day. `deploy.yml`'s AWS job only runs on `strangesybil/NYC-Transit` | Points at how the Render service is linked to this fork |
| Checks on `main` commits | `Tests` success, `Deploy to AWS` skipped. Render counts skipped as passing (changelog, 2025-06-24) | A failing CI check (mostly, see BUG-35) |
| Commit messages on `main` | None contain `[skip render]`, `[skip deploy]` or `[skip cd]` | Skip keywords |
| `render.yaml` | No `autoDeploy` / `autoDeployTrigger` field, so an existing service keeps whatever its dashboard says | Nothing (the dashboard decides) |
| GitHub deployments on this repo | None recorded | Weak sign only: not confirmed that Render reports to GitHub here |
| `Push alerts` runs | Scheduled runs attach a `check` run to `main`'s newest commit; six failed on `7f51d9b` (HTTP 502 while Render woke up, no retry). GitHub runs the `*/10` schedule only about 4 times a day (BUG-35, PR #13) | Only matters under "After CI Checks Pass" (BUG-35) |

**Likely causes, most likely first.** All of these are in the Render dashboard or the GitHub app
settings, not in the code:

1. **The service is linked as a "Public Git Repository" (a plain URL)**, not through Render's GitHub
   app. The repo is public, so that works for Manual Deploy, but Render offers no auto-deploy for
   URL-linked services. That matches "every release needs Manual Deploy".
2. **Render's GitHub app can't see this fork.** For example, it's installed for "Only select
   repositories" and `NYC-Transit` (the fork) isn't in the list, or it's installed on another account.
3. **Auto-Deploy is set to Off** in the service settings. Calling a deploy hook with a commit `ref`
   also turns auto-deploy off.
4. **The linked branch isn't `main`.**

**Checks for Aditya (about 5 minutes, nothing changes until step "Fix"):**

1. Render → **nyc-transit-hub** → **Settings** → *Build & Deploy*. Note three values:
   **Repository** (`adityaya2507/NYC-Transit` with the GitHub mark, or a plain `https://` URL?),
   **Branch** (should be `main`) and **Auto-Deploy** (On Commit / After CI Checks Pass / Off).
2. GitHub → your **Settings** → **Applications** → **Installed GitHub Apps** → **Render** →
   **Configure** → *Repository access*. Is `NYC-Transit` included?
3. Render → nyc-transit-hub → **Events**. Are there "auto-deploy skipped" entries for recent `main`
   commits? If so, what reason does each give?

**Fix (production settings, Aditya only; proposal D-006):**

- Cause 2: add `NYC-Transit` to the Render app's repository access.
- Cause 3 or 4: set **Branch** to `main` and **Auto-Deploy** to the trigger below.
- Cause 1: connect the repository through GitHub in the service's Settings, if Render allows it for
  an existing service. If it doesn't, the fallback is a new service from the Blueprint
  (`render.yaml`). That's a bigger change. Copy every environment value from the old service first,
  above all `DJANGO_SECRET_KEY` and `PUSH_VAPID_SECRET`. The Blueprint would generate new ones,
  which signs everyone out and breaks every saved push subscription. The URL would also change,
  and with it the `SITE_URL` variable for the push-alerts workflow.
- **Which trigger: "After CI Checks Pass".** Since D-011, PRs merge with merge commits, so the
  commit that lands on `main` isn't the one CI tested on the branch (Muse's review of PR #6).
  "After CI Checks Pass" makes Render wait for **CI and Deploy** on that merge commit. IN-15
  (PR #52) sets the same trigger in `render.yaml` (`autoDeployTrigger: checksPass`). Render only
  reads that field if the service was created from the Blueprint; otherwise use the dashboard.
  - **Before switching (CL-01):** the Production version check runs on every push to `main` and
    waits up to 20 minutes for that commit to go live. Under this trigger Render waits for that
    check, so every deploy would be about 20 minutes late, and the check could never see the
    commit live. Change how that workflow starts first (§ Production version check), and do the
    same for IN-15's post-deploy check (PR #52) if it attaches to the same commit.
  - **Known risk (BUG-35):** a scheduled `Push alerts` run that fails with a 502 on the newest
    `main` commit counts as a failed check, so Render would skip that deploy. Fix BUG-35 (a retry
    on 502/503, or a timer other than GitHub's cron) first, or deploy that commit by hand when it
    happens. A later commit deploys normally.
  - **"On Commit"** only if `main` has branch protection that requires **Tests** and
    **Browser** to pass and branches to be up to date before merging. Without it, an untested
    merge commit could go live.
- **Not recommended for now:** a deploy hook called from GitHub Actions. It needs a new repository
  secret, a workflow change (Muse's MU-05 covers workflow permissions) and still depends on Render.
  Use it only if the GitHub link can't be fixed. Never pass `ref=`, which turns auto-deploy off.

**After the fix:** release step 4 becomes "wait for the deploy on the Events page". Then check
`/api/health/` `version` as before. CL-01 turns that version check into a CI step.

## Data files

Bus and LIRR schedules (`data/bus.json.gz`, `data/lirr.json.gz`) and entrances (`data/exits.json`)
are built in GitHub Actions (`data-bus-*`, `data-exits-*` branches) and copied to `main` like code.
The bus schedule covers about three months: rebuild it each MTA "pick" (quarterly). The current one
ends 2027-01-02.
