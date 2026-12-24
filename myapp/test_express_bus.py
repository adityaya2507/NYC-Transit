"""IN-10: express buses (BM, BxM, QM, SIM, X) in trip planning, priced at the express fare, with a
regular-fare choice kept beside them. Same harness as test_routing_matrix (2017 subway timetable,
bundled bus schedule, no live data)."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from django.test import SimpleTestCase

from myapp import buses, fares, planner, timetable

FIXTURE = Path(__file__).with_name("testdata") / "timetable_2017.json.gz"
NY = timetable.NEW_YORK
SI_MALL = (40.5822, -74.1686)
TIMES_SQ = (40.7580, -73.9855)


def rides(option):
    return [leg for leg in option["legs"] if leg["kind"] == "ride"]


def uses_express(option):
    return any(leg.get("mode") == "bus" and buses.is_express(leg["route"]) for leg in rides(option))


class Harness(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = timetable.Timetable(timetable._read(FIXTURE))
        buses.current(wait_seconds=60)

    def plan(self, a, b, **kw):
        when = datetime(2017, 7, 12, 7, 30, tzinfo=NY)  # a Wednesday, morning rush
        with patch("myapp.timetable.current", return_value=self.table), \
                patch.object(timetable, "downloads_allowed", return_value=False):
            return planner.plan_timed(location=a, goal_point=b, start_name="a", goal_name="b", depart=when, live=False,
                                      table=self.table, **kw)


class ExpressBusTests(Harness):

    def test_staten_island_to_midtown_offers_an_express_bus_and_a_regular_fare_trip(self):
        options = self.plan(SI_MALL, TIMES_SQ)["options"]
        express = [o for o in options if uses_express(o)]
        self.assertTrue(express, [o["routes"] for o in options])
        self.assertGreaterEqual(express[0]["fare"]["total"], fares.EXPRESS)
        self.assertTrue(any(not uses_express(o) for o in options), "a regular-fare choice should stay")

    def test_avoiding_buses_avoids_express_buses(self):
        options = self.plan(SI_MALL, TIMES_SQ, avoid=("bus",))["options"]
        self.assertFalse(any(uses_express(o) for o in options))

    def test_express_patterns_have_their_own_quota(self):
        self.assertLess(planner.MAX_EXPRESS_PATTERNS_PER_END, planner.MAX_BUS_PATTERNS_PER_END)


BAY_RIDGE_77 = (40.6293, -74.0255)
FRESH_MEADOWS = (40.7347, -73.7820)
FIFTH_AV_42 = (40.7536, -73.9810)
WALL_ST = (40.7068, -74.0090)


class ExpressPricingTests(Harness):
    """Review of #50: a second express fare has to buy a real saving, and an express bus leads only with a clear one."""

    def test_option_one_never_pays_two_express_fares_for_a_few_minutes(self):
        options = self.plan(SI_MALL, TIMES_SQ)["options"]
        first = options[0]
        self.assertLessEqual(sum(1 for leg in rides(first) if leg.get("mode") == "bus" and buses.is_express(leg["route"])), 1,
                             [o["routes"] for o in options])

    def test_no_option_changes_buses_at_a_stop_in_new_jersey(self):
        for option in self.plan(SI_MALL, TIMES_SQ)["options"]:
            for leg in rides(option):
                for end in (leg["from"], leg["to"]):
                    self.assertNotIn("n.j.", (end.get("name") or "").lower(), option["routes"])

    def test_an_express_bus_leads_only_when_it_saves_enough(self):
        # Fresh Meadows -> 5 Av/42 St: the QM35 is 6 minutes quicker than Q45 -> F, not the 10 it must be.
        options = self.plan(FRESH_MEADOWS, FIFTH_AV_42)["options"]
        self.assertFalse(uses_express(options[0]), [o["routes"] for o in options])
        self.assertTrue(any(uses_express(o) for o in options), "the express stays as the alternative")
        with patch.object(planner, "EXPRESS_MIN_SAVING_SECONDS", 0):  # with no bar, the quickest (express) leads
            self.assertTrue(uses_express(self.plan(FRESH_MEADOWS, FIFTH_AV_42)["options"][0]))

    def test_no_express_bus_is_boarded_or_left_where_it_doesnt_stop(self):
        # Bay Ridge -> Wall St used to board the SIM5 on the Gowanus Expressway (a timing point: no pickup).
        schedule = buses.current()
        for a, b in ((BAY_RIDGE_77, WALL_ST), (SI_MALL, TIMES_SQ), (FRESH_MEADOWS, FIFTH_AV_42)):
            for option in self.plan(a, b)["options"]:
                for leg in rides(option):
                    if leg.get("mode") != "bus" or not buses.is_express(leg["route"]):
                        continue
                    for end, flags in ((leg["from"], "no_pickup"), (leg["to"], "no_dropoff")):
                        stop = end.get("bus_stop")
                        blocked = [p for p in schedule.patterns if p.route == leg["route"] and stop in list(p.stops)
                                   and all(i in getattr(p, flags) for i, s in enumerate(p.stops) if s == stop)]
                        served = [p for p in schedule.patterns if p.route == leg["route"] and stop in list(p.stops)]
                        self.assertLess(len(blocked), len(served) or 1, f"{leg['route']} {flags} at {end.get('name')}")

