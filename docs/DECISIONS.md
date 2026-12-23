# Decisions

Architectural and product decisions, newest first. Anything that costs money, adds a provider or
account, changes the data sources, or changes how production runs is `proposed` until Aditya
approves it. Format: context → options → decision → consequences.

## D-012 · 2026-12-23 · Metro-North GTFS as a data source (CL-09) · accepted (under D-011, 2026-12-23)

**Context:** CL-09 adds Metro-North. Stage 1 (PR #15) only compiles the MTA's free Metro-North
GTFS (`gtfsmnr.zip`, the same MTA feed family and developer terms as the LIRR feed we already use)
on GitHub Actions; nothing reaches riders. Muse's licensing review on PR #15 asked for this entry
before stage 2.

**Proposal:** use the feed server-side only. It's compiled offline into `data/mnr.json.gz` and
the browser never fetches MTA servers directly. It credits "MTA" like the LIRR does, with the
same non-affiliation wording, and uses line names and colours from the feed, under the existing
MTA naming/IP question in `docs/licensing.md` (MU-09). Planner behaviour like the LIRR's: Metro-North
is offered only when it saves real time unless the rider turns it on, and it's priced as its own
ticket, with no OMNY transfer.

**Decision:** accepted under D-011 (`AGENTS.md`: a new free official source with no account, key or cost is
allowed once its licence is recorded in `docs/licensing.md`). This is not a separate individual
approval by Aditya; the PR #17 review asked for the D-011 route. The source is recorded in
`docs/licensing.md` (Metro-North static GTFS and GTFS-realtime rows).

**Conditions (Muse, PR #15 licensing review):**
- Compile the static feed server-side only (GitHub Actions / `myapp/mnr.py` into
  `myapp/data/mnr.json.gz`); the realtime feed is fetched by our server only.
- No client-side fetching of MTA servers: the browser never contacts `mta.info` or `rrgtfsfeeds`.
- Credit the MTA ("Data from the MTA") and say the site isn't affiliated with the MTA; the app
  footer now names subway, LIRR and Metro-North.
- Line names and colours from the feed stay under the existing MTA naming/IP question (MU-09).
- LIRR-style offering: shown only when it saves real time unless the rider opts in, priced as its
  own ticket with no OMNY transfer.

**Consequences:** Muse recommended yes (PR #15 review). Stage 2 (planner, fares) can proceed.
No cost, key or account involved.

## D-006 · 2026-12-21 · Render auto-deploy from `main` (CL-08) · proposed (needs Aditya)

**Context:** Render never deploys by itself (BUG-07), so every release waits for someone with
the Render dashboard. The code can't fix this; the cause is in Render's service settings or the
Render GitHub app's access to this fork (`docs/deploy-and-rollback.md` § Auto-deploy).

**Options:** link the service to `adityaya2507/NYC-Transit` through the Render GitHub app on
branch `main`, then pick a trigger: (a) **After CI Checks Pass**; (b) **On Commit**; (c) a deploy
hook called from GitHub Actions after the tests (needs a repository secret and a workflow change);
(d) keep Manual Deploy.

**Proposal:** (a), revised after Muse's review (PR #6, 2026-12-23). Under D-011, merge commits
reach `main` without having been tested as a PR head, so Render should wait for **CI and
Deploy** on them. IN-15 (PR #52) proposes the same trigger in `render.yaml`. Fix BUG-35 first
(scheduled `Push alerts` 502s count as failed checks on the newest commit), or accept an
occasional skipped deploy. Also change how CL-01's Production version check starts first: it runs
on each push to `main` and waits up to 20 min for that commit to go live, so under (a) Render
would wait for it, and it would end "behind" before the deploy. Until both are done, (b) with
branch protection is the safer interim setting. (b) only with branch protection requiring Tests + Browser and
up-to-date branches. (c) only if the GitHub link can't be fixed. Don't recreate the service unless
it can't be relinked. If it must be recreated, copy `DJANGO_SECRET_KEY`, `PUSH_VAPID_SECRET` and
`DATABASE_URL` over first.

**Consequences:** every merge to `main` goes live within minutes, so reviews before merge matter
more. Rollback stays as documented (Render → Events → Rollback). No cost. No new provider.
Linking the service and choosing the trigger are Render settings, so they stay with Aditya (AD-06).

## D-005 · 2026-12-20 · Step-free trip safety rule · in review (CL-12 PR)

Context: step-free checks were spread across both planners and the entrance picker, and several
gaps (BUG-14 to BUG-18) could send a wheelchair user somewhere they can't go.
Decision: `myapp/accessibility.py` is the one place that decides which stations a step-free trip
may use: fully accessible (MTA list) and accessible elevator working, counting outages scheduled
for the trip's time. Partially accessible stations count as not step-free. The rider's own start
and end are allowed, with a warning. Every trip is checked again before it's shown, and failures
are dropped and logged. `elevator_outages_considered` is true only when the outage list is fresh
(under 30 min) and every accessible-elevator outage matched a station. Step-free entrances are
elevators and ramps only, never stairs.
Consequences: when elevators are out, some step-free trips disappear or get longer, and more
trips say "outages not checked". That's intended. A street-level elevator outage blocks the whole
station (or its listed lines), even if another street elevator works. That's conservative.
Addendum (PR #2 review): a step-free answer never *labels* an option step-free unless it is
verified. Each option is graded `verified` (every station usable now, outages checked, an elevator
or ramp entrance known wherever it uses the street), `unverified` (outages unknown, or no known
step-free entrance) or `not_step_free` (uses a station the rider picked that a wheelchair user
can't use now). Only `verified` gets the "Step-free" label; the others get "Step-free not
verified" / "Not step-free", and verified options are listed first. `step_free_status` on the
answer is the best grade (`none` if there are no options), so "no verified step-free route" is
explicit. We chose labelling over hiding unverified trips: with the feed down, hiding would leave
riders with nothing, and the grade plus warning says exactly what wasn't checked.

## D-011 · 2026-12-23 · Autonomous review, merge and deploy · accepted (Aditya)

Aditya's instruction of 23 Dec 2026: authorized engineering agents may merge independently reviewed PRs
after all required CI checks pass; routine tested production deployments don't need his individual
approval; ChatGPT manages engineering and architecture but isn't the only permitted reviewer (Muse, Codex,
Claude, Antigravity may review changes outside their own work); documentation-only changes may use a
streamlined review; branch protection, security controls and rollback stay; spending stays at $0; platform
security restrictions are never bypassed. Recorded in `AGENTS.md` § "Review, merge and deploy". Supersedes
the merge/deploy parts of D-004.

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
