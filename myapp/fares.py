"""What a trip costs with OMNY tap-and-ride (full fare), following the MTA's transfer rules.

Rules (MTA fares since 2026-01-04, mta.info/fares-and-tolls):
- Subway and local bus (incl. Limited, Rush and Select Bus Service): $3.00.
- Express bus (BM, BxM, QM, SIM, X): $7.25.
- One free transfer within two hours of paying: subway -> bus, bus -> subway, bus -> bus.
  Changing trains inside the subway is free and isn't a "transfer" for this rule.
- Local bus or subway -> express bus: pay the difference (step-up) instead of a new fare.
  Express bus -> local bus or subway: free.
- Leaving the subway and entering again (other than at the free out-of-system transfers) costs
  a new fare unless it's the one free transfer.
- The LIRR needs its own ticket (not counted here; the trip says so).
- Staten Island Railway: the fare is collected only entering or leaving at St George or Tompkinsville
  (the only two stations with fare control, MTA; Tompkinsville since 2010). A ride between any other
  SIR stations is free and uses no transfer.
- Metro-North needs its own ticket too. Its GTFS has no fare tables (checked 23 Dec 2026: no
  fare_attributes, fare_rules or zone ids). Inside New York City the price comes from official MTA
  rules (see MNR_* below); anything leaving the city says "Metro-North ticket" with no number
  (`mnr_unpriced`).
- `total` is what the whole trip costs (railroad tickets with known prices included, as before for
  the LIRR); `omny_total` is the OMNY part alone, so a railroad ticket is never counted as an OMNY tap.
- NYC Ferry is its own ticket too (not OMNY, no transfer to or from the subway or buses): the one-way
  price is the one NYC Ferry's GTFS publishes (fare_attributes.txt; $5.00 since 19 Oct 2026, matching
  NYCEDC's announcement), and a ticket covers changes to other NYC Ferry routes within 120 minutes of
  boarding (ferry.nyc ticket rules). No published fare, or more than one, means no price is shown.
- Weekly caps: $35 for subway + local bus, $67 including express buses (12 paid rides, then free).
"""
from functools import lru_cache

from . import buses

BASE = 3.00
EXPRESS = 7.25
TRANSFER_WINDOW_SECONDS = 2 * 3600
WEEKLY_CAP = 35.00
WEEKLY_CAP_EXPRESS = 67.00
# Free out-of-system subway transfers (tap again, no charge): pairs of station names.
OUT_OF_SYSTEM_FREE = [{"Lexington Av/59 St", "Lexington Av/63 St"}, {"Junius St", "Livonia Av"}]


