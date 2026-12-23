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
"""
FARE = 8.75
FREQUENCY_MIN = (5, 15)
SOURCES = ["https://www.jfkairport.com/transportation/airtrain", "https://mta.info/guides/airports/jfk"]
CHECKED = "2026-12-23"
# The terminal area (Terminals 1 to 8 and the roads between them). Howard Beach, Jamaica and
# Federal Circle are outside it on purpose: a trip that ends there doesn't need the AirTrain.
TERMINALS_BOX = (40.636, -73.795, 40.652, -73.776)  # south, west, north, east
STATIONS = ("Sutphin Blvd-Archer Av-JFK Airport", "Howard Beach-JFK Airport")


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
