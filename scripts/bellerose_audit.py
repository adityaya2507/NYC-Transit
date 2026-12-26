"""CX-35 named case, outside both scored cohorts. Run as python -m scripts.bellerose_audit ZIP."""
import argparse
import hashlib
import json
import os
import zipfile
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from scripts.journey_audit import NY, PIN, active, rows

REQUEST = datetime(2026, 12, 25, 10, 23, tzinfo=NY)
ORIGIN = (40.7330, -73.7165)
CLARK = "334"
REPORT = {"routes": ["Q43", "F", "N"], "minutes": 104, "walk_km": 1.1,
          "transfers": 2, "fare": 6, "leave": "10:23", "arrive": "12:07", "label": "Fastest"}


def local(epoch):
    return datetime.fromtimestamp(epoch, NY).isoformat()


def summarize(option):
    legs = option["legs"]
    rides = [leg for leg in legs if leg["kind"] == "ride"]
    last = legs[-1]
    disconnected = (last.get("final") and last["from"] != rides[-1]["to"]
                    and (last["from"].get("id"), last["from"].get("bus_stop")) !=
                    (rides[-1]["to"].get("id"), rides[-1]["to"].get("bus_stop")))
    return dict(leave=local(option["leave_at"]), arrive=local(option["arrive_at"]),
                minutes=option["minutes"], walk_m=option["walk_m"], labels=option["labels"],
                routes=[r["route"] for r in rides], paid=[r["fare_paid"] for r in rides],
                total=option["fare"]["total"], disconnected_final_walk=bool(disconnected),
                legs=[{k: v for k, v in leg.items() if k in (
                    "kind", "route", "from", "to", "how", "entrance", "exit", "depart", "arrive")}
                      for leg in legs])


def replay(z):
    from myapp import arrivals, buses, planner, timetable, transit
    day = REQUEST.date()
    table = timetable.Timetable(timetable.compile_gtfs(z))
    bus = buses.current(wait_seconds=60)
    if not bus or not bus.reference_day(day)[1]:
        raise ValueError("Check bundled bus coverage before comparing this date")
    station = transit.station(CLARK)
    destination = (station["lat"], station["lon"])
    result = dict(request=REQUEST.isoformat(), reported=REPORT, services=sorted(active(z, day)),
                  exceptions=[r for r in rows(z, "calendar_dates") if r["date"] == "20261225"])
    choose = planner._choose
    with patch.object(timetable, "current", return_value=table), \
            patch.object(planner, "EXTRA_SEARCH_BUDGET_SECONDS", float("inf")):
        for case, keep in [("station", ""), ("point", ""), ("F_N", "FN"), ("J_Z_A_C", "JZAC")]:
            candidates = []

            def observe(journeys, *args, **kwargs):
                for j in journeys:
                    routes = [p[1].route for p in j["parts"] if p[0] == "ride"]
                    if routes[:1] == ["Q43"]:
                        candidates.append(routes)
                return choose(journeys, *args, **kwargs)

            params = {"goal": CLARK} if case == "station" else {"goal_point": destination}
            if keep:
                params["exclude"] = sorted(set(arrivals.FEED_FOR_ROUTE) - set(keep)) + ["Q36"]
                params["avoid"] = ["rail"]
            with patch.object(planner, "_choose", observe):
                plan = planner.plan_timed(location=ORIGIN, depart=REQUEST, live=False, table=table, **params)
            result[case] = dict(candidates=candidates, options=[
                summarize(o) for o in plan["options"] if o["routes"][:1] == ["Q43"]])
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zip", type=Path)
    args = parser.parse_args()
    if hashlib.sha256(args.zip.read_bytes()).hexdigest() != PIN:
        parser.error("Use the CX-26 pinned schedule")
    os.environ.update(DJANGO_SETTINGS_MODULE="nyctransit.settings", TIMETABLE_DOWNLOAD="0",
                      DATABASE_URL="", OLD_DATABASE_URL="", SQLITE_PATH=":memory:")
    import django
    django.setup()
    with patch("socket.socket.connect", side_effect=AssertionError("offline")), \
            patch("socket.getaddrinfo", side_effect=AssertionError("offline")), zipfile.ZipFile(args.zip) as archive:
        print(json.dumps(replay(archive), indent=2))