# LIRR inside New York City (CityTicket, plus Far Rockaway's same-price ticket). Since 4 January 2026 every
# one-way LIRR ticket within Brooklyn, Queens and Manhattan costs at most the CityTicket price (mta.info press
# release on the 2026 fares). Other trips are priced by fare zone (LIRR_ZONES, LIRR_ZONE_FARES below).
LIRR_CITY_PEAK = 7.25
LIRR_CITY_OFF_PEAK = 5.25
LIRR_CITY_STATIONS = {
    "Penn Station", "Grand Central", "Atlantic Terminal", "Nostrand Avenue", "East New York", "Hunterspoint Avenue",
    "Long Island City", "Woodside", "Forest Hills", "Kew Gardens", "Jamaica", "Mets-Willets Point",
    "Flushing Main Street", "Murray Hill", "Broadway", "Auburndale", "Bayside", "Douglaston", "Little Neck",
    "Hollis", "Queens Village", "St. Albans", "Locust Manor", "Laurelton", "Rosedale", "Far Rockaway",
}
CITY_TERMINALS = {"Penn Station", "Grand Central", "Atlantic Terminal", "Hunterspoint Avenue", "Long Island City"}
# LIRR fare zones. Sources (checked 23 Dec 2026):
# - Stations by zone: "Long Island Rail Road - Proposed Fares, Zones & Stations" (mta.info/document/186866, the 2026
#   fare-change materials; zone membership was not changed by the fare change). Spelled as this app's station names
#   ("Flushing" = Flushing Main Street, "Elmont-UBS" = Elmont-UBS Arena). Jamaica is Zone 3, not Zone 1.
# - Prices: "MTA/Long Island Rail Road Station Fares, effective January 4, 2026" (mta.info/document/194866), one-way
#   peak / off-peak for every pair of zones 1, 3, 4, 7, 9, 10, 12, 14. "For trips within Zones 4-14, Peak and Off-Peak
#   fares cost the same." A station not listed (e.g. a yard) stays unpriced.
LIRR_ZONES = {
    **dict.fromkeys(("Penn Station", "Grand Central", "Atlantic Terminal", "Long Island City", "Hunterspoint Avenue", "Nostrand Avenue", "East New York", "Woodside", "Forest Hills", "Kew Gardens", "Mets-Willets Point"), 1),
    **dict.fromkeys(("Jamaica", "Locust Manor", "Laurelton", "Rosedale", "St. Albans", "Hollis", "Queens Village", "Flushing Main Street", "Murray Hill", "Broadway", "Auburndale", "Bayside", "Douglaston", "Little Neck"), 3),
    **dict.fromkeys(("Gibson", "Hewlett", "Woodmere", "Cedarhurst", "Lawrence", "Inwood", "Far Rockaway", "Lynbrook", "Valley Stream", "Westwood", "Malverne", "Lakeview", "Hempstead Gardens", "West Hempstead", "Elmont-UBS Arena", "Belmont Park", "Bellerose", "Stewart Manor", "Nassau Boulevard", "Garden City", "Country Life Press", "Hempstead", "Floral Park", "New Hyde Park", "Merillon Avenue", "Mineola", "East Williston", "Great Neck", "Manhasset", "Plandome", "Port Washington"), 4),
    **dict.fromkeys(("Centre Avenue", "East Rockaway", "Oceanside", "Island Park", "Long Beach", "Rockville Centre", "Baldwin", "Freeport", "Merrick", "Bellmore", "Wantagh", "Seaford", "Massapequa", "Massapequa Park", "Carle Place", "Westbury", "Hicksville", "Bethpage", "Farmingdale", "Syosset", "Albertson", "Roslyn", "Greenvale", "Glen Head", "Sea Cliff", "Glen Street", "Glen Cove", "Locust Valley", "Oyster Bay"), 7),
    **dict.fromkeys(("Amityville", "Copiague", "Lindenhurst", "Babylon", "Pinelawn", "Wyandanch", "Deer Park", "Cold Spring Harbor", "Huntington", "Greenlawn", "Northport"), 9),
    **dict.fromkeys(("Bay Shore", "Islip", "Great River", "Oakdale", "Sayville", "Patchogue", "Brentwood", "Central Islip", "Ronkonkoma", "Medford", "Kings Park", "Smithtown", "St. James", "Stony Brook", "Port Jefferson"), 10),
    **dict.fromkeys(("Bellport", "Mastic-Shirley", "Speonk", "Yaphank"), 12),
    **dict.fromkeys(("Westhampton", "Hampton Bays", "Southampton", "Bridgehampton", "East Hampton", "Amagansett", "Montauk", "Riverhead", "Mattituck", "Southold", "Greenport"), 14),
}
LIRR_ZONE_ORDER = (1, 3, 4, 7, 9, 10, 12, 14)
# Rows and columns in LIRR_ZONE_ORDER, exactly as printed on the chart (it is symmetric).
LIRR_ZONE_PEAK = (
    (7.25, 7.25, 13.50, 15.25, 18.25, 21.50, 25.50, 33.00),
    (7.25, 6.00, 9.00, 10.75, 13.25, 16.50, 22.00, 28.25),
    (13.50, 9.00, 3.75, 3.75, 6.50, 8.25, 12.25, 19.50),
    (15.25, 10.75, 3.75, 3.75, 3.75, 6.50, 10.75, 18.00),
    (18.25, 13.25, 6.50, 3.75, 3.75, 3.75, 8.25, 14.75),
    (21.50, 16.50, 8.25, 6.50, 3.75, 3.75, 3.75, 10.50),
    (25.50, 22.00, 12.25, 10.75, 8.25, 3.75, 3.75, 7.25),
    (33.00, 28.25, 19.50, 18.00, 14.75, 10.50, 7.25, 3.75),
)
LIRR_ZONE_OFF_PEAK = (
    (5.25, 5.25, 10.00, 11.25, 13.50, 16.00, 18.75, 24.50),
    (5.25, 4.50, 6.75, 8.00, 9.75, 12.25, 16.25, 21.00),
    (10.00, 6.75, 3.75, 3.75, 6.50, 8.25, 12.25, 19.50),
    (11.25, 8.00, 3.75, 3.75, 3.75, 6.50, 10.75, 18.00),
    (13.50, 9.75, 6.50, 3.75, 3.75, 3.75, 8.25, 14.75),
    (16.00, 12.25, 8.25, 6.50, 3.75, 3.75, 3.75, 10.50),
    (18.75, 16.25, 12.25, 10.75, 8.25, 3.75, 3.75, 7.25),
    (24.50, 21.00, 19.50, 18.00, 14.75, 10.50, 7.25, 3.75),
)


