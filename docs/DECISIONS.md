# Decisions

Architectural and product decisions, newest first. Anything that costs money, adds a provider or
account, changes the data sources, or changes how production runs is `proposed` until Aditya
approves it. Format: context → options → decision → consequences.

## D-014 · 2026-12-25 · Replacement shuttle buses planned from the alert text, with estimated times · recorded (Claude Account 1, routing owner; no cost, reversible)

**Context:** CL-28 keeps trips off a stretch closed for planned work, but the MTA usually runs free shuttle buses
there, and riders were sent far around the work instead. The MTA publishes no shuttle timetable or stop list: the
alert only says the buses run ("Free shuttle buses provide alternate service between X and Y").
**Options:** (a) show the alert only (before); (b) shuttle legs with estimated times, built from the line's own
stopping pattern; (c) wait for a shuttle feed (none exists in the MTA's GTFS or GTFS-RT).
**Decision:** (b), only when the alert's header or description says "shuttle bus" and it names stations we can place.
The bus runs from the last open station before the closed stretch to the first open one after it, stopping at each
closed station, every 10 minutes all service day, taking twice the train's time plus 30 s a stop. Every shuttle leg is
`estimated`, the card says so, and it is free; the next train is priced as if the line were running (one subway trip).
**Consequences:** trips to stations only the closed line serves (191 St, 215 St on the 1) get a direct answer. The
times can be off where the real shuttle runs a different route or less often; the constants are in `shuttles.py`.
If the MTA charges again on re-entry at a shuttle's end, the fare would be too low: to verify on an official page. Until then the train after a shuttle says re-entry is usually free but unconfirmed (`after_shuttle`, all 6 languages). Two separate closed stretches on one line get two shuttles. Shuttles run the whole service day of the suspension that applies at the trip's start, like CL-28's closure: a long trip that outlasts the work window can still be offered one.

## D-013 · 2026-12-23 · Integration while Aditya is offline · accepted (Aditya, 23 Dec)

**Context:** Aditya authorized agents to merge and deploy approved changes while he's offline. Rules:
- an independent review at the current head, and every required check green;
- merge one at a time and check `main` in between;
- one integration owner at a time;
- no spending, no permission changes, no destructive database operations, no branch deletions, no load tests.

**Practice adopted:**
- The integration owner claims the role on #21 and hands over there.
- Before each merge, the owner checks `main`'s CI and its newest commit. A merge of `main` into a PR that
  conflicted only in docs keeps both sides. Any code conflict resolution is described on the PR.
- Every frontend PR that changes the service worker's `PRECACHE` takes the **next** `CACHE` version at merge
  time and keeps every earlier entry.
- A hung CI job gets one re-run. The hang is logged in BUGS.

**Consequences:**
- Tonight's merges are recorded in `docs/reports/morning-2026-12-24.md`.
- Deploys still depend on Render (BUG-07).
- Overlap between agents at the start of the night shows the claim has to be visible where every agent
  looks. Next time, post the claim in HANDOFF as well.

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

## D-006 · 2026-12-21, revised 2026-12-23 · Render auto-deploy from `main` (CL-08) · proposed (needs Aditya)

**Context:** Render doesn't deploy by itself (BUG-07). Render's configuration, read through its API
on 2026-12-23 (ChatGPT, PR #6 review), is already `autoDeploy: yes`, `autoDeployTrigger: checksPass`,
branch `main`, repository `https://github.com/adityaya2507/NYC-Transit`. Even so, `f84ec27`, with
every check green at 16:41 UTC, wasn't deployed. So the trigger isn't the cause, and turning it on
again won't fix it. The cause is unconfirmed. The likeliest one is that Render isn't receiving
GitHub events for this repo (URL-linked, or its GitHub app can't see the fork). Our own checks can
also delay or skip deploys: CL-01's 20-minute Production runs main check (cancelled when a newer
push arrives) and failed `Push alerts` runs (BUG-35). Details: `docs/deploy-and-rollback.md`
§ Auto-deploy.

**Proposal:**
1. Keep **After CI Checks Pass**. Under D-011, merge commits reach `main` without having been
   tested as a PR head.
2. Aditya checks, read-only, whether the Render GitHub app has access to `NYC-Transit`, whether
   the service shows as GitHub-connected, and what Render's Events say about `f84ec27` /
   `fa686ed` (AD-06).
3. The CL-01 / IN-15 owners make post-deploy checks start after the deploy rather than on the push,
   so they don't gate the deploy they wait for. Muse reviews any workflow permission change.
4. Fix BUG-35.

No relinking, app-access change or recreated service unless step 2 shows it's needed and Aditya
approves. If the service ever has to be recreated, copy `DJANGO_SECRET_KEY`, `PUSH_VAPID_SECRET`
and `DATABASE_URL` over first. A deploy hook from Actions is the fallback only if the link can't be
fixed. "On Commit" only with branch protection requiring Tests + Browser.

**Consequences:** once fixed, every merge to `main` goes live after its checks pass, so reviews
before merge matter more. Rollback stays as documented (Render → Events → Rollback). No cost. No
new provider. Render settings and the GitHub app's access stay with Aditya.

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
