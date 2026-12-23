# Deploys and rollback (Render, free plan)

**How a change goes live:** a PR merges into `main`, and **CI and Deploy** runs (Django checks, backend and frontend
tests, collectstatic). With `autoDeployTrigger: checksPass` (render.yaml), **Render deploys only after that check
passes on main**, together with every other check on that commit (Journeys, Browser tests). A red main never deploys.

**Checking a deploy:** run **Post-deploy check** by hand (Actions → Post-deploy check → Run workflow; set "wait
minutes" to wait for the deploy). It reads `/api/health/` through `myapp/deploy_check.py` (the version must be a
7–40 digit hex SHA in `main`'s history), then opens the main pages and plans one real trip. Only a failing smoke test
on the expected commit suggests a rollback; a newer live build ("superseded") or one not live yet never does. The
**Production version check** runs every 3 hours by itself.

**Never put a deploy check on the push event** (or `workflow_run` from CI): with "after CI checks pass", Render waits
for every check on the commit, so a check that waits for that deploy holds it back, and a cancelled one makes Render
skip the commit (that blocked every deploy on 23 Dec; IN-18, #79).

**If the service wasn't created from the Blueprint**, render.yaml's `autoDeployTrigger` isn't read. Aditya sets the
same thing once: Render dashboard → the service → Settings → Auto-Deploy → **After CI Checks Pass**. This is a
dashboard setting, so agents can't change it.

**Roll back** (anyone with Render access, about 2 minutes):
1. Render dashboard → **nyc-transit-hub** → **Events**.
2. Find the last deploy marked live before the bad one → **Rollback** → confirm. Render redeploys that build. It doesn't
   rebuild, so it's fast, and the database is untouched.
3. Rollback turns auto-deploy off for that service. Fix or revert on `main` with a PR, then turn Auto-Deploy back on
   (After CI Checks Pass).
4. Run **Post-deploy check** by hand (Actions → Post-deploy check → Run workflow) to confirm.

**Database:** migrations run in the build command. A migration that drops or renames columns isn't undone by a
rollback. Such migrations need a two-step change: add the new thing, deploy, then remove the old.

**Cold starts:** the free plan sleeps after idle time, so the first request can take ~30–60 s; deploy_check waits
90 s per request. With "wait minutes" set, Post-deploy check waits up to 25 min for the new version. Since CL-07b, the subway timetable is compiled during the build so a wake doesn't
wait for it.
