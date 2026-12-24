# Incidents: levels and what to check (IN-82)

The health problem codes below (`feed_down`, `feed_stale`, `schedule_expired:*`, `schedule_expiring:*`,
`elevators_stale`) come from the `monitoring` block added by #62 (IN-80); until it is merged, read
`feed_ages` in `/api/health/diagnostics/` (staff/token) and `buses.days_left` in `/api/health/` instead.

For anyone on the team (agents included) who notices the live site misbehaving. Production:
https://nyc-transit-hub-bwtw.onrender.com (Render free plan, one instance, sleeps after 15 min idle).
Agents may investigate, roll back a bad deploy (D-011) and fix forward on a branch. **Render settings,
environment variables, plans and the database are Aditya's** (`AGENTS.md`): an agent writes down which
switch it recommends and why, in `docs/HANDOFF.md`, and doesn't flip it.

## Levels

| Level | What it means | Examples | Response |
|---|---|---|---|
| **P1** | Riders can't use the site, or it tells them something unsafe | Every page 5xx after a deploy; trips through a station a step-free rider can't use; times shown as live that aren't | Roll back the last deploy first, investigate after. Note it in `docs/BUGS.md` and `docs/HANDOFF.md` the same hour |
| **P2** | A main feature is wrong or missing, the rest works | Trip planner errors for one mode; map won't load tiles; one MTA feed down for hours; bus schedule expired | Fix forward on a branch (PR, review, CI). Roll back only if the last deploy caused it |
| **P3** | Degraded but honest | Cold start of 25–40 s; alerts an hour old at night; one search provider slow | Record in `docs/BUGS.md`; schedule with the backlog |

Not an incident by itself: the first visit after idle taking 25–40 s (BUG-06, free plan), or
`schedule_expiring:*` in diagnostics (once #62 is merged, in `/api/health/diagnostics/`; it is a deadline: rebuild the data before it becomes P2).

## First five minutes

1. `GET /api/health/` (wakes the instance; give it up to a minute).
   - `version`: which commit is live. Compare with `main` and the last deploy in Render's events.
   - `database.ok` false → HTTP 503: Neon is unreachable or out of free compute. P1 if it lasts.
   - `timetable.ready` false for more than ~5 minutes after a start: the timetable build failed
     (`timetable.error`). Trips fall back to typical times.
   - `monitoring.status` / `monitoring.problems`, once #62 (IN-80) is merged (codes in `docs/deploy-and-rollback.md`).
     `feed_down` on **every** feed at once is the MTA or the network, not our deploy.
2. Open `/`, `/plan/` (plan one trip), `/map/`, `/lines/`. Check the browser console for CSP errors.
3. Did it start with a deploy? Render → Events. If yes and it's P1: **roll back** (below).

## Symptom → likely cause → what to do

| Symptom | Likely cause | Do |
|---|---|---|
| All pages 5xx right after a deploy | Bad build, failed migration, start-up crash | Roll back to the previous deploy in Render; fix on a branch |
| `/api/health/` 503, `database.ok: false` | Neon down, connection limit, or free compute used up | Wait and re-check; note the time. Changing the database or plan is Aditya's |
| Trips say "scheduled" everywhere | MTA realtime feeds stale or down (`feed_stale` / `feed_down`) | Nothing to deploy; check again in 10 minutes. If one feed is down for hours, note it in BUGS |
| Bus legs say "Bus times estimated" | Bus schedule past its last day (`schedule_expired:buses`) | Merge the `bus-out-<date>` branch the daily `bus-data.yml` job publishes, then deploy |
| Step-free trips all say "outages not checked" | Elevator feed stale (`elevators_stale`) | Expected while the MTA elevator feed is down; nothing is hidden. Note in BUGS if it lasts |
| CSP errors in the console, a page broken | A new script or host not in the policy | Fix forward. Emergency only: Aditya sets `CSP_ENFORCE=0` (report-only) |
| Pages show old content after a deploy | Service worker still on the old version | The page offers "Reload"; code is network-first (`docs/service-worker-audit.md`, once #60 is merged) |
| Timetable never ready, high memory | Build in a child process failing | Aditya can set `TIMETABLE_BUILD_PROCESS=0` or `TIMETABLE_DOWNLOAD=0` (typical times only) |
| Very slow first visit | Free instance waking (cold start) | Not an incident. Options are in CL-07 / D-009 |

## Rolling back

`docs/deploy-and-rollback.md` § "Rolling back": Render → Events → last good deploy → **Rollback to this
deploy** (fastest; `main` unchanged, then fix forward), or `git revert` on a branch through the normal
PR flow. Never force-push `main`. After any rollback, check `/api/health/` `version` again.

## Afterwards

Write what happened in `docs/BUGS.md` (symptom, cause, fix, how it was noticed) and a line in
`docs/HANDOFF.md`. If a check would have caught it sooner, add it (a test, a health problem code, a
release-checklist line).
