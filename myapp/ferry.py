"""The Staten Island Ferry as router routes (free, 24/7, St. George <-> Whitehall).

There's no live feed we use, so departures follow NYC DOT's published pattern (NYC 311, KA-02299,
checked December 2026): every 30 minutes around the clock, more often in weekday rush hours,
about 25 minutes per crossing. Every ferry leg is marked `typical` so the page says these are
published times, not live ones. Holidays (weekend schedule) are not modelled.
"""
from datetime import timedelta

from . import router, timetable

ROUTE = "SIF"
COLOR = "#f47b20"  # ferry orange, the colour of the boats
ST_GEORGE = "501"  # Staten Island Railway St George station, inside the ferry terminal
WHITEHALL = "330"  # South Ferry (1), at Whitehall Terminal
CROSSING_SECONDS = 25 * 60
DAY = 24 * 3600

# (start, end, every) in minutes after midnight, weekday rush hours only; 30 minutes otherwise.
RUSH_FROM_ST_GEORGE = [(6 * 60, 7 * 60, 20), (7 * 60, 9 * 60, 15), (15 * 60 + 30, 17 * 60 + 30, 20), (17 * 60 + 30, 19 * 60, 15)]
RUSH_FROM_WHITEHALL = [(6 * 60 + 30, 7 * 60 + 30, 20), (7 * 60 + 30, 9 * 60 + 30, 15), (16 * 60, 17 * 60, 20),
                       (17 * 60, 19 * 60, 15), (19 * 60, 20 * 60, 20)]


def departures(rush, weekday):
    """Departure times (seconds after midnight) for one terminal on one day."""
    out, minute = [], 0
    while minute < DAY // 60:
        out.append(minute * 60)
        step = 30
        if weekday:
            for start, end, every in rush:
                if start <= minute < end:
                    step = every
                    break
            else:
                # step into the rush band on time rather than overshooting it
                nxt = min((s for s, _, _ in rush if minute < s < minute + 30), default=None)
                if nxt is not None:
                    step = nxt - minute
        minute += step
    return out


def routes(day):
    """Both directions for `day` (a date), plus last night's late boats still crossing after midnight and
    the next day's first ones."""
    before, after = day - timedelta(days=1), day + timedelta(days=1)
    back, ahead = timetable.day_length_before(day), timetable.day_length_before(after)
    out = []
    for direction, stops, rush in (("to_manhattan", [ST_GEORGE, WHITEHALL], RUSH_FROM_ST_GEORGE),
                                   ("to_staten_island", [WHITEHALL, ST_GEORGE], RUSH_FROM_WHITEHALL)):
        on = lambda d: departures(rush, d.weekday() < 5)
        # a set: around a clock change the two days' published times overlap by an hour
        starts = sorted({s - back for s in on(before) if s + CROSSING_SECONDS > back}
                        | set(on(day)) | {s + ahead for s in on(after) if s < timetable.NEXT_DAY_SECONDS})
        headsign = "Whitehall Terminal (Manhattan)" if direction == "to_manhattan" else "St. George Terminal (Staten Island)"
        out.append(router.Route(ROUTE, direction, stops, [0, CROSSING_SECONDS], starts, headsign, mode="ferry", free=True))
    return out


TERMINALS = {ST_GEORGE: "St. George Ferry Terminal", WHITEHALL: "Whitehall Ferry Terminal"}


def ride_leg(r, place):
    """A ferry ride in the same shape as other ride legs. `place(station_id)` gives {id, name, lat, lon}."""
    a, b = place(r.stops[0]), place(r.stops[-1])
    a = {**a, "name": TERMINALS.get(r.stops[0], a["name"])}
    b = {**b, "name": TERMINALS.get(r.stops[-1], b["name"])}
    minutes = round(CROSSING_SECONDS / 60, 1)
    stops = [{**a, "min": 0}, {**b, "min": minutes}]
    return {
        "kind": "ride", "mode": "ferry", "route": ROUTE, "also": [], "direction": r.direction,
        "toward": [r.headsign], "from": a, "to": b, "stops": stops, "minutes": minutes,
        "shape": [[a["lat"], a["lon"]], [b["lat"], b["lon"]]], "color": COLOR,
        "route_name": "Staten Island Ferry", "typical": True, "free": True,
    }
