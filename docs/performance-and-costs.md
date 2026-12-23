# Performance, start-up and running costs (December 2026)

## The Render health-check timeout

**What happened.** Render checks `/api/push/key/` (a tiny JSON answer, no database, no outside calls)
and restarts the server when it doesn't answer in time. On the free instance (a tenth of a CPU) the
server compiled the LIRR timetable at start-up in a background thread; that thread used the CPU and
Python's GIL so heavily that the health check timed out and Render restarted the server mid-build,
over and over. The LIRR file was then built offline and bundled (`data/lirr.json.gz`).

**What was still at risk.** The subway timetable is still downloaded and compiled after every
deploy or restart (Render's disk is wiped), in a thread of the web process, the same pattern.

**Change (10 Dec).** `timetable.build_lowered()` runs the download-and-compile in a **child process
at lower CPU priority** (`nice 10`) and reads the file it writes. The web process stays first in
line for the CPU, holds its GIL to itself, and the build's memory is returned when the child exits.
If the child can't be started it builds in-process as before; `TIMETABLE_BUILD_PROCESS=0` turns it
off. Tests: `myapp/test_performance.py` (the command is niced, its file is read, a failed build is
an error and not a hang, the child really starts Django with lowered priority).

**Cold start.** The free instance sleeps after 15 minutes without traffic. The push-alerts workflow's request to the
sleeping site took 34 s (median of 37 runs, 7–22 Dec; a workflow-request duration, not a browser load; Render says "about one minute"). *Correction (22 Dec):* this doc used to
say the 10-minute push-alerts job keeps the instance awake. It doesn't: GitHub ran that schedule
about every 6 hours (BUG-35), so the site is asleep on most visits. After each wake the timetable is
built again, because the free instance loses its files (BUG-36). The service worker shows the saved
app after 8 s to returning visitors. Options and a proposal: `docs/cold-starts.md`, D-009.

## Controlled load test

`e2e/load_test.py` loads **only our own server** (it refuses other hosts; against our own
deployment it caps concurrency at 5). Endpoints that make our server call a third party (search,
walking routes, live arrivals) are excluded. Run 10 Dec on a 2-CPU cloud container,
gunicorn as on Render (1 worker, 8 threads), 40 requests per row:

| Endpoint | 1 at a time p50 / p95 | 20 at once p50 / p95 | Throughput |
|---|---|---|---|
| Health check `/api/push/key/` | 1 / 2 ms | 22 / 32 ms | ~600–900 /s |
| Home page, planner page | 1–2 / 2 ms | 22 / 33 ms | ~650–750 /s |
| `/api/map/` | 5 / 8 ms | 84 / 110 ms | ~200 /s |
| `/api/stations/` | 1 / 2 ms | 23 / 34 ms | ~650 /s |
| Trip, station to station (typical-times engine) | 9 / 14 ms | 176 / 205 ms | ~100 /s |
| Trip, address to address (typical-times engine) | 18 / 27 ms | 384 / 450 ms | ~45 /s |

No errors at any level. Server memory after the run: ~105 MB.

The timetable planner (the one used in production) is heavier: over the 13 routing-matrix trips
(both airports, all boroughs, buses included) it took **median 0.19 s, p95 0.41 s, max 0.57 s of
CPU** per trip on this machine. Render's free instance has 0.1 CPU, so one trip there can take
2–5 s and trips queue behind each other: that is why the planner stops optional comparison searches
after 4 s. On a 1-CPU instance the same trip takes ~0.2–0.5 s.

**Takeaways:** pages and static data are cheap; trip planning is the cost driver (about 0.2–0.4
CPU-seconds per trip on the timed engine); `/api/trains/` (every 20 s per open map) is the
bandwidth driver.

## Estimated monthly costs

Assumptions per daily active user (DAU): 3 trip plans, 5 page views, the map open ~5 minutes
(about 15 train-position refreshes), about **3 MB** of transfer a day after the service worker has
cached the app. Peak hour = 15% of a day's use. Prices read 10 Dec 2026 from render.com/pricing and
neon.com/pricing; check before buying anything. **Nothing has been upgraded or bought.**

| | 100 DAU | 1,000 DAU | 10,000 DAU |
|---|---|---|---|
| Trips a day / at peak | 300 / ~45 an hour | 3,000 / ~450 an hour | 30,000 / ~4,500 an hour (1.25 a second) |
| Transfer a month | ~9 GB | ~90 GB | ~900 GB |
| Web server (Render) | Free works but sleeps and is slow; **$7** (0.5 CPU, 512 MB) to stop sleeping | **$25** (1 CPU, 2 GB) | **$85** (2 CPU, 4 GB), or 2 × $25 behind Render's balancer |
| Render workspace + bandwidth | Hobby $0; 5 GB included, then $0.15/GB: **~$1** | Hobby: 85 GB over: **~$13** | Pro workspace $25 incl. 25 GB, 875 GB over: **~$156** (a free CDN such as Cloudflare in front, plus smaller train payloads, would cut most of this) |
| Database (Neon) | Free (100 CU-hours, 1 GB): **$0**, may need Launch if the database is awake all day: up to ~$19 | Launch, pay as you go ($0.106/CU-hour, $0.35/GB-month): **~$15–25** | Launch: **~$30–60** |
| Walking routes | FOSSGIS public router: $0 | over "light use": own OSRM/Valhalla server: **~$10–20** | **~$20–40** |
| Map tiles | OSM tile server: $0 (light use) | switch to OpenFreeMap (free, no key) or self-hosted PMTiles: **$0–5** | **$0–20** |
| Address search | GeoSearch (NYC) + Photon in the browser + Nominatim on Enter: $0 | $0 (watch Nominatim's 1 request/s) | own Photon/Nominatim for NY: **~$40–80**, or a paid geocoder (needs your approval) |
| MTA feeds, Bus Time | free (Bus Time key needs a free sign-up) | free | free |
| **Total (rough)** | **$0–27** (≈ $8 recommended) | **≈ $65–90** | **≈ $250–450** |

## What to do first if traffic grows (in order)

1. Paid instance ($7, then $25): no sleeping, trips in well under a second.
2. Put a free CDN in front for static files and `/api/map/`; send train positions only for the view
   (already done with `bbox`) and less often when the map isn't moving.
3. Move walking routes and tiles off the shared public services before they'd count as heavy use.
4. Keep the timetable build in the niced child; with more than one worker, give it a persistent
   `TIMETABLE_PATH` disk (a paid Render add-on) so restarts don't re-download it.
