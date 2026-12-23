# Decisions

Architectural and product decisions, newest first. Anything that costs money, adds a provider or
account, changes the data sources, or changes how production runs is `proposed` until Aditya
approves it. Format: context → options → decision → consequences.

## D-008 · 2026-12-21 · Walking routes: self-hosted Valhalla on a NYC extract, staged · proposed (needs Aditya)

**Context.** Street walks come from the FOSSGIS public OSRM foot server: 1 request/s for the whole
app, "no heavy usage", no SLA (BUG-11). Its foot profile walks over stairs, so step-free trips
can send riders up steps (BUG-32), and the planner ranks trips on straight-line walk estimates
that don't match the routed walks (part of BUG-24). Full comparison: `docs/walking-router-evaluation.md` (CL-04).

**Options.** A: stay. B: FOSSGIS public Valhalla. C: openrouteservice hosted (key, quota).
D: self-hosted Valhalla. E: self-hosted OSRM foot. F: self-hosted GraphHopper.

**Proposal.** D, in stages: (1) keep A; B with `type: wheelchair` for limited evaluation and
failover only, not as a production dependency unless FOSSGIS confirms in writing (Muse, MU-03:
routing is a substantial part of this app); (2) measure a NYC-extract Valhalla build (memory, disk, golden
walks) at no cost; (3) host it (small VPS ~€6–9/month or Render Standard $25/month, **needs
Aditya's approval under D-002**) with FOSSGIS OSRM and the estimate as fallbacks; (4) use its
matrix for planner walk times, behind a flag.

**Consequences.** One more service to run and rebuild weekly (Claude's). No change for visitors
until stage 3, then routes that avoid stairs on step-free trips and fewer estimates. Rejecting D
leaves A in place with the risks written down. Wheelchair costing doesn't guarantee step-free
routes, so the BUG-32 warning stays until golden walks (MU-11) prove otherwise. A self-hosted
router must not be an open proxy, and any router goes into the privacy inventory (it receives
GPS-derived points). Stage 3 is deferred while spending stays at $0.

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
