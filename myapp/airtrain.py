"""AirTrain JFK (IN-07): what a rider needs to know on a trip to or from the JFK terminals.

Verified (checked 23 Dec 2026):
- jfkairport.com/transportation/airtrain (Port Authority): one-way fare $8.75, charged entering or
  leaving Jamaica or Howard Beach; free between terminals; trains every 5 to 15 minutes between
  terminals; pay by contactless card, phone or OMNY card; all trains and stations ADA-compliant.
- mta.info/guides/airports/jfk (MTA): "$8.75 on top of your subway or railroad fare".

Not modelled: AirTrain legs with times. The only AirTrain GTFS (511NY's Airtrain_JFK.zip) ended on
31 Dec 2021 and still lists Terminal 2, and neither official page gives ride times from Jamaica or
Howard Beach, so the app says how the AirTrain works rather than inventing a schedule. The fare is
shown beside the trip, never added to the OMNY total.

The note belongs to an option, not the whole trip (review of #44): only an option whose last station is
Howard Beach or Jamaica, followed by a walk into the terminals (or the reverse from the airport), uses the
AirTrain. That walk becomes an AirTrain step, planned with ALLOWANCE_MIN and marked not timed. Options that
reach the terminals by bus get no note.
"""
FARE = 8.75
FREQUENCY_MIN = (5, 15)
SOURCES = ["https://www.jfkairport.com/transportation/airtrain", "https://mta.info/guides/airports/jfk"]
CHECKED = "2026-12-23"
# The terminal area (Terminals 1 to 8 and the roads between them). Howard Beach, Jamaica and
# Federal Circle are outside it on purpose: a trip that ends there doesn't need the AirTrain.
# East edge -73.770 (CL-70): Terminal 5's frontage and the aprons east of it (the journey matrix's points near
# 40.640, -73.775) are the terminal area too, with no street to walk to; the cargo area's Eastern Rd stops
# (-73.766) stay outside.
TERMINALS_BOX = (40.636, -73.795, 40.652, -73.770)  # south, west, north, east
STATIONS = ("Sutphin Blvd-Archer Av-JFK Airport", "Howard Beach-JFK Airport")
# Where riders change to the AirTrain: the two subway stations and the LIRR's Jamaica station.
TRANSFER_STATIONS = frozenset(STATIONS) | {"Jamaica"}
# Minutes planned for the AirTrain step: the longest published gap between trains. The ride time itself
# isn't published, so the step and every time after it are marked as not timed.
ALLOWANCE_MIN = FREQUENCY_MIN[1]
SECONDS_PER_MIN = 60
FREE_BETWEEN_TERMINALS = 0.0
AIRTRAIN_FARE_NOTE = "airtrain_fare"  # fare.notes: the total is the AirTrain's fare, paid at Jamaica or Howard Beach
# CL-70 (Gemini's C09 on #3): no verified pedestrian path joins the terminals to the streets around the
# airport (Howard Beach, Jamaica, the cargo area's bus stops) or the terminals to each other; the AirTrain
# does those trips. So from or to a point at the terminals, the subway and the railroads are reached only by
# the AirTrain at TRANSFER_STATIONS, and a bus only at a stop this close to the point (one terminal's frontage).
TERMINAL_WALK_M = 400


def at_terminals(point):
    if not point:
        return False
    south, west, north, east = TERMINALS_BOX
    lat, lon = point
    return south <= lat <= north and west <= lon <= east


def start_points(stations, skip=(), usable=None):
    """[(station id, minutes)] to start or end a trip at a point at the terminals: the AirTrain's transfer
    stations, each planned with ALLOWANCE_MIN (the step annotate() makes of it), never a street walk to
    Laurelton or Locust Manor. `skip`: ids left out (the railroads when planning by subway). `usable(id)`:
    False for a station a step-free trip can't use right now (its elevator is out)."""
    return [(s["id"], ALLOWANCE_MIN) for s in stations.values()
            if s.get("name") in TRANSFER_STATIONS and s["id"] not in skip and (usable is None or usable(s["id"]))]


