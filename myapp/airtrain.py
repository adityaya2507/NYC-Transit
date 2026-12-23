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
TERMINALS_BOX = (40.636, -73.795, 40.652, -73.776)  # south, west, north, east
STATIONS = ("Sutphin Blvd-Archer Av-JFK Airport", "Howard Beach-JFK Airport")
# Where riders change to the AirTrain: the two subway stations and the LIRR's Jamaica station.
TRANSFER_STATIONS = frozenset(STATIONS) | {"Jamaica"}
# Minutes planned for the AirTrain step: the longest published gap between trains. The ride time itself
# isn't published, so the step and every time after it are marked as not timed.
ALLOWANCE_MIN = FREQUENCY_MIN[1]
SECONDS_PER_MIN = 60


def at_terminals(point):
    if not point:
        return False
    south, west, north, east = TERMINALS_BOX
    lat, lon = point
    return south <= lat <= north and west <= lon <= east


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
