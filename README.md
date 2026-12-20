# NYC Transit Hub

A Django app for getting around New York by subway. The home page is a hub: say where you're going (it leaves from your location), see how the subway is running, the next trains at stations near you, your commute and any disruptions. Riders get a trip planner that routes over the MTA's real timetable with live trains, a live map with estimated train positions, a journey mode that follows a trip as a step-by-step timeline, a status board grouped by trunk line with reliability history, a page for every line, a planned-work calendar, a page for every station with its next trains, and push alerts for their saved lines. They can sign in with Google, save lines and stations, read current/upcoming alerts, and check published station accessibility alongside elevator/escalator outage reports. Works in English, Spanish, Chinese, Bengali, Haitian Creole and Russian, and installs on a phone's home screen.

**Live:** https://nyc-transit-hub-bwtw.onrender.com

| Home | Plan on a phone | Home, dark mode |
| --- | --- | --- |
| ![The home hub: Where to?, live network meter, disruptions, stations near you](docs/screenshots/hub-home.jpg) | ![Times Sq to Atlantic Av with a live train, on an iPhone-sized screen](docs/screenshots/hub-plan-phone.jpg) | ![The home page in dark mode on a phone](docs/screenshots/hub-home-phone-dark.jpg) |

| Service status | A station | Profile |
| --- | --- | --- |
| ![Every line by trunk, with what's wrong right now](docs/screenshots/hub-status.jpg) | ![Times Sq-42 St: next trains, elevators, exits](docs/screenshots/hub-station.jpg) | ![Saved places, commute, history and preferences](docs/screenshots/hub-profile-phone.jpg) |

| A line | Planned work | |
| --- | --- | --- |
| ![A line page: status, planned work, directions, every stop](docs/screenshots/line-page.jpg) | ![The planned-work calendar](docs/screenshots/planned-calendar.jpg) | |

Before and after the December 2026 redesign: ![The old status page next to the new home hub](docs/screenshots/before-after-home.jpg)

<sub>Screenshots from the browser tests on 7 December 2026, with live MTA data.</sub>

## Pages

- **Home** (`/`): "Where to?" from your location (or anywhere), shortcuts to Home/Work and saved places, a live meter of how the network is running, disruptions, stations near you with live departures, your commute, your saved stations, recent trips, and a guide for visitors.
- **Plan** (`/plan/`): the journey planner on its own page, with your places and recent trips one tap away.
- **Profile** (`/profile/`): saved places, commute, lines you ride most, saved stations, trip history, alerts and step-free preferences, and clearing your data. Places and history stay on your device; saved lines, stations and alerts go to your account when you sign in.

- **Status** (`/lines/`): a live network board. Every line in its MTA colour, grouped by trunk, with filters (good service, delays, suspended, planned work, your lines), what's wrong right now, and reliability history with charts (day, week, month, 90 days) built from the site's own record of the MTA's feed. Until there's enough data it says so instead of showing numbers.
- **Line pages** (`/lines/<line>/`, e.g. `/lines/J/`): a live dashboard in the line's colour. Real numbers up top (trains running, frequency, current gap, share running on time vs the timetable, alerts, the MTA's official on-time figure); a schematic of every station with branches, express / local / skip-stop patterns by time of day and the trains moving along it (tap one to follow it); a departure board that marks each train live or scheduled and on time or late; and analytics: heatmap, disruption timeline, rush vs off-peak vs weekend, trends and two years of official MTA figures.
- **Compare lines** (`/lines/compare/`): up to six lines side by side on reliability, waits, frequency, accessibility and planned work.
- **Planned work** (`/lines/planned/`): the MTA's planned service changes on a calendar, filtered by dates, line, borough and kind of change. Trips planned for a later time use the changes in effect then, and each option lists them.
- **Explore** (`/map/`): every line on its real track, side by side where lines share tracks, glowing red or amber where there's a problem; stations colored by their worst line. Tap a line to see every stop it makes (with branches), highlight step-free stations, or find the stations nearest you. Tick **Show trains** to see every train's estimated position, moving along the track and refreshed every 20 seconds; tap one for its next stops. Tap a station for its next trains each way with live countdowns.
- **Directions** (on the map, or `/map/?from=<id>&to=<id>`): up to four labelled ways (fastest, fewest transfers, least walking, avoids delays) between stations, addresses, landmarks or your location; avoid lines, step-free trips, leave now / depart at / arrive by, which exit to take and how to change trains, each with when you leave and arrive (from the real timetable, with live times where the MTA is tracking the train), fare, transfers and a warning badge on lines with problems. Open one for the steps: which train to board and toward where, where to get off, every stop on the way with minutes, and where to transfer. Pick a line to prefer, and save a trip as your commute to see it on the home page. Press **Start journey** on an option to follow it step by step (optionally with your location, which stays on your device); if a line you still have to ride gets a problem, it offers another way from where you are.
- **Stations** (`/stations/`) and **station pages** (`/station/<id>/`): each station's lines and how they're running, the next trains each way (live from the MTA), elevators and escalators, alerts, directions to and from it, and nearby stations (plus the closest step-free one).
- **Alerts**: press *Get alerts* under *Your lines* to get a phone/desktop notification when a saved line changes, even with the site closed. When one line gets worse, the notification also says why, in the MTA's words. On iPhone, add the site to the Home Screen first.

## Run locally

Use Python 3.12 or newer. From this repository directory:

```sh
python3.12 -m venv venv
source venv/bin/activate
python -m pip install -r requirements-test.txt
python manage.py migrate
python manage.py runserver
```

