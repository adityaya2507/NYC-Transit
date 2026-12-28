"""Phase 2: the timetable, time-aware routing, live trains and the feed cache.

Journeys are checked against a real (2017) MTA timetable in testdata/, so these are
the actual trains of that summer: the B doesn't run on weekends, the C doesn't run at
night, the 2/3 run express on Broadway, and so on.
"""
import csv
import dataclasses
import tempfile
import threading
import time
from datetime import date, datetime
from pathlib import Path
from unittest import mock

from django.test import SimpleTestCase, TestCase

from myapp import arrivals, planner, router, timetable, trains
from myapp import transit as tr

FIXTURE = Path(__file__).with_name("testdata") / "timetable_2017.json.gz"
NY = timetable.NEW_YORK
WEEKDAY, SATURDAY, SUNDAY, NEXT_DAY = 12, 15, 16, 13  # July 2017: Wed 12, Sat 15, Sun 16, Thu 13

_table = None


def table():
    global _table
    if _table is None:
        _table = timetable.Timetable(timetable._read(FIXTURE))
    return _table


def at(day, hour, minute=0):
    return datetime(2017, 7, day, hour, minute, tzinfo=NY)


def plan(**kw):
    return planner.plan_timed(table=table(), live=False, **kw)


def rides(option):
    return [leg for leg in option["legs"] if leg["kind"] == "ride"]


def routes(option):
    return [leg["route"] for leg in rides(option)]


