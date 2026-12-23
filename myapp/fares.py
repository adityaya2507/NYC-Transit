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
- Weekly caps: $35 for subway + local bus, $67 including express buses (12 paid rides, then free).
"""
from . import buses

BASE = 3.00
EXPRESS = 7.25
TRANSFER_WINDOW_SECONDS = 2 * 3600
WEEKLY_CAP = 35.00
WEEKLY_CAP_EXPRESS = 67.00
# Free out-of-system subway transfers (tap again, no charge): pairs of station names.
OUT_OF_SYSTEM_FREE = [{"Lexington Av/59 St", "Lexington Av/63 St"}, {"Junius St", "Livonia Av"}]


# LIRR inside New York City (CityTicket zones 1 and 3, plus Far Rockaway's same-price ticket). Since
# 4 January 2026 every one-way LIRR ticket within Brooklyn, Queens and Manhattan costs the CityTicket
# price (mta.info press release on the 2026 fares). Trips to or from Nassau/Suffolk are zone-priced:
# we don't have the zone table, so those say "LIRR ticket" without a number rather than guess.
LIRR_CITY_PEAK = 7.25
LIRR_CITY_OFF_PEAK = 5.25
LIRR_CITY_STATIONS = {
    "Penn Station", "Grand Central", "Atlantic Terminal", "Nostrand Avenue", "East New York", "Hunterspoint Avenue",
    "Long Island City", "Woodside", "Forest Hills", "Kew Gardens", "Jamaica", "Mets-Willets Point",
    "Flushing Main Street", "Murray Hill", "Broadway", "Auburndale", "Bayside", "Douglaston", "Little Neck",
    "Hollis", "Queens Village", "St. Albans", "Locust Manor", "Laurelton", "Rosedale", "Far Rockaway",
}
CITY_TERMINALS = {"Penn Station", "Grand Central", "Atlantic Terminal", "Hunterspoint Avenue", "Long Island City"}
# Zone 1 (City Terminal Zone) and Zone 4 (inner Nassau), from MTA's 2026 fare documents. Zone 1 <-> Zone 4 one-way:
# $13.50 peak, $10.00 off-peak (LIRR station fares chart, effective 4 January 2026). Other zone pairs aren't priced.
LIRR_ZONE_1 = {"Penn Station", "Grand Central", "Atlantic Terminal", "Nostrand Avenue", "East New York",
               "Hunterspoint Avenue", "Long Island City", "Woodside", "Forest Hills", "Kew Gardens", "Jamaica", "Mets-Willets Point"}
LIRR_ZONE_4 = {"Belmont Park", "Bellerose", "Stewart Manor", "Nassau Boulevard", "Garden City", "Country Life Press",
               "Hempstead", "Floral Park", "New Hyde Park", "Merillon Avenue", "Mineola", "East Williston", "Great Neck",
               "Manhasset", "Plandome", "Port Washington", "Gibson", "Hewlett", "Woodmere", "Cedarhurst", "Lawrence",
               "Inwood", "Lynbrook", "Valley Stream", "Westwood", "Malverne", "Lakeview", "Hempstead Gardens",
               "West Hempstead", "Elmont-UBS Arena"}
LIRR_ZONE_1_4 = (13.50, 10.00)  # (peak, off-peak)


def _lon(place):
    if place.get("lon") is not None:
        return place["lon"]
    from . import transit

    station = transit.station(place.get("id")) if place.get("id") else None
    return (station or {}).get("lon") or 0


def lirr_peak(leg):
    """LIRR peak: weekday trains reaching the city terminals 6-10 AM, or leaving them 4-8 PM.
    Approximated from the ride's own times and direction (toward or away from the terminals)."""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    if not leg.get("depart"):
        return False
    zone = ZoneInfo("America/New_York")
    leave = datetime.fromtimestamp(leg["depart"], zone)
    arrive = datetime.fromtimestamp(leg.get("arrive") or leg["depart"], zone)
    if leave.weekday() >= 5:
        return False
    inbound = _lon(leg.get("to", {})) < _lon(leg.get("from", {}))  # heading west, toward the city terminals
    hour = (arrive if inbound else leave).hour + (arrive if inbound else leave).minute / 60
    return 6 <= hour < 10 if inbound else 16 <= hour < 20