def lirr_zone_fare(a, b, peak):
    """One-way fare between two LIRR station names from the official zone chart, or None if either is unknown."""
    za, zb = LIRR_ZONES.get(a), LIRR_ZONES.get(b)
    if za is None or zb is None:
        return None
    table = LIRR_ZONE_PEAK if peak else LIRR_ZONE_OFF_PEAK
    return table[LIRR_ZONE_ORDER.index(za)][LIRR_ZONE_ORDER.index(zb)]


def _lon(place):
    if place.get("lon") is not None:
        return place["lon"]
    from . import transit

    station = transit.station(place.get("id")) if place.get("id") else None
    return (station or {}).get("lon") or 0


# Railroad holidays with off-peak fares all day, the same list for the LIRR and Metro-North. Source:
# mta.info/fares-tolls/lirr-metro-north and mta.info/fares-and-tolls/metro-north-railroad, checked
# 23 Dec 2026: "Off-peak fares are valid all day on the following holidays": New Year's Day, Martin Luther
# King Jr. Day, Presidents Day, Memorial Day, Independence Day, Labor Day, Thanksgiving Day, the day after
# Thanksgiving, Christmas Day. The pages say nothing about "observed" weekdays when a holiday falls on a
# weekend, so only the holiday's own date counts (a weekend date is off-peak anyway).
RAILROAD_FIXED_HOLIDAYS = ((1, 1), (7, 4), (12, 25))  # (month, day): New Year's, Independence, Christmas
# (month, weekday Mon=0, nth; -1 = last): MLK Day, Presidents Day, Memorial Day, Labor Day, Thanksgiving
RAILROAD_NTH_WEEKDAY_HOLIDAYS = ((1, 0, 3), (2, 0, 3), (5, 0, -1), (9, 0, 1), (11, 3, 4))
FARE_TIME_ZONE = "America/New_York"


def _nth_weekday(year, month, weekday, nth):
    from calendar import monthrange
    from datetime import date

    if nth > 0:
        first = date(year, month, 1)
        return first.replace(day=1 + (weekday - first.weekday()) % 7 + 7 * (nth - 1))
    last = date(year, month, monthrange(year, month)[1])
    return last.replace(day=last.day - (last.weekday() - weekday) % 7)


@lru_cache(maxsize=None)
def railroad_off_peak_holidays(year):
    """The dates in that year on which the LIRR and Metro-North charge off-peak fares all day."""
    from datetime import date, timedelta

    days = {date(year, month, day) for month, day in RAILROAD_FIXED_HOLIDAYS}
    days |= {_nth_weekday(year, *rule) for rule in RAILROAD_NTH_WEEKDAY_HOLIDAYS}
    days.add(_nth_weekday(year, 11, 3, 4) + timedelta(days=1))  # the day after Thanksgiving
    return frozenset(days)


def _off_peak_day(moment):
    """Weekends and the railroad holidays are off-peak all day (moment: a New York datetime)."""
    return moment.weekday() >= 5 or moment.date() in railroad_off_peak_holidays(moment.year)


def lirr_peak(leg):
    """LIRR peak: weekday trains reaching the city terminals 6-10 AM, or leaving them 4-8 PM; never on
    weekends or the railroad holidays (RAILROAD_FIXED_HOLIDAYS and RAILROAD_NTH_WEEKDAY_HOLIDAYS).
    Approximated from the ride's own times and direction (toward or away from the terminals); the day
    is the New York date at the city end of the ride."""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    if not leg.get("depart"):
        return False
    zone = ZoneInfo(FARE_TIME_ZONE)
    leave = datetime.fromtimestamp(leg["depart"], zone)
    arrive = datetime.fromtimestamp(leg.get("arrive") or leg["depart"], zone)
    inbound = _lon(leg.get("to", {})) < _lon(leg.get("from", {}))  # heading west, toward the city terminals
    city_end = arrive if inbound else leave
    if _off_peak_day(city_end):
        return False
    hour = city_end.hour + city_end.minute / 60
    return 6 <= hour < 10 if inbound else 16 <= hour < 20


