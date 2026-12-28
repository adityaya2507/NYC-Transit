"""Offline probes. Run via manage.py shell in a fresh process."""
import resource
import time
from datetime import datetime
from unittest.mock import patch

from myapp import buses, journey_checks, planner, router, timetable, transit
from myapp.test_bus_feeder_choice import BELLEROSE, CLARK_ST


def memory():
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss


def offline(*args, **kwargs):
    raise AssertionError("offline")


with patch("socket.socket.connect", offline), patch("socket.getaddrinfo", offline):
    print("baseline KiB", memory())
    t = time.perf_counter()
    table = journey_checks.load_timetable()
    print("table", time.perf_counter() - t, memory())
    t = time.perf_counter()
    schedule = buses.current(wait_seconds=60)
    print("bus", time.perf_counter() - t, memory(), len(schedule.patterns))
    south = next(k for k, v in transit._stations().items() if v["name"] == "South Ferry")
    for day, hour, minute in [(12, 8, 0), (16, 21, 29)]:
        moment = datetime(2017, 7, day, hour, minute, tzinfo=timetable.NEW_YORK)
        for ask in [dict(start="360", goal=south, arrive_by=moment),
                    dict(start="360", goal=south, depart=moment),
                    dict(location=BELLEROSE, goal=CLARK_ST, depart=moment)]:
            calls = []
            original = router.raptor

            def timed(*args, **kwargs):
                start = time.perf_counter()
                result = original(*args, **kwargs)
                calls.append(time.perf_counter() - start)
                return result

            with patch.object(router, "raptor", timed), patch.object(timetable, "current", return_value=table):
                t = time.perf_counter()
                result = planner.plan_timed(live=False, table=table, **ask)
                print(day, ask.get("goal"), "arrive_by" in ask, time.perf_counter() - t, len(calls), sum(calls),
                      [(o["routes"], o.get("walk_m"), o.get("fare")) for o in result["options"]], flush=True)
