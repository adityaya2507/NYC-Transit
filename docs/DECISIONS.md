# Decisions

Architectural and product decisions, newest first. Anything that costs money, adds a provider or
account, changes the data sources, or changes how production runs is `proposed` until Aditya
approves it. Format: context → options → decision → consequences.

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
