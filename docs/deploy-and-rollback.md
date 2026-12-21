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
   (This step is manual because auto-deploy doesn't fire, BUG-07. See "Auto-deploy" below. Once
   that's fixed, check the service's **Events** page for the deploy instead.)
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

## Auto-deploy (CL-08, BUG-07)

**Symptom:** since at least 8 Dec 2026 (the day after `adityaya2507/NYC-Transit` was created as a
fork), Render hasn't deployed by itself when `main` moved. Every release has needed Manual Deploy.

**What the repository shows** (checked 2026-12-21; the Render dashboard isn't visible from the
agents' workspace, so the last step needs Aditya):

| Check | Finding | Rules out |
|---|---|---|
| Repo history | Created 2026-12-07 as a fork of `strangesybil/NYC-Transit`. BUG-07 was first seen the next day. `deploy.yml`'s AWS job only runs on `strangesybil/NYC-Transit` | Points at how the Render service is linked to this fork |
| Checks on `main` commits | `Tests` success, `Deploy to AWS` skipped. Render counts skipped as passing (changelog, 2025-06-24) | A failing CI check (mostly, see BUG-21) |
| Commit messages on `main` | None contain `[skip render]`, `[skip deploy]` or `[skip cd]` | Skip keywords |
| `render.yaml` | No `autoDeploy` / `autoDeployTrigger` field, so an existing service keeps whatever its dashboard says | Nothing (the dashboard decides) |
| GitHub deployments on this repo | None recorded | Weak sign only: not confirmed that Render reports to GitHub here |
| `Push alerts` runs | Scheduled runs attach a `check` run to `main`'s newest commit; six failed on `7f51d9b` (HTTP 502 while Render woke up) | Only matters under "After CI Checks Pass" (BUG-21) |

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
- Cause 3 or 4: set **Branch** to `main` and **Auto-Deploy** to **On Commit**.
- Cause 1: connect the repository through GitHub in the service's Settings, if Render allows it for
  an existing service. If it doesn't, the fallback is a new service from the Blueprint
  (`render.yaml`). That's a bigger change. Copy every environment value from the old service first,
  above all `DJANGO_SECRET_KEY` and `PUSH_VAPID_SECRET`. The Blueprint would generate new ones,
  which signs everyone out and breaks every saved push subscription. The URL would also change,
  and with it the `SITE_URL` variable for the push-alerts workflow.
- **Which trigger:** **On Commit** is enough. `main` only moves to a commit that already passed
  both workflows on its branch (step 3 above). "After CI Checks Pass" adds little, and a
  scheduled `Push alerts` failure on a fresh commit could hold a deploy back (BUG-21).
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