# Where each terminal's frontage is (approximate, the kerb in front of each terminal building, checked on the
# Port Authority's terminal map): a point in TERMINALS_BOX belongs to the nearest one. Codex on #273: T1 and T8 are
# 395 m apart, under TERMINAL_WALK_M, yet there's no pedestrian path between them, so the radius alone can't decide.
TERMINAL_POINTS = {
    "1": (40.6432, -73.7898), "4": (40.6441, -73.7822), "5": (40.6457, -73.7766),
    "7": (40.6487, -73.7832), "8": (40.6467, -73.7890),
}


def terminal_of(point):
    """The terminal ("1", "4", "5", "7" or "8") whose frontage a point is at, or None outside the terminal area."""
    if not at_terminals(point):
        return None
    from .map_data import distance_km

    return min(TERMINAL_POINTS, key=lambda name: distance_km(point, TERMINAL_POINTS[name]))


def no_walk(a, b):
    """True when a walk from a to b ((lat, lon) each) leaves a terminal's frontage: the two ends are at different
    terminals, or one is at a terminal and the other more than TERMINAL_WALK_M away. There's no verified pedestrian
    path there (CL-70, Codex on #273), so neither a routed walk along the airport's roads nor a straight-line
    estimate should be offered as walking. Between two points outside the terminal area: always False."""
    from .map_data import distance_km

    ta, tb = terminal_of(a), terminal_of(b)
    if ta is None and tb is None:
        return False
    if ta is not None and tb is not None and ta != tb:
        return True
    return distance_km(a, b) * 1000 > TERMINAL_WALK_M


def walkable_stops(point, near, where=None):
    """`near` ([(metres, stop)], nearest first) without the stops no one walks to from a point at the terminals:
    only those along its own terminal's frontage (no_walk). `where(found)` gives a stop's (lat, lon); without it,
    only the distance is checked. Elsewhere, all of them."""
    if not at_terminals(point):
        return list(near)
    return [found for found in near if found[0] <= TERMINAL_WALK_M and (where is None or not no_walk(point, where(found)))]


def _step(start, end, fare=FARE):
    """The AirTrain step between two ends ({"id", "name", "lat", "lon"}), as annotate() makes it. `fare`: what this
    ride costs (FARE, or 0 between terminals, where the AirTrain is free)."""
    return {"kind": "walk", "from": start, "to": end, "minutes": ALLOWANCE_MIN, "how": "airtrain", "transfer": True,
            "airtrain": {"fare": fare, "every_min": list(FREQUENCY_MIN), "timed": False}}


def _hub_of(end, stations):
    """(Howard Beach or Jamaica station, metres to walk from it) for an end that is one of those stations
    (metres None) or a place within TERMINAL_WALK_M of one; else (None, None)."""
    from .map_data import distance_km

    if end.get("id") is not None:
        station = stations.get(end["id"]) or {}
        return ({"id": station["id"], "name": station["name"], "lat": station.get("lat"), "lon": station.get("lon")}, None) \
            if station.get("name") in TRANSFER_STATIONS else (None, None)
    point = _point(end)
    hubs = sorted((distance_km(point, (s["lat"], s["lon"])) * 1000, s["id"]) for s in stations.values()
                  if s.get("name") in TRANSFER_STATIONS and "lat" in s)
    if not hubs or hubs[0][0] > TERMINAL_WALK_M:
        return None, None
    station = stations[hubs[0][1]]
    return {"id": station["id"], "name": station["name"], "lat": station["lat"], "lon": station["lon"]}, round(hubs[0][0])


