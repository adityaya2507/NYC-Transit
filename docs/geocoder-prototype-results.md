# Self-hosted geocoder prototype: results (IN-13, D-010 stage 2)

Run on GitHub Actions (free, `ubuntu-24.04`, 4 vCPU / 16 GB), workflow `geocode-bench.yml` on branch
`bench-geocode-1`, run [51274927616](https://github.com/adityaya2507/NYC-Transit/actions/runs/51274927616),
23 Dec 2026. Nothing in production changed: the app still uses NYC GeoSearch, public Photon and public
Nominatim. Accuracy judgement and provider terms are Muse's (MU-02, MU-03); this records the
infrastructure numbers and the raw suite scores.

**Data:** BBBike "NewYork" OpenStreetMap extract (ODbL; attribution as in `docs/licensing.md` for OSM).
**Software:** `mediagis/nominatim:4.5` (GPL-2.0), Photon 0.6.2 built from that database (Apache-2.0).

> **Which suite these scores are from.** The run above used the search suite as it was on 23 Dec: 157 cases,
> every one scored only by distance (top result within 1.5 km). The suite has since grown (519 cases on `main`,
> with chains, negative cases and optional per-case radii). The script now scores those too (chains by name,
> negatives by finding nothing inside NYC, per-case radius when given), but **the numbers below have not been
> re-run** and are not comparable with a run on the larger suite.
>
> **Photon was asked with the wrong box in that run (Codex review, 27 Dec).** The script sent Photon the Nominatim
> `viewbox` string as `bbox`, with south and north swapped (`-74.26,40.92,-73.68,40.49`); Photon reads min lon, min
> lat, max lon, max lat. Both Photon rows below (self-hosted 59%, public 53%) were measured with that inverted box
> and may understate Photon. Fixed: each server now gets the app's bounds in its own order, checked offline.
> Nominatim's rows are unaffected. Scores for cases with a point are **proximity only** (the name isn't checked),
> so they are not the app's search gate in `e2e/search_suite.py`.

## Cost to run

| | Nominatim (self-hosted) | Photon (self-hosted) |
|---|---|---|
| Import + start | 2,015 s (34 min) | 309 s (5 min, from the Nominatim database) |
| Disk | 5.6 GB (PostgreSQL) | 567 MB index |
| Memory while serving | 1.1 GiB | 314 MB (JVM RSS) |

Render's free web service has 512 MB of memory and no persistent disk, so **neither fits the current
free hosting**: Nominatim needs twice the memory and a 5.6 GB database; Photon's index would have to be
rebuilt (from a Nominatim import) on every deploy. Hosting either means a paid server (D-010 option D:
"same server as the D-008 walking router"), which is Aditya's decision.

## Search suite (157 cases in `e2e/search_cases.json`, top result within 1.5 km)

| Engine | Found | p50 ms | p95 ms | Errors |
|---|---|---|---|---|
| Nominatim (self-hosted) | 117/157 (75%) | 12 | 71 | 1 |
| Photon (self-hosted) | 93/157 (59%) | 15 | 64 | 1 |
| Nominatim (public) | 130/157 (83%) | 478 | 746 | 2 |
| Photon (public) | 83/157 (53%) | 640 | 748 | 63 |

| Kind | Nominatim self | Photon self | Nominatim public | Photon public |
|---|---|---|---|---|
| abbreviation | 5/5 | 2/5 | 5/5 | 0/5 |
| address | 20/20 | 17/20 | 19/20 | 19/20 |
| airport | 3/5 | 4/5 | 4/5 | 4/5 |
| attraction | 24/26 | 15/26 | 25/26 | 20/26 |
| coordinates | 2/2 | 0/2 | 2/2 | 0/2 |
| hospital | 6/8 | 3/8 | 7/8 | 0/8 |
| hotel | 4/5 | 3/5 | 5/5 | 0/5 |
| intersection | 1/5 | 4/5 | 1/5 | 4/5 |
| misspelling | 0/7 | 5/7 | 0/7 | 0/7 |
| name+place | 3/8 | 5/8 | 2/8 | 0/8 |
| park | 10/10 | 9/10 | 10/10 | 8/10 |
| partial | 2/4 | 2/4 | 4/4 | 0/4 |
| postal | 5/5 | 0/5 | 5/5 | 5/5 |
| restaurant | 3/9 | 0/9 | 6/9 | 0/9 |
| shop | 6/10 | 4/10 | 8/10 | 0/10 |
| station | 8/10 | 8/10 | 10/10 | 8/10 |
| university | 15/18 | 12/18 | 17/18 | 15/18 |

## What the numbers say (and don't)

- **Speed:** self-hosted answers in 12–15 ms at the median against 480–640 ms for the public servers, but
  that is on the same machine. From Render to a separate server, add the network round trip.
- **Accuracy:** self-hosted Nominatim found fewer places than public Nominatim (75% vs 83%), mostly
  restaurants, shops and partial names. A likely cause is that this import has no Wikipedia "importance"
  ranking data, which the public server uses to rank well-known places first; it was not added because it
  is a further multi-GB download. Unverified: Muse's call.
- **Public Photon's score is not reliable:** 63 of 157 requests failed (most likely rate limiting of a CI
  address). Each failure counts as a miss, so its 53% understates it. Self-hosted Photon was the only
  engine to handle misspellings (5/7) and did best on intersections and "name + place".
- One run only, one extract date. Re-run: push to any `bench-geocode-*` branch or run the workflow by hand.
- **Before any re-run (Muse review):** public servers are now asked only when the workflow's `public_engines`
  input is ticked, and then at most one request a second each (Photon was 4 a second in this run, which is
  probably why 63 requests failed). The checkout keeps no token; the BBBike extract and Photon jar sha256 are
  written to the run summary. Pinning actions, the Docker image digest and file checksums is left to MU-05.

## Recommendation

No switch. Keep the public providers (with Muse's policy fixes, MU-03) on the free plan. If Aditya
approves a server for D-008/D-010, the next measurement is Nominatim **with** the Wikipedia importance
data, and Photon on that server, both reached from Render, before any production change.
