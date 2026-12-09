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
        if kind == "lirr":
            leg["fare_paid"] = None  # its own ticket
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
            "cap": WEEKLY_CAP_EXPRESS if express else WEEKLY_CAP, "notes": notes}
