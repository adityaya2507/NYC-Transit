"""The Staten Island Ferry in the typical-times planner (CL-57, BUG-81).

Right after a Render wake, before the subway timetable loads, `transit.plan_trip` answers /api/trip/.
Its graph is built from the subway's typical stopping patterns, which have no ferry, so no trip could
cross between Staten Island and the rest of the city: St George -> Times Sq had no options at all.

The ferry's times are NYC DOT's published pattern (ferry.py), so they're known without the timetable.
Here it is one ride each way, St George <-> South Ferry (Whitehall Terminal), the 25-minute crossing,
with the usual wait for a boat at the time of travel: half the gap between the published departures
around then (15 minutes overnight, 7.5 in the weekday rush). Free, like the timed planner's ferry legs.
"""
from types import SimpleNamespace

from . import ferry

ROUTE = ferry.ROUTE
CROSSING_MIN = ferry.CROSSING_SECONDS / 60
TO_MANHATTAN, TO_STATEN_ISLAND = "to_manhattan", "to_staten_island"
DIRECTIONS = {
    TO_MANHATTAN: (ferry.ST_GEORGE, ferry.WHITEHALL, ferry.RUSH_FROM_ST_GEORGE, "Whitehall Terminal (Manhattan)"),
    TO_STATEN_ISLAND: (ferry.WHITEHALL, ferry.ST_GEORGE, ferry.RUSH_FROM_WHITEHALL, "St. George Terminal (Staten Island)"),
}
DAY_SECONDS = 24 * 3600
SECONDS_PER_MIN = 60


def is_ferry_direction(direction):
    return direction in DIRECTIONS


def usual_gap_min(rush, weekday, at_seconds):
    """Minutes between the published departures either side of `at_seconds` (seconds after midnight)."""
    times = ferry.departures(rush, weekday)
    at = at_seconds % DAY_SECONDS
    later = next((t for t in times if t > at), times[0] + DAY_SECONDS)
    earlier = max((t for t in times if t <= at), default=times[-1] - DAY_SECONDS)
    return (later - earlier) / SECONDS_PER_MIN


def network(day, at_seconds):
    """{"hops", "served", "waits"} for transit._search: one ride each way, with the usual wait for a boat on
    `day` (a date) around `at_seconds` (seconds after that day's midnight)."""
    weekday = day.weekday() < 5
    hops, served, waits = {}, {}, {}
    for direction, (board, land, rush, _) in DIRECTIONS.items():
        hops[(ROUTE, direction, board)] = [(land, CROSSING_MIN)]
        served.setdefault(board, []).append((ROUTE, direction))
        waits[direction] = usual_gap_min(rush, weekday, at_seconds) / 2
    return {"hops": hops, "served": served, "waits": waits}


def typical_leg(direction, place, wait=None):
    """A ferry ride leg in the shape of the timed planner's (ferry.ride_leg). `place(station_id)` -> {id, name, lat, lon}."""
    board, land, _, headsign = DIRECTIONS[direction]
    leg = ferry.ride_leg(SimpleNamespace(stops=[board, land], direction=direction, headsign=headsign), place)
    leg["estimated"] = True
    if wait is not None:
        leg["every_min"] = round(wait * 2)  # the usual gap between boats around the time of travel
    return leg