def direct_option(start, goal, stations, walk_minutes, leave_at=None, arrive_at=None):
    """The trip that is only the AirTrain (CL-70), or None: between two terminals (free), or between a terminal
    and Howard Beach or Jamaica, or a place a short walk (TERMINAL_WALK_M) from one of them. Left to themselves the
    planners ride away and back (Sutphin Blvd -> Broadway Junction -> Howard Beach) or take a bus loop.
    `start`, `goal`: {"id", "name", "lat", "lon"} (a station's id, or a place's point). `stations`: the station
    list. `walk_minutes(metres)`. `leave_at` / `arrive_at`: epoch seconds to plan from or to (timed), or neither."""
    start_point = _point(start) if start.get("id") is None else None
    goal_point = _point(goal) if goal.get("id") is None else None
    from_airport, to_airport = at_terminals(start_point), at_terminals(goal_point)
    fare = FREE_BETWEEN_TERMINALS
    if from_airport and to_airport:
        if not no_walk(start_point, goal_point):
            return None  # the same terminal: a walk along its frontage, not a ride (Codex: T4 -> T4)
        legs = [_step(start, goal, FREE_BETWEEN_TERMINALS)]  # between terminals: free
    elif from_airport or to_airport:
        hub, metres = _hub_of(goal if from_airport else start, stations)
        if hub is None:
            return None
        walk = None if metres is None else {"kind": "walk", "minutes": walk_minutes(metres), "metres": metres}
        if from_airport:
            legs = [_step(start, hub)] + ([{**walk, "from": hub, "to": goal, "final": True}] if walk else [])
        else:
            legs = ([{**walk, "from": start, "to": hub}] if walk else []) + [_step(hub, goal)]
        fare = FARE
    else:
        return None
    minutes = sum(leg["minutes"] for leg in legs)
    option = {"legs": legs, "minutes": max(1, round(minutes)), "transfers": 0, "routes": [],
              "walk_m": sum(leg.get("metres", 0) for leg in legs), "stops": 0, "labels": [], "disrupted": [],
              "exits": [], "airtrain_only": True, "times_estimated": True,
              # The AirTrain is the whole trip, so its fare is the trip's total (Codex on #273: a "free" card beside
              # an $8.75 note). Like a railroad ticket in fares.py: in `total`, never in `omny_total`. No option-level
              # note: its "not included in the fare shown" would contradict the card. The step carries the fare.
              "fare": {"total": fare, "omny_total": 0.0, "rides_paid": 0, "airtrain": fare,
                       "notes": [AIRTRAIN_FARE_NOTE] if fare else []}}
    if leave_at is not None:
        option.update(leave_at=round(leave_at), arrive_at=round(leave_at + minutes * SECONDS_PER_MIN))
    elif arrive_at is not None:
        option.update(leave_at=round(arrive_at - minutes * SECONDS_PER_MIN), arrive_at=round(arrive_at))
    return option


def add_direct(result, start, goal, stations, walk_minutes, leave_at=None, arrive_at=None):
    """Put the AirTrain-only trip first when there is one (direct_option), and drop the options that take longer:
    they only ride away and back or loop on a bus, and pay a fare for it. Returns the result."""
    if result is None or result.get("same_place"):
        return result  # nothing to ride: the page offers the walk (Codex on #273: T4 -> T4 became an AirTrain trip)
    option = direct_option(start, goal, stations, walk_minutes, leave_at, arrive_at)
    if option is None:
        return result
    others = [o for o in result.get("options") or [] if isinstance(o.get("minutes"), (int, float)) and o["minutes"] < option["minutes"]]
    option["labels"] = [] if others else ["fastest"]
    result["options"] = [option] + others
    return result


AIRTRAIN_ACCESS_UNVERIFIED = "airtrain_unverified"  # accessibility reason: the AirTrain's elevators aren't checked