def lirr_price(leg):
    """(price or None, "peak"/"off_peak")."""
    peak = lirr_peak(leg)
    names = {leg.get("from", {}).get("name"), leg.get("to", {}).get("name")}
    period = "peak" if peak else "off_peak"
    a, b = leg.get("from", {}).get("name"), leg.get("to", {}).get("name")
    zoned = lirr_zone_fare(a, b, peak) if a and b else None
    if names <= LIRR_CITY_STATIONS:
        # Within the city: the CityTicket price, or the zone fare where that is lower (Zone 3 to Zone 3).
        city = LIRR_CITY_PEAK if peak else LIRR_CITY_OFF_PEAK
        return (city if zoned is None else min(city, zoned)), period
    return zoned, period


SIR_ROUTE = "SI"
SIR_FARE_STATIONS = {"501", "502"}  # St George, Tompkinsville (ids from data/stations.json)


# NYCT tariff, Special Transfer Rules, Appendix IV (effective 4 Jan 2026, mta.info/document/195641; checked 26 Dec
# 2026), Manhattan-bound: a fare paid on a Staten Island local bus carries a free SIR ride (boarded between Tottenville
# and Stapleton) to St George, and then
# a free transfer at one of these Lower Manhattan subway stations or to these Manhattan buses (BUG-85, CL-61).
# The appendix states no time limit; the tariff's general two-hour rule is kept (TRANSFER_WINDOW_SECONDS).
# A fare paid on the SIR itself (at St George) isn't covered there; the tariff's Section VI makes the subway after
# it the one free transfer anyway (sir_switch below, CL-74).
SIR_TERMINAL = "501"  # St George
# Station ids (data/stations.json): Bowling Green (4, 5), Wall St (4, 5; 2, 3), Fulton St (the transfer complex:
# J, Z; A, C; 2, 3; 4, 5, not the G's Fulton St in Brooklyn), South Ferry (1), Rector St (1; R, W), Broad St (J, Z),
# Whitehall St-South Ferry (R, W).
SI_FERRY_SUBWAY = {"414", "413", "333", "106", "172", "332", "412", "330", "329", "22", "107", "23"}
SI_FERRY_BUSES = {"M15", "M15-SBS", "M20", "M55"}
SI_FERRY_TRANSFER_NOTE = "si_ferry_transfer"
# Staten Island-bound (same appendix): a fare paid at any subway station or on a Manhattan local bus carries a free
# SIR ride from St George, and leaving the SIR between Stapleton and Tottenville, a free ride on one of the listed
# Staten Island buses.
SIR_NO_BUS_TRANSFER = {"501", "502"}  # St George, Tompkinsville: not "between Stapleton and Tottenville"
SIR_NO_CORRIDOR_BOARDING = SIR_NO_BUS_TRANSFER  # Manhattan-bound, the SIR is boarded "between Tottenville and Stapleton"
# The Staten Island-bound free bus is one of the routes Appendix IV(3) lists ("S51/81, S53/93, S54, S55, S56, S57, S59,
# S74/84, S76/86, S78, S79 SBS, S89"; the paired numbers are the same route's limited service). Muse's review on #173.
SI_FERRY_HOME_BUSES = {"S51", "S81", "S53", "S93", "S54", "S55", "S56", "S57", "S59", "S74", "S84", "S76", "S86",
                       "S78", "S79-SBS", "S89"}


def _si_local_bus(leg):
    """A Staten Island local bus (S40, S79-SBS...; not the SIM express buses)."""
    route = str(leg.get("route", ""))
    return _kind(leg) == "bus" and len(route) > 1 and route[0] == "S" and route[1].isdigit()


def _manhattan_local_bus(leg):
    route = str(leg.get("route", ""))
    return _kind(leg) == "bus" and len(route) > 1 and route[0] == "M" and route[1].isdigit()