def lirr_price(leg):
    """(price or None, "peak"/"off_peak")."""
    peak = lirr_peak(leg)
    names = {leg.get("from", {}).get("name"), leg.get("to", {}).get("name")}
    period = "peak" if peak else "off_peak"
    if names <= LIRR_CITY_STATIONS:
        return (LIRR_CITY_PEAK if peak else LIRR_CITY_OFF_PEAK), period
    if len(names) == 2 and names & LIRR_ZONE_1 and names & LIRR_ZONE_4:
        return LIRR_ZONE_1_4[0 if peak else 1], period
    return None, ("peak" if peak else "off_peak")


SIR_ROUTE = "SI"
SIR_FARE_STATIONS = {"501", "502"}  # St George, Tompkinsville (ids from data/stations.json)


def sir_free(leg):
    """A Staten Island Railway ride that neither starts nor ends at St George or Tompkinsville."""
    if str(leg.get("route", "")) != SIR_ROUTE:
        return False
    ends = {str((leg.get(k) or {}).get("id") or "") for k in ("from", "to")}
    return "" not in ends and not ends & SIR_FARE_STATIONS


def _kind(leg):
    if leg.get("mode") == "lirr" or str(leg.get("route", "")).startswith("LIRR-"):
        return "lirr"
    if leg.get("mode") == "ferry":
        return "ferry"
    if leg.get("mode") == "bus":
        return "express" if buses.is_express(leg.get("route")) else "bus"
    return "subway"


def trip_fare(legs):
    """{"total", "rides_paid", "transfers_used", "express", "lirr", "notes"} for one trip's legs."""
    total, paid_at, transfer_left = 0.0, None, False
    rides_paid = 0
    notes = []
    prev = None  # previous ride: (kind, arrive)
    left_subway = False  # walked out of the subway since the last subway ride
    express = lirr = False
    lirr_unpriced = False
    prev_period = None
    for leg in legs:
        if leg["kind"] == "walk" and prev and prev[0] == "subway" and leg.get("how") != "inside":
            # Out of the station: a free out-of-system transfer, or else re-entering costs again.
            names = {leg.get("from", {}).get("name"), leg.get("to", {}).get("name")}
            left_subway = left_subway or not any(names <= pair for pair in OUT_OF_SYSTEM_FREE)
            continue
        if leg["kind"] != "ride":
            continue
        kind = _kind(leg)
        depart = leg.get("depart")
        before = total
        if kind == "ferry":
            leg["fare_paid"] = 0.0  # the Staten Island Ferry is free and doesn't use up a transfer
            continue
        if sir_free(leg):
            leg["fare_paid"] = 0.0  # SIR between stations without fare control: free, no transfer used
            leg["sir_free"] = True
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
            lirr = True
            prev = ("lirr", leg.get("arrive"))
            continue
        in_window = paid_at is None or depart is None or depart - paid_at <= TRANSFER_WINDOW_SECONDS
        if prev is None or prev[0] == "lirr" and paid_at is None:
            total += EXPRESS if kind == "express" else BASE
            rides_paid += 1
            paid_at, transfer_left = depart, kind != "lirr"
            express = express or kind == "express"
        elif kind == "subway" and prev[0] == "subway" and not left_subway:
            pass  # changing trains inside the subway
        elif transfer_left and in_window and not (kind == "subway" and prev[0] == "subway"):
            # (OMNY's free transfer is subway<->bus and bus<->bus; walking out of the subway and
            # back in is a new fare)
            if kind == "express" and prev[0] != "express":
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
        left_subway = False
        prev = (kind, leg.get("arrive"))
    return {"total": round(total, 2), "rides_paid": rides_paid, "express": express, "lirr": lirr,
            "cap": WEEKLY_CAP_EXPRESS if express else WEEKLY_CAP, "notes": notes,
            "lirr_unpriced": lirr_unpriced}
