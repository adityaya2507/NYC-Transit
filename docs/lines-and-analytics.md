# Line dashboards, reliability analytics, comparisons and the planned-work calendar

## Pages

| URL | What it's for |
| --- | --- |
| `/lines/` | Live network dashboard: every line in its MTA colour, grouped by trunk, with filters, what's wrong right now and reliability history. |
| `/lines/<route>/` | One line as a live dashboard (below). |
| `/lines/compare/?lines=J,A,F` | Up to six lines side by side: official MTA figures, this site's observations, scheduled frequency now, step-free stations, planned work. Best and worst per metric are marked. |
| `/lines/planned/` | Planned service changes calendar: filter by dates, line, borough and kind of change. Filters live in the URL. |

### A line page (`/lines/J/`)

- **Header** in the line's MTA colour: bullet, trunk name, terminals, boroughs, number of stations, status (and the sister line's, e.g. the Z on the J page), save, alerts, map and planner links. Six live numbers: trains running each way, scheduled frequency now, the current gap between trains (median at the busiest platform), the share of trains running within 5 minutes of the timetable, active alerts, and the MTA's official "journeys on time" for the last 12 months. Each shows "–" with a reason when there isn't enough data.
- **Service right now**: alerts (with a button that highlights the stations they name on the diagram) and planned work for two weeks.
- **Next trains**: pick a station and direction. Live predictions are matched to the timetable and labelled on time / N min late / early, with the scheduled time; after the last live prediction come timetable-only trains labelled *Scheduled*. Shows how old the live data is and refreshes every 30 s. Without live data it falls back to the timetable and says so.
- **Live route**: a vertical schematic, north at the top. Branches get their own lane (the A to Lefferts Blvd / Rockaway Park, the 5 to Nereid Av). Each service pattern from the timetable is a column (local, express, skip-stop) with a dot where it stops and a line where it runs through; pick a day and time of day (or *Now*) to see which patterns run and which stations have no service then. Transfers link to the other line's page, station names to the station page, accessible stations are marked, stations named in current alerts are red, those with planned work in the next 24 hours are flagged. Trains move along the diagram (estimated from each train's last and next stop and times; positions update every 20 s and animate every second). Tap a train for its destination, direction, position, time to the next stop, how far behind or ahead of the timetable it is, and its remaining stops with times (tap one to open that station's departures).
- **How it runs**: trains per hour by pattern, day type and time band.
- **Analytics** (loaded when scrolled to; 24 h / 7 / 30 / 90 days): our observations (share of time with problems vs all lines, disruptions and their length, observed wait, trains 5+ min late), a weekday × hour heatmap, rush / off-peak / weekend comparison, a disruption timeline, trends, the MTA's official monthly figures for 2 years, and where the line ranks among all lines.
- **Accessibility**: step-free share, partly accessible stations, elevator outages, the list of step-free stations.

The J and Z are shown together (`lines.SISTERS`): one diagram, both lines' patterns and trains.

## APIs

- `GET /api/lines/<route>/`: everything for the page (status, alerts with their stations, planned work, elevators, `diagram` with rows / lanes / branches / service columns, patterns, trains, `live` numbers, a reliability summary, official 12-month figures). Refreshed every 5 minutes.
- `GET /api/lines/<route>/live/`: only what moves (status, alerts, trains, feed ages, live numbers), polled every 20 s.
- `GET /api/lines/<route>/board/?station=ID`: departure board for one station.
- `GET /api/lines/<route>/analytics/?days=1|7|30|90`: heatmap, segments, timeline, series, episodes and official monthly figures.
- `GET /api/lines/compare/?routes=A,J&days=30`: comparison figures for the given (or all) lines.
- `GET /api/planned/?...` and `GET /api/reliability/?...`: as before.

## Data collection

Every status refresh (at most once a minute; at least every 10 minutes thanks to the push cron) writes a snapshot of every line's status, at most every 5 minutes, kept for 90 days. Right after, a background thread reads the eight subway feeds once and adds to that snapshot, for every line:

- `_headway`: median gap between predicted trains at its busiest platform (observed wait = half of it),
- `_trains`: trains the feed is tracking,
- `_delay`: median seconds behind schedule, the share 5+ minutes behind, and how many trains were matched.

The request that triggered the snapshot never waits for this.

### Matching live trains to the timetable (`schedule.py`)

MTA trip ids start with the trip's scheduled start time in hundredths of a minute (`136700_J..N40R` = 22:47) and carry a service date. A live train matches a timetable trip when route, direction and start time agree and the pattern stops at the station in question; then delay = predicted − scheduled time there. No match (trains added on the day, reroutes, an out-of-date timetable) is reported as unknown, and a "match" implying more than 90 minutes of delay is thrown away as the wrong trip.

### Official figures (`official.py`)

From data.ny.gov, no key needed: [Customer Journey-Focused Metrics](https://data.ny.gov/d/r7qk-6tcy) (journeys within 5 minutes of schedule, additional platform and train time, peak / off-peak) and [Wait Assessment](https://data.ny.gov/d/s666-h6b7) (weekday / weekend, peak / off-peak), last 25 months. Downloaded in the background at most every 12 hours, kept in memory and in a temp file. The MTA reports the J and Z together (JZ in one dataset, J in the other), names the shuttles "S 42nd", "S Rock", "S Fkln", and doesn't cover the Staten Island Railway; network averages are weighted by passengers (journey metrics) or scheduled timepoints (wait assessment).

## How the statistics are made (and what they are not)

- **Share of time with problems**: snapshots in which the line had delays or an unplanned service change, divided by all its snapshots.
- **Disruptions**: runs of consecutive problem snapshots. A gap of more than 30 minutes ends a run. Duration = first to last problem snapshot plus 5 minutes (a lower bound).
- **Heatmap**: the same share per weekday and hour (New York time). A cell needs 3 snapshots, otherwise it's hatched.
- **Rush / off-peak / weekend**: the MTA's peak (6–10 AM, 4–8 PM on weekdays). A group needs 12 snapshots.
- **Scheduled wait / frequency**: from the MTA timetable for that direction, day type and time band.

Nothing is shown until there is enough data: a period needs 12 snapshots, a chart point 3, an observed wait 12 samples. Our measurements are not the MTA's official on-time performance; the official figures are shown separately and labelled as such.

## The route diagram (`lines.diagram`)

1. The longest track pattern of the line (or its sister) is the trunk, drawn north to south.
2. Every stretch another track pattern runs that the trunk doesn't becomes a branch in the next free lane, inserted next to where it leaves / rejoins the trunk; either end may be open (a terminal).
3. Stations that only some timetable patterns stop at, between two stations that are next to each other on the diagram, are filled in (e.g. local stops the 4 makes at night).
4. Timetable patterns become columns, merged when they serve the same stations. A column is express where another column stops between two stations it serves; skip-stop when it and its sister line each skip stations the other serves. Up to six columns; patterns run by fewer than 3% of trains are left out.

Cached per line, day and timetable build.

## Planned work in the trip planner

`/api/trip/` with a `depart` or `arrive_by` more than 30 minutes away plans with the alerts in effect at that time. Beyond 2 hours only planned work is assumed to still apply, not today's delays. Every option gets `planned_work`.

## Limitations

- Train positions are estimates: the feed gives each train's next stop and times, not GPS.
- Our own observations only cover the time since collection started, and only while the server is awake (the push cron wakes it every 10 minutes). Delay matching started with this version.
- Timetable patterns come from the MTA's supplemented GTFS, which includes the coming week's planned work, so a temporary reroute can show up as a pattern ("Also runs via …").
- Official figures lag by one to two months.