def cap_step_free(options):
    """On a step-free search, no option with an AirTrain step is "verified": the AirTrain is step-free by the Port
    Authority's page, but we have no outage data for its elevators (Codex on #273). Run after grade_options."""
    from . import accessibility

    for option in options:
        grade = option.get("accessibility")
        if not grade or not any(leg.get("how") == "airtrain" for leg in option.get("legs") or []):
            continue
        grade["reasons"] = list(dict.fromkeys(list(grade.get("reasons") or []) + [AIRTRAIN_ACCESS_UNVERIFIED]))
        if grade["status"] == accessibility.VERIFIED:
            grade["status"] = accessibility.UNVERIFIED
            labels = [label for label in option.get("labels", []) if label not in accessibility.GRADE_LABEL.values()]
            option["labels"] = labels + [accessibility.GRADE_LABEL[accessibility.UNVERIFIED]]
    options.sort(key=lambda o: accessibility.GRADE_RANK[(o.get("accessibility") or {}).get("status", accessibility.NOT_STEP_FREE)])
    return options[0]["accessibility"]["status"] if options else accessibility.NO_ROUTE


def info(start_point=None, goal_point=None):
    """The AirTrain note for a trip, or None when neither end is at the JFK terminals."""
    to_airport, from_airport = at_terminals(goal_point), at_terminals(start_point)
    if not (to_airport or from_airport):
        return None
    return {
        "fare": FARE, "in_total": False, "every_min": list(FREQUENCY_MIN), "pay_at": list(STATIONS),
        "direction": "to_airport" if to_airport else "from_airport", "step_free": True,
        "sources": SOURCES, "checked": CHECKED, "timed": False,
    }


def _station_name(end):
    return (end or {}).get("name")


def _point(end):
    end = end or {}
    lat, lon = end.get("lat"), end.get("lon")
    return (lat, lon) if lat is not None and lon is not None else None


def airtrain_leg(option):
    """(index, direction) of the walk in `option` that is really the AirTrain, or None: the last leg when it
    walks from Howard Beach or Jamaica into the terminals, the first when it walks out of them to one."""
    legs = option.get("legs") or []
    if not legs:
        return None
    last, first = legs[-1], legs[0]
    if last.get("kind") == "walk" and _station_name(last.get("from")) in TRANSFER_STATIONS and at_terminals(_point(last.get("to"))):
        return len(legs) - 1, "to_airport"
    if first.get("kind") == "walk" and _station_name(first.get("to")) in TRANSFER_STATIONS and at_terminals(_point(first.get("from"))):
        return 0, "from_airport"
    return None


def annotate(result, walk_metres_per_min):
    """Give each option that uses the AirTrain its note and an AirTrain step in place of the long street
    walk (planned with ALLOWANCE_MIN, marked not timed). Other options are left exactly as they were."""
    for option in (result or {}).get("options") or []:
        found = airtrain_leg(option)
        if found is None:
            continue
        index, direction = found
        leg = option["legs"][index]
        walked = leg.get("minutes") or 0
        saved = walked - ALLOWANCE_MIN
        leg.update({"how": "airtrain", "transfer": True, "minutes": ALLOWANCE_MIN, "walked_minutes": walked,
                    "airtrain": {"fare": FARE, "every_min": list(FREQUENCY_MIN), "timed": False}})
        option["airtrain"] = {
            "fare": FARE, "in_total": False, "every_min": list(FREQUENCY_MIN), "pay_at": list(STATIONS),
            "direction": direction, "step_free": True, "sources": SOURCES, "checked": CHECKED, "timed": False,
        }
        option["times_estimated"] = True
        if isinstance(option.get("walk_m"), (int, float)):
            option["walk_m"] = max(0, round(option["walk_m"] - walked * walk_metres_per_min))
        if saved and isinstance(option.get("minutes"), (int, float)):
            option["minutes"] = max(1, round(option["minutes"] - saved))
            if direction == "to_airport" and isinstance(option.get("arrive_at"), (int, float)):
                option["arrive_at"] = round(option["arrive_at"] - saved * SECONDS_PER_MIN)
            if direction == "from_airport" and isinstance(option.get("leave_at"), (int, float)):
                option["leave_at"] = round(option["leave_at"] + saved * SECONDS_PER_MIN)
    return result
