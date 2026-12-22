# Cold starts on the free Render plan (CL-07)

Written 2026-12-22 by Claude. Doc only: nothing in production, the workflows or `render.yaml` was
changed. The proposal is D-009 in `docs/DECISIONS.md`; the choice that costs money or needs a
sign-up is Aditya's (AD-04).

## Summary

- **The site is asleep almost every time someone opens it.** The "every 10 minutes" Push alerts
  workflow, which the docs said keeps the site awake, really ran **44 times in 15 days** (about
  2,100 were scheduled). Runs were never less than 2.8 hours apart; the median gap was 6.2 hours.
  Render sleeps after 15 minutes, so every one of those runs, and most visitors, met a sleeping server.
- **A wake costs about 35 s, then 1–2 minutes of reduced trips.** The median wake was 34 s (p90
  41 s, max 94 s), measured by the workflow's own request. After that, the subway timetable is
  downloaded and compiled again, because the free instance loses its files when it sleeps. Until
  that finishes (1–2 minutes on 0.1 CPU), trips use typical travel times and the build competes
  with requests for the CPU.
- **Saved-line alerts are checked about four times a day, not every 10 minutes** (BUG-35). The same
  workflow is what triggers them.
- **Our own start-up code is not the problem.** Importing the app takes 0.23 CPU-seconds (about
  2–3 s at Render's 0.1 CPU). Most of a 34 s wake is Render starting the instance, which we can't
  shorten.

## Measurements

### Push alerts workflow, 7–22 Dec 2026

Source: GitHub Actions run history for `.github/workflows/push-alerts.yml` (cron `*/10 * * * *`),
all 44 runs. "Wake" is the duration of the step that calls `/api/push/run/` with a 120 s limit.

| | Value |
|---|---|
| Runs scheduled (every 10 min, 15 days) | ~2,130 |
| Runs that happened | 44 |
| Gap between runs: min / median / max | 2.8 h / 6.2 h / 18.1 h |
| Gaps under 15 min (the site would still be awake) | 0 |
| Successful runs | 37 |
| Request time on success: median / p90 / max | 34 s / 41 s / 94 s |
| Failures | 7: six HTTP 502 within 0–3 s (18 Dec 17:39 to 20 Dec 06:21 UTC, mixed with successful runs), one 120 s timeout with no answer (7 Dec) |

A few successful runs took 0–4 s. The site was already awake then, after a real visit or a deploy.

GitHub runs scheduled workflows on a best-effort basis: runs are delayed or dropped when GitHub is
busy, and here most were dropped. GitHub also turns schedules off in a public repository after 60
days without repository activity. Neither can be changed from our side, so GitHub cron can't keep
the site awake and isn't a reliable timer for alerts either.

The 502s fail the run and nothing retries, so those alert checks were skipped. I couldn't see why
Render answered 502 (Render's logs are only on the dashboard). Something to look at when BUG-35 is fixed.

### Start-up, local (2-CPU container, 22 Dec)

`gunicorn` as on Render (1 worker, 8 threads), `TIMETABLE_DOWNLOAD=0`, three runs:

| | Value |
|---|---|
| Import of the app (`nyctransit.wsgi`): CPU / memory | 0.23 CPU-s / 45 MB |
| From starting gunicorn to the first health-check answer | 0.34–1.2 s |
| First home page, planner page, `/api/map/`, `/api/health/` | 10–30 ms, 3 ms, 60 ms, 250 ms |

At 0.1 CPU that is roughly 2–4 s of the wake. The rest is Render's container start (Render's own
figure: "about one minute").

### What Render's free plan does (render.com/docs/free, read 22 Dec 2026)

- Spins a free web service down after 15 minutes without inbound traffic; spinning up takes about a minute.
- Local file changes are "lost every time the service redeploys, restarts, or spins down". This
  includes the compiled timetable in `/tmp` (`timetable.RUNTIME_PATH`). There is no bundled
  timetable in the repo, so every wake downloads and compiles it again.
- 750 free instance hours per **workspace** per month. If they run out, Render suspends **all**
  free web services in the workspace until the next month.
- Render may restart a free service at any time.
- The page says nothing about keep-alive pings.

## Options

| | What | Wake delay | Reduced trips after a wake | Cost / approval | Risks |
|---|---|---|---|---|---|
| **A. Leave it** | Today | ~35 s on most visits | 1–2 min after each wake | $0 | Riders' first impression is a 30-second wait; alerts stay hours late |
| **B. Build the timetable at deploy time** | `buildCommand` compiles the timetable into the deploy, and start-up treats that file as fresh for 2 days | Same | **Gone** (the file is in the deploy, so it survives sleep) | $0. Changes `render.yaml`, so it needs approval | The build needs the MTA download; it must not fail the deploy if the download fails (then start-up falls back to today's behaviour). Builds take ~1–2 min longer |
| **C. Free uptime monitor** (e.g. UptimeRobot, 5-min checks) on `/api/push/key/` | Keeps the instance awake | **Gone** while the monitor works | Only after deploys and Render's own restarts | $0. Needs an account (AD-04) | Uses ~744 of the workspace's 750 free hours: **any other free service in the workspace would push it over, and Render then suspends all of them**. Must hit an endpoint that doesn't touch the database (below) |
| **D. Paid instance** (Starter, $7/month at the 10 Dec reading; check before buying) | No sleeping, 0.5 CPU | **Gone** | Only after deploys/restarts, and ~5× faster (0.5 vs 0.1 CPU) | $7/month, needs approval (D-002) | None technical; trips also get faster |
| **E. Lighter start-up code** | Trim imports, lazy-load modules | Saves at most ~2–3 s of ~35 s | No change | $0 | Not worth doing on its own |

**Database (Neon) note for C and for any BUG-35 fix.** `/api/push/key/` doesn't use the database;
`/api/push/run/` does. Calling the database every 5–10 minutes keeps Neon's compute from
suspending, which could use most or all of the free 100 compute-hours a month. A keep-warm monitor
should call `/api/push/key/` only. Run alert checks only as often as alerts need, and check Neon's
usage page before making them more frequent.

**What the rider sees today while waiting.** Returning visitors get the cached app from the service
worker after 8 s (documented in `docs/performance-and-costs.md`). New visitors see Render's
"waking up" page (BUG-06). B, C and D don't change that page. C and D remove it most of the time.

## Recommendation (D-009, proposed)

1. **B now (free, no account):** build the timetable at deploy time. It removes the reduced-trip
   window after every wake and after Render's own restarts, and keeps helping after option C or D.
   Claude can do it as a small PR (code, a test and the `render.yaml` build command) once Aditya
   approves the `render.yaml` change. Until it's merged and deployed, production is unchanged.
2. **Then C or D (Aditya, AD-04):**
   - With no other free service in the Render workspace, **C** is a working free stopgap. Point the
     monitor at `/api/push/key/`, every 5 minutes.
   - **D ($7/month)** is the clean fix once the beta has regular users. It removes the wake and makes
     trips about 5× faster, with no workspace-hours risk.
3. **Separately, fix the alerts timer (BUG-35).** Keeping the site awake doesn't make alert checks
   run. Something has to call `/api/push/run/` on a reliable schedule, and the GitHub cron isn't
   one. That's a design choice for the push-alerts owner (an in-process timer on an always-on
   instance, a monitor that sends the token header, or a paid Render cron job). It's listed in
   `docs/BUGS.md`, not decided here.

## What this doesn't cover

- No wake was measured from a browser for this doc. Production isn't reachable from the agent
  sandbox, and the figures come from the workflow's own requests. BUG-06's 27 s home page (20 Dec)
  fits them.
- The 1–2 minute timetable build after a wake comes from `docs/security-and-performance.md` and the
  code path. I didn't time it on Render.
- Free-plan terms and prices change. Re-read render.com/docs/free, render.com/pricing and
  neon.com/pricing before acting.