class BoardingFlagTests(SimpleTestCase):
    """Review of #50: GTFS pickup_type / drop_off_type are honoured (MTA express buses use them at almost
    every stop; the NJ Turnpike timing points have neither)."""

    @staticmethod
    def feed(flags):
        import io
        import zipfile
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as zf:
            zf.writestr("routes.txt", "route_id,route_short_name\nR1,SIM99\n")
            zf.writestr("trips.txt", "route_id,service_id,trip_id,direction_id,trip_headsign\nR1,WK,T1,0,MIDTOWN\n")
            zf.writestr("stops.txt", "stop_id,stop_name,stop_lat,stop_lon\n"
                        "A,ELTINGVILLE,40.54,-74.16\nB,N.J. TPKE,40.64,-74.21\nC,W 42 ST,40.75,-73.99\n")
            zf.writestr("calendar.txt", "service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\n"
                        "WK,1,1,1,1,1,0,0,20261201,20270301\n")
            rows = "".join(f"T1,{clock},{clock},{stop},{n},{pu},{do}\n"
                           for n, (stop, clock, (pu, do)) in enumerate(zip("ABC", ("07:00:00", "07:20:00", "07:50:00"), flags), 1))
            zf.writestr("stop_times.txt", "trip_id,arrival_time,departure_time,stop_id,stop_sequence,pickup_type,drop_off_type\n" + rows)
        return zipfile.ZipFile(io.BytesIO(out.getvalue()))

    def test_the_build_keeps_where_a_bus_doesnt_stop_for_riders(self):
        table = buses.compile_feeds({"si": self.feed([("0", "1"), ("1", "1"), ("1", "0")])})
        pattern = buses.Pattern(table["patterns"][0], table["stop_ids"])
        self.assertEqual((sorted(pattern.no_pickup), sorted(pattern.no_dropoff)), ([1, 2], [0, 1]))

    def test_a_pattern_with_no_flags_stores_none(self):
        table = buses.compile_feeds({"si": self.feed([("0", "0")] * 3)})
        self.assertNotIn("no_pickup", table["patterns"][0])
        self.assertEqual(buses.Pattern(table["patterns"][0], table["stop_ids"]).no_pickup, frozenset())

    def test_the_router_never_boards_or_alights_where_the_bus_doesnt_stop(self):
        from myapp import router
        express = router.Route("SIM99", "0", ["a", "nj", "c"], [0, 1200, 3000], [7 * 3600], mode="bus",
                               no_pickup=frozenset({1, 2}), no_dropoff=frozenset({0, 1}))
        routes = [express]
        serving = router.index_routes(routes)
        # From the NJ Turnpike stop: it can't be boarded there, so no journey.
        self.assertEqual(router.raptor(routes, serving, {}, [("nj", 0)], {"c": 0}, 6 * 3600), [])
        # From Eltingville to the NJ Turnpike stop: it doesn't let off there.
        self.assertEqual(router.raptor(routes, serving, {}, [("a", 0)], {"nj": 0}, 6 * 3600), [])
        # Eltingville to W 42 St is fine.
        found = router.raptor(routes, serving, {}, [("a", 0)], {"c": 0}, 6 * 3600)
        self.assertEqual(found[0]["arrive"], 7 * 3600 + 3000)
