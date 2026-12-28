# QA3-02: journeys against an independent route-finder

Two offline checks of the timed planner, written by Account 3 (QA). Run them from the repository root:

    python docs/qa3-comparison/compare.py out.csv    # about 4 minutes
    python docs/qa3-comparison/next_door.py 20       # about 8 minutes

## What the reference is

`compare.py` holds a second route-finder (a connection scan) that finds the earliest possible arrival. It uses the same
inputs as the planner: the trains, the walking links, the change times and the Staten Island Ferry's published pattern.
It shares none of the planner's search code. So it can catch a trip that's impossible or needlessly slow. It **can't**
catch a wrong timetable, walk, change time or fare, because both sides would share the mistake.

## Result on `main` `1cba071`

500 journeys: 20 for each pair of boroughs, at Wed 08:15, 13:00 and 23:40, Sat 17:45 and Sun 02:30. 2017 test
timetable, buses left out, seed 20261228. Every journey is in `2017-fixture-500.csv`. The reference has no railroads, so
only the planner's options without the LIRR or Metro-North are compared (one was quicker in 5 journeys).

| Planner's quickest option | Journeys |
|---|---|
| Earlier than possible | 0 |
| Same, within a minute | 461 |
| 1 to 5 minutes later | 18 |
| More than 5 minutes later | 20 |
| No timed answer | 1 |

- **2 are the ferry defect below** (30 minutes later each).
- **7 or more start at the station next door** in the quicker way, the other defect below.
- **Most of the rest keep to one fare or make fewer changes** where the quicker way pays twice or changes more often. A
  fair choice, though the quicker way isn't always shown beside it.
- **The one with no timed answer** starts at South Ferry (1), which has no trains in the 2017 data. The site then answers
  with typical times, so the rider still gets a route.
- Planning time on the test machine, not production: median 0.23 s, 95th percentile 0.49 s, slowest 0.61 s.

## Defect: the walk to the Staten Island Ferry

`fares.py` prices subway, ferry, then Staten Island Railway as one $3 fare. But `router.raptor` adds 20 minutes, meant for
paying a second subway fare, to the walk from Bowling Green to the ferry. So 103 St (6) to New Dorp, Saturday 17:45, misses the
18:30 boat and arrives 19:55 instead of 19:25. From Bowling Green itself to St George it goes by the 4 to
Brooklyn and the R back, for $3 and 30 minutes later, instead of walking five minutes to the free boat.

Every station to St George and New Dorp to every station, at two times (1,488 trips): a trial fix makes 56 trips 30 minutes
quicker.

## Defect: the station next door

From a station picked by name, walking to a different station nearby is only tried when leaving out the fastest trip's
first line finds nothing (`planner.plan_timed`, `n == 0 and not found_now`). So Junius St to Broadway Junction rides one stop,
walks back and pays $6 (24 minutes at 23:40), instead of walking to Livonia Av for the L (12 minutes, one fare).

`next_door.py`, 1,640 trips between stations with a separate neighbour at most 6 minutes away:

| | `main` | Trial fix |
|---|---|---|
| More than 5 minutes slower than possible | 81 | 12 |
| Single $3 ride exists, but every option shown costs more | 4 | 0 |

## Not covered

- **No outside planner.** The MTA site's terms allow only non-commercial personal use, so it isn't used here. A real
  external comparison needs a source whose terms allow it, or a person checking trips by hand.
- Current timetables (this environment can't download them), live trains, buses, railroads, NYC Ferry, step-free trips
  and addresses.
