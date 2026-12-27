# QA3-02: journeys against an independent route-finder

Two offline checks of the timed planner, written by Account 3 (QA). Run them from the repository root:

    python docs/qa3-comparison/compare.py out.csv    # about 1 minute
    python docs/qa3-comparison/next_door.py 20       # about 8 minutes

## What the reference is

`compare.py` holds a second route-finder (a connection scan) that finds the earliest possible arrival. It uses the same
inputs as the planner: the trains, the walking links, the change times and the Staten Island Ferry's published pattern.
It shares none of the planner's search code. So it can catch a trip that's impossible or needlessly slow. It **can't**
catch a wrong timetable, walk, change time or fare, because both sides would share the mistake.

## Result on `main` `696604e`

125 journeys: 5 for each pair of boroughs, at Wed 08:15, 13:00 and 23:40, Sat 17:45 and Sun 02:30. 2017 test
timetable, buses left out, seed 20261228. Every journey is in `2017-fixture-696604e.csv`.

| Planner's quickest option | Journeys |
|---|---|
| Earlier than possible | 0 |
| Same, within a minute | 117 |
| 1 to 5 minutes later | 5 |
| More than 5 minutes later | 3 |

The 8 later ones:

- **2 keep to one fare** where the quicker way leaves the gates and pays twice (155 St, 62 St). A fair choice, though
  for 62 St to Neptune Av the $6 way is 18.5 minutes quicker and isn't shown.
- **3 are 1.5 to 2.5 minutes later**, with a simpler route.
- **2 start or end at the station next door** in the quicker way (18 Av, 5 minutes; Freeman St to W 4 St, 3.8 minutes).
- **1 is a clear defect of the same kind:** Junius St to Broadway Junction, below.

## Defect: the station next door

From a station picked by name, walking to a different station nearby is only tried when leaving out the fastest trip's
first line finds nothing (`planner.plan_timed`, `n == 0 and not found_now`). So Junius St to Broadway Junction rides one stop,
walks back and pays $6 (24 minutes at 23:40), instead of walking to Livonia Av for the L (12 minutes, one fare).

`next_door.py`: 1,640 trips between stations with a separate neighbour at most 6 minutes away. 81 are more than 5 minutes
slower than possible, 72 of them starting next door to the better station. In 4, a single $3 ride exists but every option shown costs more.

## Not covered

- **No outside planner.** The MTA site's terms allow only non-commercial personal use, so it isn't used here. A real
  external comparison needs a source whose terms allow it, or a person checking trips by hand.
- Current timetables (this environment can't download them), live trains, buses, railroads, NYC Ferry, step-free trips
  and addresses.
