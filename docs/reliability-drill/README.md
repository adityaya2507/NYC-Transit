# Readiness, outage and replay scripts (Account 2, 29 Dec 2026)

Local only, $0, and nothing goes to production. The replay and bus scripts block sockets. `drill.py` runs the app as it is, so the app may try its own outbound feed calls (the MTA): run it without network, or expect those to fail. Results go to `$DRILL_RESULTS` (default `drill-results.json`).

| Script | What it does | How to run |
|---|---|---|
| `drill.py` | Starts gunicorn the way Render does (`--workers 1 --threads 8 --timeout 60`), for N cycles. Measures the first answer, `/api/health/`, 8 health calls at once, `/plan/`, and when the buses are ready. Mode `alt` alternates a working database with an outage; `down` is outages only | `python docs/reliability-drill/drill.py <repo> 20 alt` |
| `silent.py` | A "database" on 127.0.0.1:5433 that accepts connections and never answers (BUG-94). With `drill.py`, set the outage `DATABASE_URL` to this port | `python docs/reliability-drill/silent.py &` |
| `replay_c09_c12_c14.py` | Gemini's C09 (JFK T4 → Penn), C12 (Jersey City → WTC) and C14 (Governors Island → Times Sq), through both planners, on the 2017 test timetable | from a checkout: `python -I docs/reliability-drill/replay_c09_c12_c14.py` |
| `bus_stand_in_boroughs.py` | Which stand-in day the bundled bus schedule uses after 2 Jan 2027, `coverage()`, and whether bus trips in the 5 boroughs are flagged `bus_schedule_outdated` | `python -I docs/reliability-drill/bus_stand_in_boroughs.py` |

Results (29 Dec): #3 8178304881 (drill), 8174564615 (replay on `6651878` and `8e31483`), 8178064156 (bus stand-ins).
