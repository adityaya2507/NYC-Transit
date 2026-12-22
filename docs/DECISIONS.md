# Decisions

Architectural and product decisions, newest first. Anything that costs money, adds a provider or
account, changes the data sources, or changes how production runs is `proposed` until Aditya
approves it. Format: context → options → decision → consequences.

## D-009 · 2026-12-22 · Cold starts: timetable in the deploy, then keep-warm or paid · proposed (Claude, CL-07)

**Context.** The free instance is asleep on most visits: the 10-minute GitHub cron that was meant to
keep it awake ran every ~6 h (BUG-35). A wake takes ~34 s (median, 37 runs), then trips use typical
times for 1–2 min while the timetable is downloaded and compiled again (BUG-36). Our start-up
code is ~2–3 s of that; the rest is Render. Details and figures: `docs/cold-starts.md`.

**Options.** A leave it · B compile the timetable at build time so it survives sleep (free;
changes `render.yaml`) · C free uptime monitor on `/api/push/key/` every 5 min (account needed;
uses ~744 of the workspace's 750 free hours, so all free services get suspended if anything else
in the workspace uses hours) · D Starter instance, $7/month at the 10 Dec reading · E trim
start-up code (≤ 3 s, not worth it alone).

**Proposal.** 1) B now, as a small Claude PR once Aditya approves the `render.yaml` build
change. 2) Aditya picks C (a stopgap, only if nothing else in the workspace is on free hours) or D
(the clean fix) under AD-04. 3) Fix the alerts timer separately (BUG-35); keeping the site awake
doesn't run alert checks. A keep-warm ping must not touch the database (Neon's free compute
hours).

**Needs Aditya:** approval of step 1's `render.yaml` change; the C/D choice; any account or spend.

## D-004 · 2026-12-20 · Multi-agent workflow · accepted (Aditya)

Aditya (founder, decides), ChatGPT (strategy, review), Claude and Muse (implementation) work
from this repository. Rules in `AGENTS.md`; work is claimed in `docs/TASKS.md`. Feature branches
and pull requests; nothing reaches `main` or production without review and Aditya's approval.
Ownership: Claude does routing, navigation, map rendering, modes, infrastructure and deploys;
Muse does security, search, provider policy, regression tests, licensing and docs.

## D-003 · 2026-12 · Map stays on Leaflet for now · accepted (Aditya)

Keep Leaflet unless there is a demonstrated technical reason to migrate (stated by Aditya in the
navigation brief). CL-03 evaluates MapLibre + OpenFreeMap / PMTiles; any migration needs a new
decision here.

## D-002 · 2026-12 · No paid services without approval · accepted (Aditya)

Free tiers and open data only unless Aditya approves. Keys are added by Aditya in Render's
environment (e.g. `MTA_BUS_TIME_KEY`), never by an agent.

## D-001 · 2026-12 · Hosting: Render free web service + Neon Postgres · accepted

Free plan, sleeps after 15 min idle (BUG-06). Cost estimates for 100 / 1k / 10k daily users are in
`docs/performance-and-costs.md`.
