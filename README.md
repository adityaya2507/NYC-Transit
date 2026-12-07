# NYC Transit Hub

A Django app for live NYC subway service information. Riders get a status board grouped by trunk line, a live subway map with real track shapes, a trip planner with live departures, a page for every station with its next trains, and push alerts for their saved lines. They can sign in with Google, save lines and stations, read current/upcoming alerts, and check published station accessibility alongside elevator/escalator outage reports. Works in English, Spanish, Chinese, Bengali, Haitian Creole and Russian, and installs on a phone's home screen.

**Live:** https://nyc-transit-hub-bwtw.onrender.com

| Trip planner | Step by step | On a phone |
| --- | --- | --- |
| ![Trip options from Clark St to 191 St, with live departures](docs/screenshots/trip.png) | ![Board the 2 or 3, exit at 96 St, every stop with minutes](docs/screenshots/trip-steps.png) | ![The steps on an iPhone](docs/screenshots/trip-phone.png) |

| Every stop on a line | Next trains at a station | Your commute |
| --- | --- | --- |
| ![The A line's stops and branches](docs/screenshots/line-stops.png) | ![Next trains each way at Times Sq](docs/screenshots/station-arrivals.png) | ![Commute card on the Status page](docs/screenshots/commute.png) |

<sub>Screenshots use sample service data.</sub>

## Pages

- **Status** (`/lines/`): one-sentence summary, counts at a glance, what's wrong right now, and every line grouped by trunk.
- **Map** (`/map/`): every line on its real track, side by side where lines share tracks, glowing red or amber where there's a problem; stations colored by their worst line. Tap a line to see every stop it makes (with branches), highlight step-free stations, or find the stations nearest you.
- **Directions** (on the map, or `/map/?from=<id>&to=<id>`): up to four labelled ways (fastest, fewest transfers, least walking, avoids delays) between stations, addresses, landmarks or your location; avoid lines, step-free trips, leave now / depart at / arrive by, which exit to take and how to change trains, each with total time, live "departs in" times, arrival time, fare, transfers and a warning badge on lines with problems. Open one for the steps: which train to board and toward where, where to get off, every stop on the way with minutes, and where to transfer. Pick a line to prefer, and save a trip as your commute to see it on the Status page.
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

Open [Line Status](http://localhost:8000/lines/) or [Station Status](http://localhost:8000/stations/). Use **localhost** for Google sign-in: Firebase authorizes it separately from `127.0.0.1`. The repository includes Firebase web configuration; see [Firebase setup](docs/task-6-setup.md) if sign-in reports an unauthorized hostname.

The app uses SQLite locally. The bundled catalog contains 493 stations and does not need to be downloaded at startup. Live service/equipment data is fetched from the MTA and retains available cached data when requests fail. Saved favorites require Google sign-in; public information does not.

## Verify

```sh
python manage.py test myapp
python manage.py check
python manage.py makemigrations --check --dry-run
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
- Track shapes, stop order and travel times come from the MTA's GTFS schedule, bundled as `myapp/data/transit.json`. To refresh it, download `gtfs_subway.zip` from the MTA, unzip it, and run `python manage.py build_transit_data --gtfs-dir <folder>`. Trip times are scheduled times, not live; "departs in" and the station boards are live (`myapp/arrivals.py`, cached 30 seconds). Lines without schedule data fall back to station-to-station shapes (`build_map_data`). Map tiles come from OpenStreetMap (free, no key).

## Documentation

- [Architecture](docs/architecture.md): data pipeline, routing algorithm, live data, caching, security.
- [Audit and roadmap](docs/roadmap.md): what works, known gaps, what comes next.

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