class TimetableCompileTests(SimpleTestCase):
    def write_gtfs(self, folder):
        def w(name, rows):
            with open(Path(folder) / name, "w", newline="") as f:
                csv.writer(f).writerows(rows)
        w("trips.txt", [["route_id", "trip_id", "service_id", "trip_headsign", "direction_id", "shape_id"],
                        ["1", "t1", "WKD", "Van Cortlandt", "0", "s"], ["1", "t2", "WKD", "Van Cortlandt", "0", "s"],
                        ["1", "t3", "SAT", "Van Cortlandt", "0", "s"], ["6X", "t4", "WKD", "Pelham", "0", "s"],
                        ["ZZ", "t5", "WKD", "Nowhere", "0", "s"]])
        stop_times = [["trip_id", "arrival_time", "departure_time", "stop_id", "stop_sequence"]]
        clock = lambda m: f"{m // 60:02d}:{m % 60:02d}:00"
        for trip, start in (("t1", 8 * 60), ("t2", 25 * 60 + 10), ("t3", 9 * 60)):
            stop_times += [[trip, clock(start), clock(start), "127N", "1"], [trip, clock(start + 2), clock(start + 2), "126N", "2"],
                           [trip, clock(start + 4), clock(start + 4), "125N", "3"]]
        stop_times += [["t4", "07:00:00", "07:00:00", "631N", "1"], ["t4", "07:03:00", "07:03:00", "630N", "2"]]
        stop_times += [["t5", "07:00:00", "07:00:00", "631N", "1"], ["t5", "07:03:00", "07:03:00", "630N", "2"]]
        w("stop_times.txt", stop_times)
        w("calendar.txt", [["service_id", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday", "start_date", "end_date"],
                           ["WKD", "1", "1", "1", "1", "1", "0", "0", "20260101", "20261231"],
                           ["SAT", "0", "0", "0", "0", "0", "1", "0", "20260101", "20261231"]])
        w("calendar_dates.txt", [["service_id", "date", "exception_type"], ["WKD", "20261225", "2"], ["SAT", "20261225", "1"]])

    def test_compiles_patterns_services_and_holidays(self):
        with tempfile.TemporaryDirectory() as folder:
            self.write_gtfs(folder)
            t = timetable.compile_gtfs(folder)
        by_route = {}
        for p in t["patterns"]:
            by_route.setdefault(p["route"], []).append(p)
        self.assertEqual(len(by_route["1"]), 1)  # t1, t2, t3 share one pattern
        self.assertEqual(sorted(by_route["1"][0]["trips"]["WKD"]), [8 * 3600, 25 * 3600 + 600])
        self.assertIn("6", by_route)  # 6X is shown as the 6
        self.assertNotIn("ZZ", by_route)  # not a subway line
        tt = timetable.Timetable(t)
        self.assertEqual(timetable._active_services(t["services"], date(2026, 12, 25)), {"SAT"})  # Christmas: Saturday service
        self.assertEqual(timetable._active_services(t["services"], date(2026, 12, 24)), {"WKD"})
        # The 1:10 am train belongs to the day before, and shows up after midnight the next day.
        starts = tt.starts_for(date(2026, 12, 23))[tt.patterns.index(by_route["1"][0])]
        self.assertIn(3600 + 600, [s for s in starts if s < 3 * 3600])

    def test_save_and_read_round_trip(self):
        with tempfile.TemporaryDirectory() as folder:
            self.write_gtfs(folder)
            t = timetable.compile_gtfs(folder)
            path = Path(folder) / "t.json.gz"
            timetable.save(t, path)
            self.assertEqual(timetable._read(path)["patterns"], t["patterns"])


class JourneyTests(SimpleTestCase):
    """Twenty-plus journeys across the boroughs on the real 2017 timetable."""

    def check_option(self, option, depart=None):
        times = []
        for leg in rides(option):
            self.assertLessEqual(leg["depart"], leg["arrive"])
            stop_times = [s["time"] for s in leg["stops"]]
            self.assertEqual(stop_times, sorted(stop_times))
            times += [leg["depart"], leg["arrive"]]
        self.assertEqual(times, sorted(times), "rides overlap")
        self.assertLessEqual(option["leave_at"], option["arrive_at"])
        self.assertEqual(option["minutes"], round((option["arrive_at"] - option["leave_at"]) / 60))
        self.assertIsInstance(option["minutes"], int)  # never "31.9 min"
        if depart is not None:
            self.assertGreaterEqual(option["leave_at"], int(depart.timestamp()) - 1)

    def test_brooklyn_to_midtown_weekday(self):
        depart = at(WEEKDAY, 15)
        result = plan(start="174", goal="317", depart=depart)  # Jay St-MetroTech -> Times Sq
        self.assertTrue(result["timed"])
        self.assertTrue(1 <= len(result["options"]) <= tr.MAX_OPTIONS)
        for option in result["options"]:
            self.check_option(option, depart)
        fastest = result["options"][0]
        self.assertIn("fastest", fastest["labels"])
        self.assertEqual(fastest["arrive_at"], min(o["arrive_at"] for o in result["options"]))
        # The A to 42 St-Port Authority and the passage inside the station beats changing trains (BUG-47)...
        self.assertEqual((routes(fastest), fastest["legs"][-1]["how"]), (["A"], tr.WALK_INSIDE))
        direct_r = [o for o in result["options"] if routes(o) == ["R"]]  # ...and the R needs no walk at all
        self.assertTrue(direct_r and "least_walking" in direct_r[0]["labels"])

    def test_bronx_to_coney_island_rush_hour(self):
        result = plan(start="360", goal="58", depart=at(WEEKDAY, 17, 30))
        for option in result["options"]:
            self.check_option(option)
        self.assertEqual(routes(result["options"][0])[0], "6")

    def test_queens_to_brooklyn(self):
        result = plan(start="447", goal="174", depart=at(WEEKDAY, 12))  # Flushing -> Jay St
        self.assertEqual(routes(result["options"][0])[0], "7")
        self.assertIn("F", routes(result["options"][0]))

    def test_arrive_by_leaves_as_late_as_possible(self):
        deadline = at(NEXT_DAY, 9)
        result = plan(start="310", goal="333", arrive_by=deadline)  # 96 St (1) -> Wall St
        best = result["options"][0]
        self.assertLessEqual(best["arrive_at"], int(deadline.timestamp()))
        later = plan(start="310", goal="333", depart=datetime.fromtimestamp(best["leave_at"] + 5 * 60, NY))
        self.assertGreater(later["options"][0]["arrive_at"], int(deadline.timestamp()))

    def test_express_beats_local(self):
        result = plan(start="310", goal="333", depart=at(WEEKDAY, 10))
        self.assertIn(routes(result["options"][0])[0], {"2", "3"})  # not the 1 local

    def test_queens_to_grand_central(self):
        result = plan(start="278", goal="402", depart=at(WEEKDAY, 8))
        self.assertTrue(result["options"])
        self.assertIn("E", routes(result["options"][0]))

    def test_bronx_to_brooklyn_one_seat(self):
        result = plan(start="382", goal="338", depart=at(WEEKDAY, 18))  # Fordham Rd (4) -> Atlantic Av
        self.assertIn(["4"], [routes(o) for o in result["options"]])

    def test_williamsburg_to_long_island_city(self):
        result = plan(start="120", goal="281", depart=at(WEEKDAY, 10))  # Bedford Av -> Court Sq
        self.assertEqual(routes(result["options"][0]), ["L", "G"])
        walks = [leg for leg in result["options"][0]["legs"] if leg["kind"] == "walk"]
        self.assertTrue(walks and walks[0]["how"] in (tr.WALK_INSIDE, tr.WALK_OUTSIDE))

    def test_longest_one_seat_ride(self):
        result = plan(start="209", goal="143", depart=at(WEEKDAY, 11))  # Far Rockaway -> Inwood
        self.assertEqual(routes(result["options"][0]), ["A"])
        self.assertGreater(result["options"][0]["minutes"], 80)

    def test_late_night_has_no_c_train(self):
        result = plan(start="169", goal="157", depart=at(NEXT_DAY, 3))  # Canal St (ACE) -> 96 St (B/C)
        for option in result["options"]:
            self.assertNotIn("C", routes(option))
            self.assertNotIn("B", routes(option))

    def test_late_night_queens_to_bay_ridge(self):
        result = plan(start="1", goal="39", depart=at(NEXT_DAY, 2, 30))
        self.assertTrue(result["options"])
        for option in result["options"]:
            self.check_option(option)
            self.assertNotIn("W", routes(option))  # no W at night

    def test_weekend_has_no_b_train(self):
        result = plan(start="382", goal="338", depart=at(SATURDAY, 14))
        for option in result["options"]:
            self.assertNotIn("B", routes(option))

    def test_saturday_bronx_to_brooklyn_with_change(self):
        result = plan(start="378", goal="128", depart=at(SATURDAY, 14))  # Woodlawn -> Myrtle-Wyckoff
        self.assertGreaterEqual(result["options"][0]["transfers"], 1)

    def test_sunday_morning(self):
        result = plan(start="463", goal="7", depart=at(SUNDAY, 7))  # Hunters Point -> Lexington/59
        self.assertTrue(result["options"])
        self.assertEqual(routes(result["options"][0])[0], "7")

    def test_crosses_midnight(self):
        result = plan(start="360", goal="209", depart=at(SUNDAY, 23, 30))
        option = result["options"][0]
        self.check_option(option)
        self.assertGreater(option["arrive_at"], int(at(SUNDAY + 1, 0).timestamp()))

    def test_same_station_and_same_complex(self):
        self.assertEqual(plan(start="317", goal="317", depart=at(WEEKDAY, 13))["options"], [])
        self.assertTrue(plan(start="317", goal="11", depart=at(WEEKDAY, 13))["same_place"])

    def test_unknown_station(self):
        self.assertIsNone(plan(start="XYZ", goal="317", depart=at(WEEKDAY, 13)))

    def test_from_an_address_to_a_landmark(self):
        result = plan(location=(40.6947, -73.9830), start_name="NYU Tandon", goal_point=(40.7794, -73.9632),
                      goal_name="Met Museum", depart=at(WEEKDAY, 9))
        legs = result["options"][0]["legs"]
        self.assertEqual(legs[0]["kind"], "walk")
        self.assertEqual(legs[-1]["kind"], "walk")
        self.assertTrue(legs[-1]["final"])
        self.assertEqual(legs[-1]["to"]["name"], "Met Museum")

    def test_too_far_from_any_station(self):
        result = plan(location=(40.735, -74.17), goal="317", depart=at(WEEKDAY, 9))
        self.assertEqual(result["options"], [])

    def test_blocked_lines_are_avoided(self):
        result = plan(start="174", goal="317", depart=at(WEEKDAY, 15), exclude=["A", "C", "F"])
        for option in result["options"]:
            self.assertFalse({"A", "C", "F"} & set(routes(option)))

    def test_step_free_only_uses_accessible_stations(self):
        with mock.patch("myapp.planner._blocked_stations", return_value=({"402"}, True)):
            result = plan(start="174", goal="317", depart=at(WEEKDAY, 15), step_free=True)
        self.assertTrue(result["options"])
        for option in result["options"]:
            for leg in rides(option):
                for sid in (leg["from"]["id"], leg["to"]["id"]):
                    self.assertTrue(tr.is_step_free(sid), sid)
                    self.assertNotEqual(sid, "402")  # its elevator is out
            # CL-12: "step_free" only when verified; Jay St has no elevator entrance in our data
            # and the label must match the grade exactly (never both, never the wrong one)
            status = option["accessibility"]["status"]
            self.assertIn(status, ("verified", "unverified"))
            labels = set(option["labels"])
            expected = "step_free" if status == "verified" else "step_free_unverified"
            other = "step_free_unverified" if status == "verified" else "step_free"
            self.assertIn(expected, labels)
            self.assertNotIn(other, labels)

    def test_elevator_outage_blocks_a_station(self):
        with mock.patch("myapp.planner._blocked_stations", return_value=({"317", "11", "467", "468"}, True)):
            result = plan(start="174", goal="317", depart=at(WEEKDAY, 15), step_free=True)
        self.assertIn("Times Sq-42 St", result["not_step_free"])

    def test_prefer_a_line(self):
        result = plan(start="338", goal="317", depart=at(WEEKDAY, 15), prefer="Q")
        self.assertIn("Q", routes(result["options"][0]))

    def test_suspended_line_is_skipped_and_disruptions_avoided(self):
        result = plan(start="174", goal="317", depart=at(WEEKDAY, 15), problems={"F": "Delays", "A": "Suspended"})
        for option in result["options"]:
            self.assertNotIn("A", routes(option))
        labelled = [o for o in result["options"] if "avoids_disruptions" in o["labels"]]
        if any("F" in routes(o) for o in result["options"][:1]):
            self.assertTrue(labelled)
            self.assertNotIn("F", routes(labelled[0]))

    def test_transfers_say_how(self):
        result = plan(start="360", goal="58", depart=at(WEEKDAY, 17, 30))
        changes = [leg for o in result["options"] for leg in o["legs"] if leg["kind"] == "transfer"]
        self.assertTrue(changes)
        for leg in changes:
            self.assertIn(leg["how"], (tr.SAME_PLATFORM, tr.OTHER_PLATFORM))
            self.assertGreaterEqual(leg["minutes"], 0)
            self.assertLessEqual(leg["change_minutes"], leg["minutes"])
        # CL-22: the change on its own, so navigation knows how late you can be and still make it
        # (nothing more once a walk between platforms has already been counted).
        for legs in (o["legs"] for o in result["options"]):
            for before, leg in zip(legs, legs[1:]):
                if leg["kind"] == "transfer":
                    self.assertEqual(leg["change_minutes"] == 0, before["kind"] == "walk", (before["kind"], leg))
        self.assertTrue(any(leg["change_minutes"] < leg["minutes"] for leg in changes))  # some have time to spare

    def test_change_after_a_walk_and_a_passage(self):
        # CL-29: a change with a shown walk and a hidden passage (one station under two ids), in
        # either order. You're ready once both are done, and nothing more is needed after that.
        captured = []
        real_legs = planner._legs
        with mock.patch.object(planner, "_legs", side_effect=lambda j, ctx, *a, **k: captured.append((j, ctx, a, k)) or real_legs(j, ctx, *a, **k)):
            plan(start="360", goal="58", depart=at(WEEKDAY, 17, 30))
        j, ctx, args, kwargs = next(c for c in captured if sum(p[0] == "ride" for p in c[0]["parts"]) >= 2)
        parts = [p for p in j["parts"] if p[0] != "walk"]
        x = next(n for n, p in enumerate(parts) if p[0] == "ride" and n > 1)
        first, second = parts[x - 1], parts[x]
        arrive = first[1].starts[first[2]] + first[1].offsets[first[4]]
        depart = second[1].starts[second[2]] + second[1].offsets[second[3]]
        here = first[1].stops[first[4]]
        other = next(s for s in ("317", "174", "58", "360") if not tr.same_complex(here, s) and s != here)
        walk_s, passage_s = 60, 120
        depart = max(depart, arrive + walk_s + passage_s + 300)
        shifted = second[1].starts[:]
        shifted[second[2]] = depart - second[1].offsets[second[3]]
        ride = dataclasses.replace(second[1], starts=shifted)
        walk_first = [("walk", here, other, arrive, arrive + walk_s, False),
                      ("walk", other, other, arrive + walk_s, arrive + walk_s + passage_s, True)]
        passage_first = [("walk", here, here, arrive, arrive + passage_s, True),
                         ("walk", here, other, arrive + passage_s, arrive + passage_s + walk_s, False)]
        for walks in (walk_first, passage_first):
            j2 = dict(j, parts=parts[:x] + walks + [(second[0], ride) + tuple(second[2:])] + parts[x + 1:])
            legs = real_legs(j2, ctx, *args, **kwargs)
            change = next(leg for leg in legs if leg["kind"] == "transfer")
            ready = arrive + walk_s + passage_s
            self.assertEqual(change["change_minutes"], 0, (walks, change))
            self.assertEqual(change["minutes"], round((depart - ready) / 60, 1), (walks, change))

    def test_exits_for_the_last_station(self):
        result = plan(start="174", goal="317", depart=at(WEEKDAY, 15))
        self.assertTrue(result["options"][0]["exits"])

    def test_out_of_date_timetable_falls_back(self):
        self.assertIsNone(planner.plan_timed(table=table(), live=False, start="174", goal="317",
                                             depart=datetime(2030, 1, 2, 9, tzinfo=NY)))


class RouteRealismSweep(SimpleTestCase):
    """Many random trips at different times: every option must be something a rider could do."""

    MAX_SUBWAY_KMH = 90  # no subway segment is faster than this, even express

    def sweep_pairs(self, count, seed, step_free=False):
        import random

        rnd = random.Random(seed)
        ids = sorted(st["id"] for st in tr.catalog()["stations"] if not step_free or tr.is_step_free(st["id"]))
        return [tuple(rnd.sample(ids, 2)) for _ in range(count)]

    @staticmethod
    def km_between(a, b):
        import math

        sa, sb = tr.station(a), tr.station(b)
        if not (sa and sb and "lat" in sa and "lat" in sb):
            return None
        dlat, dlon = math.radians(sb["lat"] - sa["lat"]), math.radians(sb["lon"] - sa["lon"])
        h = math.sin(dlat / 2) ** 2 + math.cos(math.radians(sa["lat"])) * math.cos(math.radians(sb["lat"])) * math.sin(dlon / 2) ** 2
        return 6371 * 2 * math.asin(math.sqrt(h))

    def check_realistic(self, option, step_free=False):
        legs = option["legs"]
        previous_ride = None
        for i, leg in enumerate(legs):
            if leg["kind"] != "ride":
                continue
            self.assertGreaterEqual(len(leg["stops"]), 2)
            self.assertLess(leg["depart"], leg["arrive"])
            minutes = (leg["arrive"] - leg["depart"]) / 60
            km = self.km_between(leg["from"]["id"], leg["to"]["id"])
            if km is not None and minutes > 0:
                self.assertLessEqual(km / (minutes / 60), self.MAX_SUBWAY_KMH, f"{leg['route']} {leg['from']['name']} -> {leg['to']['name']}")
            if previous_ride is not None:
                # a change of trains takes the time the MTA gives for that station (CL-18)
                needed = tr.change_seconds(leg["from"]["id"], previous_ride["direction"] == leg["direction"])
                self.assertGreaterEqual(leg["depart"], previous_ride["arrive"] + needed - 1
                                        if previous_ride["to"]["id"] == leg["from"]["id"] else previous_ride["arrive"])
                between = legs[legs.index(previous_ride) + 1:i]
                if previous_ride["to"]["id"] != leg["from"]["id"]:
                    self.assertTrue(between, "a change between stations needs a walk")
            if step_free:
                for sid in (leg["from"]["id"], leg["to"]["id"]):
                    self.assertTrue(tr.is_step_free(sid), sid)
            previous_ride = leg

    def test_random_trips_are_realistic(self):
        moments = [at(WEEKDAY, 8, 15), at(SATURDAY, 14), at(SUNDAY, 2, 30)]  # rush hour, weekend, late night
        checked = 0
        for n, (a, b) in enumerate(self.sweep_pairs(40, seed=2017)):
            depart = moments[n % len(moments)]
            result = plan(start=a, goal=b, depart=depart)
            if not result or not result.get("options"):
                continue
            for option in result["options"]:
                JourneyTests.check_option(self, option, depart)
                self.check_realistic(option)
                checked += 1
        self.assertGreater(checked, 40)

    def test_step_free_never_uses_an_inaccessible_platform_of_a_chosen_station(self):
        # 14 St-Union Sq: L (117) and N/Q/R/W (15) have elevators, 4/5/6 (406) doesn't.
        self.assertFalse(tr.is_step_free("406"))
        with mock.patch("myapp.planner._blocked_stations", return_value=(set(), True)):
            for start, goal in (("117", "402"), ("402", "15"), ("15", "317")):
                result = plan(start=start, goal=goal, depart=at(WEEKDAY, 12), step_free=True)
                for option in result["options"]:
                    self.assertNotIn("406", [s for leg in rides(option) for s in (leg["from"]["id"], leg["to"]["id"])])
        legacy = tr.plan_trip(start="117", goal="402", step_free=True)
        for option in legacy["options"]:
            self.assertNotIn("406", [s for leg in rides(option) for s in (leg["from"]["id"], leg["to"]["id"])])

    def test_random_step_free_trips(self):
        checked = 0
        for a, b in self.sweep_pairs(15, seed=11, step_free=True):
            with mock.patch("myapp.planner._blocked_stations", return_value=(set(), True)):
                result = plan(start=a, goal=b, depart=at(WEEKDAY, 12), step_free=True)
            for option in (result or {}).get("options", []):
                self.check_realistic(option, step_free=True)
                checked += 1
        self.assertGreater(checked, 5)


class ReconstructionTerminatesTests(SimpleTestCase):
    """Regression: with some hash seeds (set iteration orders) two stations in one complex
    became each other's walk parent and rebuilding the journey looped forever. That froze the
    request until gunicorn killed the worker. Run the trip that hung under several seeds."""

    def test_trip_that_used_to_hang(self):
        import os
        import subprocess
        import sys

        code = (
            "import django, os; os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'nyctransit.settings'); django.setup()\n"
            "from datetime import datetime\n"
            "from myapp import planner, timetable\n"
            "from myapp.test_phase2 import table\n"
            "r = planner.plan_timed(start='128', goal='40', depart=datetime(2017, 7, 12, 8, 15, tzinfo=timetable.NEW_YORK), table=table(), live=False)\n"
            "assert r['options']\n"
            "for o in r['options']:\n"
            "    kinds = [leg['kind'] for leg in o['legs']]\n"
            "    assert kinds.count('ride') >= 1, kinds\n"
            "print('ok')\n"
        )
        root = Path(__file__).resolve().parents[1]
        for seed in ("0", "2", "3", "7"):
            env = {**os.environ, "PYTHONHASHSEED": seed}
            done = subprocess.run([sys.executable, "-c", code], cwd=root, env=env, capture_output=True, text=True, timeout=60)
            self.assertEqual(done.returncode, 0, f"seed {seed}: {done.stderr[-800:]}")
            self.assertIn("ok", done.stdout)


class LiveTripTests(SimpleTestCase):
    def test_live_train_replaces_the_schedule(self):
        day = date(2017, 7, WEEKDAY)
        nine = 9 * 3600
        # A live R train at Jay St at 9:00:30 reaching Court St a minute later; the schedule for
        # R trains that started before 9:00 is dropped.
        live = [{"route": "R", "dir": "N", "stops": ["25", "26"], "times": [nine + 30, nine + 90], "headsign": "Forest Hills"}]
        routes_ = router.build_routes(table(), day, live, {("R", "N"): nine})
        live_routes = [r for r in routes_ if r.live]
        self.assertEqual(len(live_routes), 1)
        serving = router.index_routes(routes_)
        found = router.raptor(routes_, serving, tr._graph()[2], [("25", 0)], {"26": 0}, nine,
                              router.Options(allowed=lambda r: r == "R"))
        ride = next(p for p in found[0]["parts"] if p[0] == "ride")
        self.assertTrue(ride[1].live)
        self.assertEqual(found[0]["arrive"], nine + 90)


def _trip(now, **extra):
    trip = {"id": "084850_1..N03R", "route": "1", "dir": "N", "origin": 8 * 3600, "date": "20171212",
            "stops": [("127N", now + 60, now + 60), ("125N", now + 180, now + 180), ("124N", now + 240, now + 240)],
            "last": "124"}
    trip.update(extra)
    return trip


class TrainPositionTests(SimpleTestCase):
    by_gtfs = {g: s["id"] for s in tr.catalog()["stations"] for g in s["gtfs_stop_ids"]}

    def test_moving_between_stations(self):
        now = 1_800_000_000
        train = trains.estimate(_trip(now), {"stop": "127N", "status": 2, "at": now}, self.by_gtfs, now)
        self.assertEqual(train["status"], "moving")
        self.assertEqual(train["next"]["name"], tr.station_name(self.by_gtfs["127"]))
        self.assertLess(train["leave"], now + 1)
        self.assertEqual(train["reach"], now + 60)
        self.assertGreaterEqual(len(train["path"]), 2)
        self.assertEqual(len(train["upcoming"]), 3)

    def test_stopped_at_a_station(self):
        now = 1_800_000_000
        trip = _trip(now, stops=[("127N", now - 5, now + 20), ("125N", now + 180, now + 180)])
        train = trains.estimate(trip, {"stop": "127N", "status": trains.STOPPED_AT, "at": now}, self.by_gtfs, now)
        self.assertEqual(train["status"], "at_station")
        self.assertEqual(len(train["path"]), 1)

    def test_train_not_sent_out_yet_is_hidden(self):
        now = 1_800_000_000
        trip = _trip(now, stops=[("101N", now + 3600, now + 3600), ("103N", now + 3700, now + 3700)])
        self.assertIsNone(trains.estimate(trip, None, self.by_gtfs, now))

    def test_stale_feeds_are_marked_and_old_ones_dropped(self):
        now = time.time()
        data = {"trips": [_trip(int(now))], "vehicles": {}, "index": {}, "timestamp": int(now) - 5 * 60}
        with mock.patch("myapp.arrivals.feed_data", return_value=data):
            result = trains.all_trains(now=now, routes=["1"])
        self.assertTrue(result["trains"] and all(t["stale"] for t in result["trains"]))
        data["timestamp"] = int(now) - 20 * 60
        with mock.patch("myapp.arrivals.feed_data", return_value=data):
            self.assertEqual(trains.all_trains(now=now, routes=["1"])["trains"], [])


class TrainsPayloadTests(SimpleTestCase):
    """The map asks only for trains in view, with track detail to match the zoom."""

    def test_simplify_keeps_ends_and_shape(self):
        straight = [[40.0 + i * 0.001, -73.9] for i in range(20)]
        self.assertEqual(trains.simplify(straight, 0.0001), [straight[0], straight[-1]])
        bend = [[40.0, -73.9], [40.001, -73.9], [40.002, -73.9], [40.002, -73.899], [40.002, -73.898]]
        out = trains.simplify(bend, 0.0001)
        self.assertEqual(out[0], bend[0])
        self.assertEqual(out[-1], bend[-1])
        self.assertIn([40.002, -73.9], out)  # the corner survives
        self.assertEqual(trains.simplify(bend, 0), bend)

    def test_bbox_and_tolerance_from_the_api(self):
        now = int(time.time())
        data = {"trips": [_trip(now)], "vehicles": {}, "index": {}, "timestamp": now}
        with mock.patch("myapp.arrivals.feed_data", return_value=data):
            everything = self.client.get("/api/trains/", {"routes": "1"}).json()["trains"]
            self.assertTrue(everything)
            lat, lon = everything[0]["path"][0]
            inside = self.client.get("/api/trains/", {"routes": "1", "bbox": f"{lat - .01},{lon - .01},{lat + .01},{lon + .01}"}).json()
            outside = self.client.get("/api/trains/", {"routes": "1", "bbox": "40.50,-74.25,40.51,-74.24"}).json()
            junk = self.client.get("/api/trains/", {"routes": "1", "bbox": "x", "tol": "nope"}).json()
        self.assertEqual(len(inside["trains"]), len(everything))
        self.assertEqual(outside["trains"], [])
        self.assertEqual(len(junk["trains"]), len(everything))  # bad parameters are ignored


class FeedCacheTests(SimpleTestCase):
    def setUp(self):
        arrivals._cache.clear()
        arrivals._failed.clear()

    def tearDown(self):
        arrivals._cache.clear()
        arrivals._failed.clear()

    def test_many_requests_share_one_download(self):
        calls = []

        def slow(feed):
            calls.append(feed)
            time.sleep(0.2)
            return b""

        with mock.patch("myapp.arrivals.fetch_feed", side_effect=slow):
            threads = [threading.Thread(target=arrivals.feed_data, args=("nyct%2Fgtfs-g",)) for _ in range(6)]
            [t.start() for t in threads]
            [t.join() for t in threads]
        self.assertEqual(len(calls), 1)

    def test_slightly_old_copy_is_served_while_refreshing(self):
        old = {"index": {}, "trips": [], "vehicles": {}, "timestamp": 1}
        arrivals._cache["nyct%2Fgtfs-g"] = (time.time() - 60, old)
        with mock.patch("myapp.arrivals.fetch_feed", side_effect=OSError("down")):
            self.assertIs(arrivals.feed_data("nyct%2Fgtfs-g"), old)

    def test_failure_with_nothing_cached_raises(self):
        with mock.patch("myapp.arrivals.fetch_feed", side_effect=OSError("down")):
            with self.assertRaises(OSError):
                arrivals.feed_data("nyct%2Fgtfs-g")


class TripApiTests(TestCase):
    def test_uses_the_timetable_when_loaded(self):
        with mock.patch("myapp.timetable.current", return_value=table()), \
             mock.patch("myapp.planner.datetime") as fake:
            fake.now.return_value = at(WEEKDAY, 15)
            response = self.client.get("/api/trip/", {"from": "174", "to": "317", "depart": int(at(WEEKDAY, 15).timestamp())})
        data = response.json()
        self.assertEqual(data["basis"], "timetable")
        self.assertTrue(data["timed"])
        self.assertIsInstance(data["options"][0]["leave_at"], int)

    def test_falls_back_to_typical_times(self):
        with mock.patch("myapp.timetable.current", return_value=None):
            data = self.client.get("/api/trip/", {"from": "174", "to": "317"}).json()
        self.assertEqual(data["basis"], "typical")
        self.assertFalse(data["timed"])
        self.assertTrue(all(isinstance(o["minutes"], int) for o in data["options"]))

    def test_engine_error_falls_back(self):
        with mock.patch("myapp.planner.plan_timed", side_effect=RuntimeError("boom")):
            data = self.client.get("/api/trip/", {"from": "174", "to": "317"}).json()
        self.assertEqual(data["basis"], "typical")

    def test_health(self):
        # Health reads only the cache now (A2-18): an empty cache and no background download, so nothing goes online
        with mock.patch("myapp.arrivals.feed_data", side_effect=OSError("down")), \
                mock.patch("myapp.arrivals._cache", {}), \
                mock.patch("myapp.arrivals.refresh_in_background", return_value=False):
            response = self.client.get("/api/health/")
        data = response.json()
        self.assertEqual(response.status_code, 200)
        self.assertIn("timetable", data)
        self.assertIn("feed_ages", data)
        self.assertTrue(all(v is None for v in data["feed_ages"].values()))  # feeds down: no ages, no crash
        self.assertTrue(data["database"]["ok"])
        self.assertEqual(data["database"]["provider"], "sqlite")
        self.assertFalse(data["database"]["old_database_configured"])
        self.assertEqual(response["Cache-Control"], "no-store")

    def test_security_headers_and_compression(self):
        page = self.client.get("/")
        self.assertIn("default-src 'self'", page["Content-Security-Policy"])
        self.assertIn("geolocation=(self)", page["Permissions-Policy"])
        self.assertEqual(page["Cross-Origin-Opener-Policy"], "same-origin-allow-popups")
        report = self.client.post("/api/csp-report/", data='{"csp-report": {"violated-directive": "img-src", "blocked-uri": "https://x.test/a.png"}}',
                                  content_type="application/csp-report")
        self.assertEqual(report.status_code, 204)
        self.assertEqual(self.client.get("/api/csp-report/").status_code, 405)
        stations = self.client.get("/api/stations/", HTTP_ACCEPT_ENCODING="gzip")
        self.assertEqual(stations["Content-Encoding"], "gzip")

    def test_trains_api_when_feeds_are_down(self):
        with mock.patch("myapp.arrivals.feed_data", side_effect=OSError("down")):
            data = self.client.get("/api/trains/").json()
        self.assertEqual(data["trains"], [])
        self.assertTrue(data["estimated"])

    def test_trains_api_never_fetches_railroad_feeds(self):
        """The live-train map is subway only: the LIRR and Metro-North feeds aren't downloaded
        for it, and don't count in its feed status."""
        with mock.patch("myapp.arrivals.feed_data", side_effect=OSError("down")) as feed_data:
            data = self.client.get("/api/trains/").json()
        fetched = {call.args[0] for call in feed_data.call_args_list}
        self.assertTrue(fetched)
        self.assertNotIn(arrivals.MNR_FEED, fetched)
        self.assertNotIn(arrivals.LIRR_FEED, fetched)
        self.assertFalse(set(arrivals.RAIL_FEEDS) & set(data["feeds"]))


class StripMapTests(SimpleTestCase):
    """The Stops page's strip maps: when each line stops where, transfers, accessibility."""

    def setUp(self):
        from datetime import date

        self.table = table()
        self.real_reference_days = tr._reference_days
        mock.patch.object(tr, "_reference_days", lambda tb, today=None: self.real_reference_days(tb, date(2017, 7, 10))).start()
        mock.patch.dict(timetable._state, {"table": self.table}).start()
        self.addCleanup(mock.patch.stopall)
        tr._strip_map.cache_clear()

    def by_name(self, route):
        data = tr.strip_map(route)
        return data, {s["name"]: s for s in data["stops"] + [x for b in data["branches"] for x in b["stops"]]}

    def test_service_times_follow_the_timetable(self):
        z, _ = self.by_name("Z")
        self.assertTrue(z["service_known"])
        self.assertEqual({s["service"] for s in z["stops"]}, {tr.SERVICE_RUSH})  # the Z runs rush hours only
        six, _ = self.by_name("6")
        self.assertEqual({s["service"] for s in six["stops"]}, {tr.SERVICE_ALL})

    def test_transfers_accessibility_and_ends(self):
        data, stops = self.by_name("2")
        park = stops["Park Place"]
        self.assertIn("Chambers St", park["joined"])  # in-station passage to the A/C/E
        self.assertTrue({"A", "C", "E"} <= set(park["transfers"]))
        self.assertNotIn("2", park["transfers"])
        self.assertEqual(stops["Times Sq-42 St"]["ada"], "full")
        self.assertTrue(stops["Wakefield-241 St"]["terminal"])
        self.assertFalse(stops["96 St"]["terminal"])
        self.assertTrue(all(s["outage_names"] for s in data["stops"]))

    def test_api_caches_briefly_until_the_timetable_is_loaded(self):
        with mock.patch.dict(timetable._state, {"table": None}):
            tr._strip_map.cache_clear()
            response = self.client.get("/api/line/2/")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["service_known"])
        self.assertEqual(response["Cache-Control"], "public, max-age=60")
        tr._strip_map.cache_clear()
        response = self.client.get("/api/line/2/")
        self.assertTrue(response.json()["service_known"])
        self.assertEqual(response["Cache-Control"], "public, max-age=3600")
