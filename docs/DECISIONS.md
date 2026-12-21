# Decisions

Architectural and product decisions, newest first. Anything that costs money, adds a provider or
account, changes the data sources, or changes how production runs is `proposed` until Aditya
approves it. Format: context → options → decision → consequences.

## D-006 · 2026-12-21 · Render auto-deploy from `main` (CL-08) · proposed (needs Aditya)

**Context:** Render never deploys by itself (BUG-07), so every release waits for someone with
the Render dashboard. The code can't fix this; the cause is in Render's service settings or the
Render GitHub app's access to this fork (`docs/deploy-and-rollback.md` § Auto-deploy).

**Options:** (a) link the service to `adityaya2507/NYC-Transit` through the Render GitHub app,
branch `main`, Auto-Deploy **On Commit**; (b) the same with **After CI Checks Pass**; (c) a deploy
hook called from GitHub Actions after the tests (needs a repository secret and a workflow change);
(d) keep Manual Deploy.

**Proposal:** (a). `main` only moves to commits that already passed both workflows on their
branch, so (b) adds little. (b) could also be held back by a scheduled `Push alerts` failure on the
newest commit (BUG-21). (c) only if (a) can't be done. If (a) means recreating the service from
the Blueprint, copy `DJANGO_SECRET_KEY`, `PUSH_VAPID_SECRET` and `DATABASE_URL` over first.

**Consequences:** every merge to `main` goes live within minutes, so reviews before merge matter
more. Rollback stays as documented (Render → Events → Rollback). No cost. No new provider.
D-005 is on the CL-12 branch (PR #2); renumber on merge if needed.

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
