# Lines pages, reliability analytics and the planned-work calendar

## Pages

| URL | What it's for |
| --- | --- |
| `/lines/` | Live network dashboard: every line in its MTA colour, grouped by trunk, with filters (good service, delays, suspended, planned work, your lines), what's wrong right now, and reliability history with charts. |
| `/lines/<route>/` | One line: status and alerts, planned work for the next two weeks, both directions with the trains running now and the scheduled wait, next trains at any of its stations, how it runs (express/local patterns from the timetable, trains per hour by time of day), every stop (links to station pages, step-free and transfer markers, stations with upcoming work flagged), accessibility and elevator outages, reliability history. Save the line, turn on alerts, or open it on the map. |
| `/lines/planned/` | Planned service changes calendar: filter by dates, line, borough and kind of change; click a day to see what's on it. Filters live in the URL, so a view can be shared. |

Station-specific information (departure boards, exits, nearby stations) lives on the Stations pages, which another work stream owns.

## APIs

- `GET /api/lines/<route>/`: status, active alerts, planned work (14 days), elevator outages, stops with step-free flags, service patterns, live trains (or `null` when the feeds are down, never a fake zero), and a reliability summary.
- `GET /api/planned/?from=&to=&route=&borough=&kind=&planned_only=1`: calendar entries (one per alert time window) and per-day counts. Boroughs come from the stations each alert names (`ServiceAlert.stops`, migration 0007).
- `GET /api/reliability/?days=1|7|30|90&route=F&bucket=hour|day`: network and per-line statistics, a time series and, with `route`, that line's disruption list.

## How the statistics are made (and what they are not)

Every status refresh (at most once a minute; at least every 10 minutes thanks to the push cron) writes a snapshot of every line's status, at most every 5 minutes, kept for 90 days.

- **Share of checks with problems**: snapshots in which the line had delays or an unplanned service change, divided by all its snapshots.
- **Disruptions**: runs of consecutive problem snapshots. A gap of more than 30 minutes without snapshots ends a run, because we don't know what happened in between. Duration = first to last problem snapshot plus 5 minutes (a lower bound).
- **Observed wait**: each snapshot also stores, per line, the median gap between the trains the live feeds predict at the line's busiest platform in the next hour (from feeds already downloaded in the last 2 minutes; the snapshot never downloads anything itself). Half the gap is the average wait for someone who arrives at a random time.
- **Scheduled wait** (line page): 30 ÷ trains per hour, from the MTA timetable for that direction, day type and time band.

Nothing is shown until there is enough data: a period needs at least 12 snapshots, a chart point at least 3, an observed wait at least 12 samples. Before that the pages say how much has been collected since when. These are our own measurements of the MTA's status feed, not the MTA's official on-time performance, and the pages say so.

## Planned work in the trip planner

`/api/trip/` with a `depart` or `arrive_by` more than 30 minutes away plans with the alerts in effect at that time (`planned.statuses_at`) instead of right now, so a suspended line on Saturday is avoided for a Saturday trip. Every option gets `planned_work`: the alerts in effect on its lines while you would ride them.

## Express and local patterns

From the compiled MTA timetable: trains with the same stops form a pattern. A station counts as skipped by a pattern if it lies between two consecutive stops of that pattern and another regular pattern of the line stops there. That way a branch (the A to Far Rockaway vs Lefferts Blvd) isn't mistaken for an express skip. Patterns run by fewer than 3% of the line's trains in a direction (reroutes, one-offs) are left out.

## Limitations

- Strings for these pages are in English; the other five languages fall back to English until translated.
- Observed waits only start accumulating after this deploy, and only while someone (or the cron) keeps the server awake.
- Alert time windows come from the MTA; when an alert has no end, the calendar shows it as "until further notice" for up to 30 days.
