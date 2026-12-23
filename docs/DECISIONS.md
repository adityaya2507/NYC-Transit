# Decisions

Architectural and product decisions, newest first. Anything that costs money, adds a provider or
account, changes the data sources, or changes how production runs is `proposed` until Aditya
approves it. Format: context → options → decision → consequences.

## D-012 · 2026-12-23 · Metro-North GTFS as a data source (CL-09) · proposed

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

**Consequences:** Muse recommends yes (PR #15 review). Stage 2 (planner, fares) waits for this
decision. No cost, key or account involved.

## D-010 · 2026-12-22 · Geocoding: self-hosted Nominatim + Photon on a NYC extract, staged · proposed (needs Aditya)

**Context.** Full search (Enter) and ZIP lookups go to the public Nominatim server, one request a
second for the whole app; suggestions go to the public Photon server. Both are donated, with no SLA
(BUG-08, BUG-09 are Muse's policy checks). NYC GeoSearch stays in every option. Full comparison:
`docs/geocoding-evaluation.md` (CL-05; infrastructure by Claude, accuracy and terms by Muse).

**Options.** A: stay. B: self-hosted Photon only. C: self-hosted Nominatim only. D: self-hosted
Nominatim with Photon built from it. E: self-hosted Pelias (8 GB minimum, six services, new parser).

**Proposal.** D, in stages: (1) keep A while Muse fixes the policy issues (MU-03); (2) measure a
NYC-extract build (import time, disk, memory, latency) at no cost, with Muse comparing the search
suite against production; (3) host it on the same server as the D-008 walking router (one Hetzner
CX33, 8 GB, €8.49/month + €0.50 IPv4, or a Render private service), **needs Aditya's approval under
D-002**, with the public servers as fallback.

**Consequences.** Removes the 1 request/s ceiling on Enter searches and takes the donated servers
out of the normal path. Does **not** add businesses missing from OpenStreetMap (BUG-02). The stage 3
code change is in `geocode.py`, Muse's file: Muse makes it or agrees in HANDOFF. One more weekly
rebuild to run (Claude's, together with Valhalla's).

**Muse review (PR #14, 2026-12-23; a review comment, not a formal approval).** Muse approves the
infrastructure evaluation; stage 2 ($0) may go ahead,
stage 3 stays deferred. Conditions for stage 3: the browser's direct Photon calls are removed or
proxied; the public fallback is bounded, logged and within its terms; the self-hosted geocoder is
never an open, unauthenticated public endpoint (we own patching, TLS, auth and rate limits); the
licences (ODbL, Geofabrik, Photon dump terms, GPL/Apache, and Pelias sources if ever used) are
recorded under MU-03/MU-09 first.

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