Open [Line Status](http://localhost:8000/lines/), a [line page](http://localhost:8000/lines/A/), [planned work](http://localhost:8000/lines/planned/) or [Stations](http://localhost:8000/stations/). Use **localhost** for Google sign-in: Firebase authorizes it separately from `127.0.0.1`. The repository includes Firebase web configuration; see [Firebase setup](docs/task-6-setup.md) if sign-in reports an unauthorized hostname.

The app uses SQLite locally. The bundled catalog contains 493 stations and does not need to be downloaded at startup. Live service/equipment data is fetched from the MTA and retains available cached data when requests fail. Saved favorites require Google sign-in; public information does not.

## Verify

```sh
python manage.py test myapp
python manage.py check
python manage.py makemigrations --check --dry-run
```

After a deploy, `curl https://nyc-transit-hub-bwtw.onrender.com/api/health/` should show `"timetable": {"ready": true, ...}` within a minute or two.

Real-browser tests (Chromium, WebKit, Firefox; phone, tablet and desktop; light and dark; offline, slow 3G and large text; axe accessibility scans) run in CI on every branch push (`.github/workflows/browser.yml`). To run them yourself against any site:

```sh
pip install playwright && python -m playwright install chromium webkit firefox
npm install --prefix /tmp/axe axe-core
python e2e/run.py --base http://127.0.0.1:8000 --out e2e-out/local --strict
```

For frontend tests, use Node.js 20 or newer:

```sh
npm ci
npm test
```

Node dependencies are test-only. There is no production frontend build step. The application serves native JavaScript modules and bundled SVG icons through Django static files.

## Features and limitations

- Search stations by name and filter by served line; similarly named stations have distinct IDs.
- Save lines/stations per account, with a combined limit of 50 favorites.
- Preview two current/upcoming alerts and expand the rest; expand descriptions for travel alternatives.
- Read plain-language step-free-access information and any supplied directional restrictions or equipment locations.
- Station alerts apply to its served lines, not necessarily the specific station. No matching outage report does not guarantee working equipment or step-free access.
- Saved-line alerts use Web Push (`myapp/push.py`, `sw.js`). The server derives its push keys from `PUSH_VAPID_SECRET`; without it, alerts fall back to working only while the page is open. A GitHub Actions schedule (`push-alerts.yml`) asks the site to check every 10 minutes.
- Track shapes, stop order and typical travel times come from the MTA's GTFS schedule, bundled as `myapp/data/transit.json`. To refresh it, download `gtfs_subway.zip` from the MTA, unzip it, and run `python manage.py build_transit_data --gtfs-dir <folder>`.
- Trip times come from the full MTA timetable (`myapp/timetable.py`), downloaded and compiled in the background at start-up and refreshed when it's more than 2 days old. Routing is RAPTOR (`router.py`, `planner.py`); live GTFS-realtime trains replace scheduled ones, so delays count. Until the timetable has loaded (about a minute after a restart), or for LIRR trips, the planner uses typical travel times and says so. Check with `/api/health/` (`"timetable": {"ready": true}`).
- Train positions (`myapp/trains.py`, `/api/trains/`) are estimates: the subway feeds report each train's next stop and times, not GPS. Station boards, arrivals and positions share one feed cache (30 seconds, `myapp/arrivals.py`). Lines without schedule data fall back to station-to-station shapes (`build_map_data`). Map tiles come from OpenStreetMap (free, no key).

## Documentation

- [Architecture](docs/architecture.md): data pipeline, routing algorithm, live data, caching, security.
- [AGENTS.md](AGENTS.md): how Aditya, ChatGPT, Claude and Muse work on this repo (tasks in [docs/TASKS.md](docs/TASKS.md), handoff notes in [docs/HANDOFF.md](docs/HANDOFF.md)).
- [Audit and roadmap](docs/ROADMAP.md): what works, known gaps, what comes next.
- [Design system](docs/design-system.md): brand, colour and type tokens, icons, components, live vs estimated.
- [Quality audit, December 2026](docs/audit-2026-12.md): performance, accessibility, security and browser test results.
- [Moving the database to Neon](docs/neon-migration.md): the one-time copy (migration 0005) and how to roll back.
- [Line dashboards and analytics](docs/lines-and-analytics.md): route diagram, schedule matching, data collection, official MTA figures.
- [Security, privacy and performance](docs/security-and-performance.md): December review, rate limits, your-data export / delete, before / after timings.

- [Firebase setup and APIs](docs/task-6-setup.md)
- [Station catalog, favorites API and migration](docs/task-6-stations.md)
- [Frontend components, icons and responsive layout](docs/frontend-components.md)
- [CI checks, merge protection and AWS deployment](docs/ci-and-deployment.md)

## Hosting on Render (free)

`render.yaml` sets up the website and generated secrets. The database is a free [Neon](https://neon.tech) Postgres (Render's free database expires after 30 days; Neon's doesn't). In Render choose **New → Blueprint**, pick this repository, paste the Neon connection string when it asks for `DATABASE_URL`, and press **Deploy Blueprint**. Then:

1. Add the Render address (e.g. `nyc-transit-hub.onrender.com`) in Firebase → Authentication → Settings → **Authorized domains**, so Google sign-in works there.
2. In GitHub → Settings → Secrets and variables → Actions → **Variables**, add `SITE_URL` = the full Render address, so push alerts go out even when nobody has the site open.


## Deployment (team repository)

Every branch push and PR into `main` runs GitHub Actions tests. Pushes to `main` deploy to AWS Elastic Beanstalk only after the Tests job passes. To block merges as well, a repository administrator must make **Tests** a required check for `main`; see the CI guide. Its container commands apply migrations and collect static files. Include migration `0003`, the bundled station JSON, and the licensed Lucide SVGs in the deployment. No npm installation or station catalog refresh is required on the server. AWS credentials belong in the deployment's GitHub secrets; Firebase authorized domains must include the deployed hostname.