def _si_ferry_onward(leg):
    """The Lower Manhattan ride Appendix IV makes free after the SIR and the ferry: one of its subway stations,
    or the M15, M20 or M55."""
    if _kind(leg) == "bus":
        return str(leg.get("route", "")) in SI_FERRY_BUSES
    return _kind(leg) == "subway" and (leg.get("from") or {}).get("id") in SI_FERRY_SUBWAY


def _is_sir(leg):
    return _kind(leg) == "subway" and str(leg.get("route", "")) == SIR_ROUTE


def sir_free(leg):
    """A Staten Island Railway ride that neither starts nor ends at St George or Tompkinsville."""
    if str(leg.get("route", "")) != SIR_ROUTE:
        return False
    ends = {str((leg.get(k) or {}).get("id") or "") for k in ("from", "to")}
    return "" not in ends and not ends & SIR_FARE_STATIONS


# Metro-North inside New York City. Sources (checked 23 Dec 2026):
# - mta.info/fares-tolls/lirr-metro-north/cityticket: one-way CityTicket within NYC on one railroad without
#   changing direction, $7.25 peak / $5.25 off-peak; on Metro-North a change of direction at Fordham or
#   Harlem-125 St needs two tickets.
# - "MTA Metro-North Railroad Intermediate Fares, effective January 4, 2026" (mta.info/document/194936): Zone 2
#   lists the 13 stations below; Zone 2 <-> Zone 2 one-way $3.50, the same on every train (no peak price).
# - Zone 1 is Grand Central and Harlem-125 St (the fare tables "to/from Grand Central and Harlem-125 St").
# Ids are this app's Metro-North station ids ("MN" + the MTA stop id); test_mnr_fares checks their names.
MNR_ZONE_1 = {"MN1": "Grand Central", "MN4": "Harlem-125 St"}
MNR_ZONE_2 = {
    "MN622": "Yankees-E 153 St", "MN9": "Morris Heights", "MN10": "University Heights", "MN11": "Marble Hill",
    "MN14": "Spuyten Duyvil", "MN16": "Riverdale", "MN54": "Melrose", "MN55": "Tremont", "MN56": "Fordham",
    "MN57": "Botanical Garden", "MN58": "Williams Bridge", "MN59": "Woodlawn", "MN61": "Wakefield",
}
MNR_CITY_PEAK = 7.25
MNR_CITY_OFF_PEAK = 5.25
MNR_ZONE_2_ONE_WAY = 3.50


def _lat(place):
    if place.get("lat") is not None:
        return place["lat"]
    from . import transit

    station = transit.station(place.get("id")) if place.get("id") else None
    return (station or {}).get("lat") or 0


def mnr_inbound(leg):
    """Toward Grand Central. Every Metro-North line runs north (or north-east) out of the city."""
    return _lat(leg.get("to", {})) < _lat(leg.get("from", {}))


def mnr_peak(leg):
    """Metro-North peak (mta.info Metro-North fares page): weekday trains arriving at the NYC terminals
    6-10 AM or leaving them 4-8 PM, and weekday trains leaving Grand Central 6-9 AM. Judged from the
    rider's own time (and New York date) at the city end of the ride. Never peak on weekends or the
    railroad holidays (see RAILROAD_FIXED_HOLIDAYS)."""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    if not leg.get("depart"):
        return False
    zone = ZoneInfo(FARE_TIME_ZONE)
    leave = datetime.fromtimestamp(leg["depart"], zone)
    arrive = datetime.fromtimestamp(leg.get("arrive") or leg["depart"], zone)
    inbound = mnr_inbound(leg)
    city_end = arrive if inbound else leave
    if _off_peak_day(city_end):
        return False
    hour = city_end.hour + city_end.minute / 60
    if inbound:
        return 6 <= hour < 10
    return 16 <= hour < 20 or 6 <= hour < 9


def mnr_price(leg):
    """(price or None, "peak"/"off_peak"/"any") for one Metro-North ticket (one direction)."""
    ends = {leg.get("from", {}).get("id"), leg.get("to", {}).get("id")}
    if ends <= set(MNR_ZONE_2):
        return MNR_ZONE_2_ONE_WAY, "any"
    peak = mnr_peak(leg)
    period = "peak" if peak else "off_peak"
    if ends <= set(MNR_ZONE_1) | set(MNR_ZONE_2):
        return (MNR_CITY_PEAK if peak else MNR_CITY_OFF_PEAK), period
    return None, period


