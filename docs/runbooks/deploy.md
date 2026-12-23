# Deploys and rollback (Render, free plan)

**How a change goes live:** a PR merges into `main`, and **CI and Deploy** runs (Django checks, backend and frontend
tests, collectstatic). With `autoDeployTrigger: checksPass` (render.yaml), **Render deploys only after that check
passes on main**. A red main never deploys. Then **Post-deploy check** (`post-deploy.yml`) waits until
`/api/health/` reports the new commit (`version`), opens the main pages and plans one real trip. A failure turns it
red and its summary says what failed.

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

**Cold starts:** the free plan sleeps after idle time, so the first request can take ~30–60 s. Post-deploy check waits
up to 25 min for the new version. Since CL-07b, the subway timetable is compiled during the build so a wake doesn't
wait for it.
