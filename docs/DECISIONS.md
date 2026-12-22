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

**Proposal.** D, in stages: (1) keep A; step-free walks from B with `type: wheelchair` only if
Muse confirms the terms (MU-03); (2) measure a NYC-extract Valhalla build (memory, disk, golden
walks) at no cost; (3) host it (small VPS ~€6–9/month or Render Standard $25/month, **needs
Aditya's approval under D-002**) with FOSSGIS OSRM and the estimate as fallbacks; (4) use its
matrix for planner walk times, behind a flag.

**Consequences.** One more service to run and rebuild weekly (Claude's). No change for visitors
until stage 3, then routes that avoid stairs on step-free trips and fewer estimates. Rejecting D
leaves A in place with the risks written down; stage 1 can still go ahead on its own.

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