def _mnr_tickets(stretch):
    """Split consecutive Metro-North rides into tickets: a change of direction needs a new ticket."""
    tickets = [[stretch[0]]]
    for leg in stretch[1:]:
        if mnr_inbound(leg) != mnr_inbound(tickets[-1][0]):
            tickets.append([leg])
        else:
            tickets[-1].append(leg)
    return tickets


FERRY_TRANSFER_SECONDS = 120 * 60  # NYC Ferry: free changes to other routes within 120 minutes of activation


def nycferry_price():
    """The one-way NYC Ferry fare from its feed, or None (no fare, or several we can't choose between)."""
    from . import nycferry

    prices = {f["price"] for f in nycferry.fares() if f.get("currency", "USD") in ("USD", "")}
    return prices.pop() if len(prices) == 1 else None


def _kind(leg):
    if leg.get("mode") == "lirr" or str(leg.get("route", "")).startswith("LIRR-"):
        return "lirr"
    if leg.get("mode") == "mnr" or str(leg.get("route", "")).startswith("MNR-"):
        return "mnr"
    if leg.get("mode") == "nycferry" or str(leg.get("route", "")).startswith("NYCF-"):
        return "nycferry"
    if leg.get("mode") == "ferry":
        return "ferry"
    if leg.get("mode") == "shuttle":
        return "shuttle"
    if leg.get("mode") == "bus":
        return "express" if buses.is_express(leg.get("route")) else "bus"
    return "subway"


SHUTTLE_REENTRY_NOTE = "shuttle_reentry_unverified"  # CL-38 / D-014: free re-entry after a shuttle isn't confirmed


def _complex_names(place):
    """The station's name and those of every station joined to it inside the gates (59 St on the 4/5/6 is
    one station with Lexington Av/59 St on the N/R/W)."""
    from . import transit

    sid = place.get("id")
    complexes = transit.load_exits()["complexes"] if sid else {}
    if sid not in complexes:
        return {place.get("name")}
    return {place.get("name")} | {transit.station_name(other) for other, c in complexes.items() if c == complexes[sid]}


def free_out_of_system(a, b):
    """True when walking along the street from station a to station b ({"id", "name"}) is one of the MTA's free
    out-of-system transfers (OUT_OF_SYSTEM_FREE), from any part of either station complex."""
    names_a, names_b = _complex_names(a), _complex_names(b)
    return any((x in names_a and y in names_b) or (y in names_a and x in names_b)
               for x, y in (tuple(pair) for pair in OUT_OF_SYSTEM_FREE))


