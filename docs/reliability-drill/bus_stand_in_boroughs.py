import os, sys, socket
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "nyctransit.settings"); sys.path.insert(0, os.getcwd())
socket.socket.connect = lambda *a, **k: (_ for _ in ()).throw(OSError("network blocked"))
import django; django.setup()
from datetime import datetime, date
from unittest import mock
from myapp import planner, timetable, journey_checks, buses, transit as tr
table = journey_checks.load_timetable(); B = buses.load()
print("bundled covers", B.first, B.last)
for d in ("2027-01-02", "2027-01-03", "2027-01-04", "2027-01-06", "2027-01-09", "2027-01-10"):
    day = date.fromisoformat(d); ref, exact = B.reference_day(day)
    print(" ", d, day.strftime("%a"), "->", ref, "exact" if exact else "stand-in", len(B.services_on(day)), "services;", buses.coverage(B.last, day))
TRIPS = {"Bronx: Co-op City -> Pelham Bay Pk": ((40.8743, -73.8296), "BX"), "Queens: Bellerose -> Clark St": ((40.7280, -73.7110), "Q"),
         "Brooklyn: Gerritsen Beach -> Kings Hwy": ((40.5890, -73.9260), "B"), "Staten Is: Tottenville -> St George": ((40.5100, -74.2400), "S"),
         "Manhattan: Stuy Town E 20 St -> 14 St": ((40.7320, -73.9760), "M")}
goals = {"BX": (40.8526, -73.8282), "Q": (40.6975, -73.9930), "B": (40.6090, -73.9570), "S": (40.6437, -74.0736), "M": (40.7378, -73.9965)}
with mock.patch("myapp.buses.current", return_value=B), mock.patch("myapp.timetable.current", return_value=table):
    for name, (start, k) in TRIPS.items():
        r = planner.plan_timed(location=start, goal_point=goals[k], depart=datetime(2017, 7, 12, 9, 0, tzinfo=timetable.NEW_YORK), table=table, live=False)
        opts = (r or {}).get("options", [])
        bus_opts = [o for o in opts if o.get("bus")]
        print(name, len(opts), "options;", len(bus_opts), "with buses; all bus options flagged outdated:", bool(bus_opts) and all(o.get("bus_schedule_outdated") for o in bus_opts),
              [[l.get("route") for l in o["legs"] if l["kind"] == "ride"] for o in opts[:2]])