def trip_fare(legs):
    """{"total", "rides_paid", "transfers_used", "express", "lirr", "notes"} for one trip's legs."""
    total, paid_at, transfer_left = 0.0, None, False
    rides_paid = 0
    notes = []
    prev = None  # previous ride: (kind, arrive)
    last_omny = None  # kind of the last ride paid with OMNY (a railroad ride in between doesn't change it)
    last_sir = False  # ... and whether it was the Staten Island Railway (CL-74: SIR <-> subway is a transfer)
    left_subway = False  # walked out of the subway since the last subway ride
    express = lirr = False
    lirr_unpriced = False
    mnr = mnr_unpriced = False  # rode Metro-North; and a ticket with no known price (see the module docstring)
    rail_tickets = 0.0  # railroad and NYC Ferry ticket prices included in total (never OMNY)
    nycferry = nycferry_unpriced = False
    ferry_price = ferry_paid_at = None
    mnr_done = set()  # later rides of a Metro-North stretch, already priced with its first ride
    prev_period = None
    after_shuttle = False  # the previous ride was a replacement shuttle bus (CL-38)
    si_corridor = None  # (CL-61) "sir": on the SIR after a Staten Island bus fare; "ferry": then crossed on the ferry
    si_bus_fare = False  # the OMNY fare in use was paid on a Staten Island local bus
    city_fare = False  # ... or at a subway station or on a Manhattan local bus (the Staten Island-bound rule)
    si_back = None  # (CL-61) "ferry": crossed to St George on that fare; "bus": then off the SIR where a bus is free
    for leg in legs:
        if leg["kind"] == "walk" and prev and prev[0] == "subway" and leg.get("how") != "inside":
            # Out of the station: a free out-of-system transfer, or else re-entering costs again.
            left_subway = left_subway or not free_out_of_system(leg.get("from") or {}, leg.get("to") or {})
            continue
        if leg["kind"] != "ride":
            continue
        kind = _kind(leg)
        if after_shuttle and kind == "subway":
            leg["after_shuttle"] = True
            notes.append(SHUTTLE_REENTRY_NOTE)
        after_shuttle = after_shuttle and kind == "shuttle"
        depart = leg.get("depart")
        before = total
        if kind == "ferry":
            leg["fare_paid"] = 0.0  # the Staten Island Ferry is free and doesn't use up a transfer
            si_corridor = "ferry" if si_corridor == "sir" else None
            si_back = "ferry" if city_fare and (leg.get("to") or {}).get("id") == SIR_TERMINAL else None
            continue
        in_time = paid_at is None or depart is None or depart - paid_at <= TRANSFER_WINDOW_SECONDS
        if si_back == "ferry" and str(leg.get("route", "")) == SIR_ROUTE and \
                (leg.get("from") or {}).get("id") == SIR_TERMINAL and in_time:
            leg["fare_paid"] = 0.0  # Appendix IV, Staten Island-bound: the SIR from St George is free
            leg["si_ferry_transfer"] = True
            notes.append(SI_FERRY_TRANSFER_NOTE)
            si_back = "bus" if (leg.get("to") or {}).get("id") not in SIR_NO_BUS_TRANSFER else None
            si_corridor, left_subway = None, False
            prev, last_omny, last_sir = (kind, leg.get("arrive")), kind, _is_sir(leg)
            continue
        if si_back == "bus" and str(leg.get("route", "")) in SI_FERRY_HOME_BUSES and _kind(leg) == "bus" and in_time:
            leg["fare_paid"] = 0.0  # ... and then a Staten Island local bus
            leg["si_ferry_transfer"] = True
            si_back, transfer_left = None, False
            prev, last_omny, last_sir = (kind, leg.get("arrive")), kind, _is_sir(leg)
            continue
        si_back = None
        if si_corridor == "ferry" and _si_ferry_onward(leg) and in_time:
            leg["fare_paid"] = 0.0  # Appendix IV: free after the Staten Island bus fare, the SIR and the ferry
            leg["si_ferry_transfer"] = True
            notes.append(SI_FERRY_TRANSFER_NOTE)
            si_corridor, left_subway, transfer_left = None, False, False
            prev, last_omny, last_sir = (kind, leg.get("arrive")), kind, _is_sir(leg)
            continue
        si_corridor = None
        if kind == "nycferry":
            # Its own ticket; changes to other NYC Ferry routes within 120 minutes are free.
            nycferry = True
            if prev and prev[0] == "nycferry" and ferry_paid_at is not None and depart is not None \
                    and depart - ferry_paid_at <= FERRY_TRANSFER_SECONDS:
                leg["fare_paid"] = 0.0 if ferry_price is not None else None
            else:
                ferry_price = nycferry_price()
                ferry_paid_at = depart
                leg["fare_paid"] = ferry_price
                if ferry_price is None:
                    nycferry_unpriced = True
                else:
                    total += ferry_price
                    rail_tickets += ferry_price
            prev = ("nycferry", leg.get("arrive"))
            continue
        if kind == "shuttle":
            # A replacement shuttle bus for planned work (CL-38) is free and stands in for the train: the ride
            # goes on as one subway trip, so the next train is the same fare, as if the line were running.
            # Not confirmed on an official MTA page (D-014), so the next subway ride says so (`after_shuttle`).
            leg["fare_paid"] = 0.0
            after_shuttle = True
            continue
        if sir_free(leg):
            leg["fare_paid"] = 0.0  # SIR between stations without fare control: free, no transfer used
            leg["sir_free"] = True
            continue
        if kind == "mnr" and id(leg) in mnr_done:
            prev = ("mnr", leg.get("arrive"))
            continue
        if kind == "mnr":
            # Its own ticket(s) for the whole Metro-North stretch; no OMNY fare, no transfer either way.
            stretch = [leg]
            for later in legs[legs.index(leg) + 1:]:
                if later["kind"] == "ride":
                    if _kind(later) != "mnr":
                        break
                    stretch.append(later)
            for ticket in _mnr_tickets(stretch):
                whole = {**ticket[0], "to": ticket[-1].get("to", {}), "arrive": ticket[-1].get("arrive")}
                price, period = mnr_price(whole)
                ticket[0]["fare_paid"], ticket[0]["mnr_period"] = price, period
                for same in ticket[1:]:
                    same["fare_paid"], same["mnr_period"] = (0.0 if price is not None else None), period
                if price is None:
                    mnr_unpriced = True
                else:
                    total += price
                    rail_tickets += price
            mnr_done.update(id(l) for l in stretch[1:])  # priced above, ticket by ticket
            mnr = True
            prev = ("mnr", leg.get("arrive"))
            continue
        if kind == "lirr" and prev and prev[0] == "lirr":
            leg["fare_paid"], leg["lirr_period"] = 0.0, prev_period  # same ticket: changing trains at Jamaica
            prev = ("lirr", leg.get("arrive"))
            continue
        if kind == "lirr":
            # One ticket for the whole railroad stretch (changes at Jamaica included): price it end to end.
            stretch = [leg]
            for later in legs[legs.index(leg) + 1:]:
                if later["kind"] == "ride":
                    if _kind(later) != "lirr":
                        break
                    stretch.append(later)
            whole = {**leg, "to": stretch[-1].get("to", {}), "arrive": stretch[-1].get("arrive")}
            price, period = lirr_price(whole)  # its own ticket; no transfer to or from OMNY
            prev_period = period
            leg["fare_paid"], leg["lirr_period"] = price, period
            if price is None:
                lirr_unpriced = True
            else:
                total += price
                rail_tickets += price
            lirr = True
            prev = ("lirr", leg.get("arrive"))
            continue
        in_window = paid_at is None or depart is None or depart - paid_at <= TRANSFER_WINDOW_SECONDS
        # The SIR and the subway are separate services with a free transfer between them (tariff VI, CL-74): from
        # the SIR at St George, over the ferry, onto any subway line is the one free transfer, wherever you board.
        sir_switch = kind == "subway" and last_omny == "subway" and _is_sir(leg) != last_sir
        if prev is None or prev[0] in ("lirr", "mnr", "nycferry") and paid_at is None:
            total += EXPRESS if kind == "express" else BASE
            rides_paid += 1
            paid_at, transfer_left = depart, kind != "lirr"
            express = express or kind == "express"
        elif kind == "subway" and prev[0] == "subway" and not left_subway and not sir_switch:
            pass  # changing trains inside the subway
        elif transfer_left and in_window and (sir_switch or not (kind == "subway" and last_omny == "subway")):
            # (OMNY's free transfer is subway<->bus and bus<->bus; walking out of the subway and
            # back in is a new fare, and so is riding the LIRR or Metro-North in between: BUG-63)
            if kind == "express" and last_omny != "express":
                total += EXPRESS - BASE  # step-up to an express bus
                notes.append("express_step_up")
                express = True
            transfer_left = False
        else:
            total += EXPRESS if kind == "express" else BASE
            rides_paid += 1
            paid_at, transfer_left = depart, True
            express = express or kind == "express"
            notes.append("second_fare")
        leg["fare_paid"] = round(total - before, 2)  # what you pay boarding this ride (0 = free transfer)
        if leg["fare_paid"] >= BASE:
            si_bus_fare = _si_local_bus(leg)
            city_fare = (kind == "subway" and str(leg.get("route", "")) != SIR_ROUTE) or _manhattan_local_bus(leg)
        if si_bus_fare and not leg["fare_paid"] and str(leg.get("route", "")) == SIR_ROUTE \
                and (leg.get("to") or {}).get("id") == SIR_TERMINAL \
                and (leg.get("from") or {}).get("id") not in SIR_NO_CORRIDOR_BOARDING:
            si_corridor = "sir"
        left_subway = False
        prev = (kind, leg.get("arrive"))
        last_omny, last_sir = kind, _is_sir(leg)
    return {"total": round(total, 2), "rides_paid": rides_paid, "express": express, "lirr": lirr,
            "cap": WEEKLY_CAP_EXPRESS if express else WEEKLY_CAP, "notes": notes,
            "lirr_unpriced": lirr_unpriced, "mnr": mnr, "mnr_unpriced": mnr_unpriced,
            "nycferry": nycferry, "nycferry_unpriced": nycferry_unpriced,
            "omny_total": round(total - rail_tickets, 2)}
