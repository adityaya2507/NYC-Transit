"""CL-38: free replacement shuttle buses across a planned suspension.

The planner tests use the bundled 2017 subway timetable with no live data (as test_planned_suspensions does).
The 1 train's GTFS stops 116 (125 St) to 110 (191 St) are the closed stretch; 117 (116 St) and 109 (Dyckman St)
are the open stations on either side.
"""
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from myapp import fares, journey_checks, planned, planner, router, shuttles, timetable
from myapp import transit as tr
from myapp.test_lines import make_alert, ts
from myapp.test_planned_suspensions import ONE_GTFS_125_TO_191, SATURDAY_11, rides, station_ids

FIXTURE = Path(__file__).with_name("testdata") / "timetable_2017.json.gz"


def gtfs(stop):
    return planned._stop_index()[stop][0]


class AlertTextTests(SimpleTestCase):
    class Alert:
        def __init__(self, header, description=""):
            self.header, self.description = header, description

    def test_the_alert_says_shuttle_buses_run(self):
        for header, description in [("No [1] trains between 125 St and 191 St", "Free shuttle buses provide alternate service"),
                                    ("Take the free shuttle bus between 125 St and 191 St", ""),
                                    ("No trains", "Ride the SHUTTLE  BUSES instead")]:
            self.assertTrue(shuttles.offers_shuttle(self.Alert(header, description)), header)

    def test_no_shuttle_bus_in_the_text(self):
        for header, description in [("No [1] trains between 125 St and 191 St", "Use the A instead"),
                                    ("[S] 42 St Shuttle train suspended", "Take the 7 or the shuttle train later"),
                                    ("", "")]:
            self.assertFalse(shuttles.offers_shuttle(self.Alert(header, description)), header)


class SuspensionsAtTests(TestCase):
    def setUp(self):
        self.now = timezone.now()
        self.window = [(ts(self.now - timedelta(hours=1)), ts(self.now + timedelta(hours=5)))]

    def test_a_suspension_with_shuttle_buses_lists_its_stations(self):
        alert = make_alert("p", "Planned - Part Suspended", "No [1] trains between 125 St and 191 St", ["1"], self.window,
                           stops=ONE_GTFS_125_TO_191)
        alert.description = "Free shuttle buses run between 116 St and Dyckman St"
        alert.save()
        found = planned.suspensions_at(self.now)
        self.assertEqual(found["shuttles"], {"1": station_ids(ONE_GTFS_125_TO_191)})
        self.assertEqual(found["segments"], {"1": station_ids(ONE_GTFS_125_TO_191)})  # still closed to trains
        self.assertTrue(found["alerts"][0]["shuttle"])

    def test_without_shuttle_buses_there_is_none(self):
        make_alert("p", "Planned - Part Suspended", "No [1] trains between 125 St and 191 St", ["1"], self.window,
                   stops=ONE_GTFS_125_TO_191)
        found = planned.suspensions_at(self.now)
        self.assertEqual(found["shuttles"], {})
        self.assertFalse(found["alerts"][0]["shuttle"])

    def test_a_whole_line_suspension_naming_no_station_gets_no_shuttle(self):
        # Without stations we can't tell where the buses would go.
        alert = make_alert("w", "Planned - Suspended", "No [B] trains", ["B"], self.window)
        alert.description = "Free shuttle buses run"
        alert.save()
        found = planned.suspensions_at(self.now)
        self.assertEqual((found["lines"], found["shuttles"]), ({"B"}, {}))


class ShuttleRouteTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = timetable.Timetable(timetable._read(FIXTURE))
        cls.closed = station_ids(ONE_GTFS_125_TO_191)

    def test_both_directions_from_the_last_open_station_to_the_first_one_after(self):
        made = shuttles.shuttle_routes(self.table, {"1": self.closed})
        self.assertEqual(sorted(r.direction for r in made), ["N-shuttle", "S-shuttle"])
        north = next(r for r in made if r.direction == "N-shuttle")
        self.assertEqual(north.stops[0], gtfs("117"))  # 116 St, open
        self.assertEqual(north.stops[-1], gtfs("109"))  # Dyckman St, open
        self.assertEqual(set(north.stops[1:-1]), self.closed)
        self.assertEqual(north.mode, shuttles.SHUTTLE_MODE)
        self.assertEqual(north.headsign, tr.station_name(gtfs("109")))
        south = next(r for r in made if r.direction == "S-shuttle")
        self.assertEqual((south.stops[0], south.stops[-1]), (gtfs("109"), gtfs("117")))

    def test_slower_than_the_train_and_a_bus_every_ten_minutes(self):
        north = next(r for r in shuttles.shuttle_routes(self.table, {"1": self.closed}) if r.direction == "N-shuttle")
        pattern = shuttles._pattern_for(self.table, "1", "N", self.closed)
        lo, hi = pattern["stops"].index(north.stops[0]), pattern["stops"].index(north.stops[-1])
        train = pattern["offsets"][hi] - pattern["offsets"][lo]
        self.assertEqual(north.offsets, sorted(north.offsets))
        self.assertEqual(north.offsets[-1], round(train * shuttles.SHUTTLE_RIDE_FACTOR)
                         + shuttles.SHUTTLE_STOP_SECONDS * (len(north.stops) - 1))
        self.assertEqual(north.starts[1] - north.starts[0], shuttles.SHUTTLE_HEADWAY_SECONDS)
        self.assertGreaterEqual(north.starts[-1], 24 * 3600)  # past midnight, as the service day runs

    def test_a_closure_at_the_end_of_the_line_starts_the_bus_there(self):
        ends = frozenset({gtfs("101"), gtfs("103")})  # Van Cortlandt Park-242 St and 238 St
        north = next(r for r in shuttles.shuttle_routes(self.table, {"1": ends}) if r.direction == "N-shuttle")
        self.assertEqual(north.stops[-1], gtfs("101"))
        self.assertEqual(north.stops[0], gtfs("104"))  # 231 St, the last open station

    def test_two_separate_closed_stretches_are_two_shuttles(self):
        # 125 St-137 St and 168 St-191 St closed, 145 St and 157 St open between them (Account 2's review).
        apart = station_ids(["116", "115", "112", "111", "110"])
        north = [r for r in shuttles.shuttle_routes(self.table, {"1": apart}) if r.direction == "N-shuttle"]
        self.assertEqual(len(north), 2)
        self.assertEqual((north[0].stops[0], north[0].stops[-1]), (gtfs("117"), gtfs("114")))  # 116 St to 145 St
        self.assertEqual((north[1].stops[0], north[1].stops[-1]), (gtfs("113"), gtfs("109")))  # 157 St to Dyckman St
        self.assertEqual(shuttles.closed_runs(["a", "b", "c", "d", "e"], {"b", "d", "e"}), [(1, 1), (3, 4)])

    def test_no_shuttle_for_a_line_or_station_the_timetable_doesnt_have(self):
        self.assertEqual(shuttles.shuttle_routes(self.table, {"Q9": self.closed}), [])
        self.assertEqual(shuttles.shuttle_routes(self.table, {"1": frozenset({"nowhere"})}), [])
        self.assertEqual(shuttles.shuttle_routes(self.table, {}), [])


class RouterTests(SimpleTestCase):
    def test_a_shuttle_runs_through_the_closed_stations(self):
        train = router.Route("X", "N", ["a", "b", "c", "d"], [0, 120, 240, 360], [36000])
        bus = router.Route("X", "N-shuttle", ["b", "c", "d"], [0, 300, 600], [36000, 36600], mode="shuttle")
        routes = [train, bus]
        options = router.Options(closed_stops={"X": frozenset({"c"})})
        found = router.raptor(routes, router.index_routes(routes), {}, [("a", 0)], {"d": 0}, 35000, options)
        self.assertTrue(found)
        modes = [p[1].mode for p in found[-1]["parts"] if p[0] == "ride"]
        self.assertEqual(modes, ["subway", "shuttle"])
        self.assertEqual(found[-1]["arrive"], 36600 + 600)  # the 36000 bus leaves b before the train gets there


class PlannerTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = timetable.Timetable(timetable._read(FIXTURE))
        stations = tr._stations()
        cls.times_sq = next(s for s, v in stations.items() if v["name"] == "Times Sq-42 St" and "1" in v["lines"])
        cls.closed = station_ids(ONE_GTFS_125_TO_191)

    def plan(self, suspensions, **kw):
        kw.setdefault("start", self.times_sq)
        with patch("myapp.timetable.current", return_value=self.table), \
                patch.object(timetable, "downloads_allowed", return_value=False), \
                patch.object(planner, "_blocked_stations", return_value=(set(), True)):
            return planner.plan_timed(depart=SATURDAY_11, live=False, table=self.table, suspensions=suspensions, **kw)

    def shuttle_options(self, result):
        return [o for o in result["options"] if any(leg.get("mode") == shuttles.SHUTTLE_MODE for leg in rides(o))]

    def test_to_a_closed_station_by_train_then_shuttle_bus(self):
        # 191 St: no other line stops there, so without the shuttle you walk from the A at 190 St.
        goal = gtfs("110")
        without = self.plan({"segments": {"1": self.closed}}, goal=goal)
        self.assertEqual(self.shuttle_options(without), [])
        # From Times Sq the passage to 42 St-Port Authority and the A now beats every 1 train (CL-71, checked in
        # test_linked_complex_starts), so without it, as before, to check the train-then-shuttle trip itself.
        with patch.object(planner, "_passage_starts", return_value=[]):
            found = self.shuttle_options(self.plan({"segments": {"1": self.closed}, "shuttles": {"1": self.closed}}, goal=goal))
        self.assertTrue(found)
        # The 1 to 116 St, then the shuttle. (CL-49: 1 -> A -> 168 St -> shuttle, also one fare and 10 minutes
        # sooner, is now offered too, so pick the trip by its rides rather than its place in the list.)
        direct = next((o for o in found if [(leg["route"], leg.get("mode")) for leg in rides(o)] == [("1", None), ("1", "shuttle")]), None)
        self.assertIsNotNone(direct, [[(leg["route"], leg.get("mode")) for leg in rides(o)] for o in found])
        legs = direct["legs"]
        train, bus = rides(direct)[-2:]
        self.assertEqual((train["route"], train.get("mode")), ("1", None))
        self.assertEqual(train["to"]["id"], gtfs("117"))  # off the train at 116 St, before the work
        self.assertEqual((bus["route"], bus["replaces"], bus["to"]["id"]), ("1", "1", goal))
        self.assertTrue(bus["estimated"])
        self.assertEqual(bus["direction"], "N")
        self.assertEqual(bus["also"], [])
        change = legs[legs.index(bus) - 1]
        self.assertEqual((change["kind"], change["how"]), ("transfer", planner.SHUTTLE_STOP))
        self.assertGreaterEqual(change["change_minutes"], tr.change_seconds(gtfs("117"), False) / 60 - 0.05)

    def test_a_one_fare_shuttle_trip_leads_a_two_fare_one_barely_quicker(self):
        # CL-49 (BUG-71): N -> walk 57 St-7 Av to 59 St-Columbus Circle -> A -> walk to 191 St costs $6.00 and gets
        # there 2 minutes before 1 -> A -> 168 St -> shuttle ($3.00), which it used to push out. Without the passage
        # start from Times Sq (CL-71), whose A trip is quicker than both, so that the two-fare one is still there.
        with patch.object(planner, "_passage_starts", return_value=[]):
            options = self.plan({"segments": {"1": self.closed}, "shuttles": {"1": self.closed}}, goal=gtfs("110"))["options"]
        self.assertEqual(options[0]["fare"]["total"], 3.0, [(o["routes"], o["fare"]["total"]) for o in options])
        # The $6.00 trip is still offered, after it. (CL-79: the D from 42 St-Bryant Pk next door, then the A and the
        # shuttle, is also $3.00 and 6 minutes sooner still, so it, not the $6.00 trip, is now the fastest.)
        self.assertTrue(any(o["fare"]["total"] == 6.0 for o in options[1:]))
        self.assertTrue(all(o["fare"]["total"] == 3.0 for o in options if tr.FASTEST in o["labels"]))

    def test_across_the_work_back_onto_the_train_for_one_fare(self):
        # Cathedral Pkwy (110 St) to 215 St, two stops past the closed stretch: quicker than the A and a walk.
        found = self.shuttle_options(self.plan({"segments": {"1": self.closed}, "shuttles": {"1": self.closed}},
                                               start=gtfs("118"), goal=gtfs("107")))
        self.assertTrue(found)
        option = next((o for o in found if [leg.get("mode") for leg in rides(o)][-2:] == ["shuttle", None]), None)
        self.assertIsNotNone(option, [[(leg["route"], leg.get("mode")) for leg in rides(o)] for o in found])
        legs = option["legs"]
        bus = next(leg for leg in legs if leg.get("mode") == shuttles.SHUTTLE_MODE)
        self.assertEqual(bus["to"]["id"], gtfs("109"))  # Dyckman St, the first open station
        back = legs[legs.index(bus) + 1]
        self.assertEqual((back["kind"], back["how"]), ("transfer", planner.FROM_SHUTTLE))
        self.assertEqual(bus["fare_paid"], 0.0)
        self.assertEqual(option["fare"]["total"], 3.0)  # one subway fare (2017 timetable, today's fares)

    def test_no_train_rides_the_closed_stretch(self):
        result = self.plan({"segments": {"1": self.closed}, "shuttles": {"1": self.closed}}, goal=gtfs("107"))
        for option in result["options"]:
            for leg in rides(option):
                if leg.get("mode") != shuttles.SHUTTLE_MODE and leg["route"] == "1":
                    self.assertFalse({s["id"] for s in leg["stops"]} & self.closed)

    def test_the_shuttle_doesnt_count_as_riding_through_the_work(self):
        bus = shuttles.shuttle_routes(self.table, {"1": self.closed})[0]
        journey = {"parts": [("start", bus.stops[0], 0, 0), ("ride", bus, 0, 0, len(bus.stops) - 1)]}
        self.assertFalse(planner._rides_through(journey, {"1": self.closed}))

    def test_the_journey_rules_accept_a_shuttle_only_where_it_runs(self):
        goal = gtfs("110")
        suspensions = {"segments": {"1": self.closed}, "shuttles": {"1": self.closed}}
        answer = self.plan(suspensions, goal=goal)
        case = journey_checks.Case("planned_work_shuttle", {"start": self.times_sq, "goal": goal, "depart": SATURDAY_11,
                                                            "suspensions": suspensions})
        self.assertEqual(journey_checks.problems_with(case, answer), [])
        no_shuttle = journey_checks.Case("planned_work", {"start": self.times_sq, "goal": goal, "depart": SATURDAY_11,
                                                          "suspensions": {"segments": {"1": self.closed}}})
        self.assertIn("a shuttle bus where none runs", journey_checks.problems_with(no_shuttle, answer))


class FareTests(SimpleTestCase):
    def test_subway_shuttle_subway_is_one_fare(self):
        legs = [
            {"kind": "ride", "route": "1", "depart": 1000, "arrive": 1900},
            {"kind": "transfer", "how": planner.SHUTTLE_STOP},
            {"kind": "ride", "route": "1", "mode": "shuttle", "depart": 2200, "arrive": 3400},
            {"kind": "transfer", "how": planner.FROM_SHUTTLE},
            {"kind": "ride", "route": "1", "depart": 3700, "arrive": 4000},
        ]
        fare = fares.trip_fare(legs)
        self.assertEqual(fare["total"], fares.trip_fare(legs[:1])["total"])
        self.assertEqual(legs[2]["fare_paid"], 0.0)
        self.assertEqual(legs[4]["fare_paid"], 0.0)
        # Free re-entry isn't confirmed by the MTA (D-014): the train after the shuttle says so.
        self.assertTrue(legs[4]["after_shuttle"])
        self.assertNotIn("after_shuttle", legs[0])
        self.assertIn(fares.SHUTTLE_REENTRY_NOTE, fare["notes"])
        self.assertNotIn(fares.SHUTTLE_REENTRY_NOTE, fares.trip_fare([dict(legs[0])])["notes"])


class TypicalTimesTests(SimpleTestCase):
    """CL-38b: the typical-times planner (right after a wake, before the timetable loads) rides shuttles too."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.closed = station_ids(ONE_GTFS_125_TO_191)

    def plan(self, suspensions, start, goal):
        return tr.plan_trip(start=gtfs(start), goal=gtfs(goal), suspensions=suspensions)

    def test_shuttle_hops_both_ways_across_the_closed_stretch(self):
        hops, served = shuttles.typical_network({"1": self.closed})
        self.assertIn(("1", "N-shuttle"), served[gtfs("117")])  # 116 St: board northbound
        self.assertIn(("1", "S-shuttle"), served[gtfs("109")])  # Dyckman St: board southbound
        north = dict(hops[("1", "N-shuttle", gtfs("117"))])
        self.assertEqual(list(north), [gtfs("116")])
        self.assertEqual(shuttles.typical_network({}), ({}, {}))
        self.assertEqual(shuttles.typical_network({"Q9": self.closed}), ({}, {}))

    def test_two_separate_closed_stretches_are_two_shuttles(self):
        hops, _ = shuttles.typical_network({"1": station_ids(["116", "115", "112", "111", "110"])})
        self.assertIn(("1", "N-shuttle", gtfs("117")), hops)  # 116 St, before the first stretch
        self.assertNotIn(("1", "N-shuttle", gtfs("114")), hops)  # 145 St -> 157 St runs by train
        self.assertIn(("1", "N-shuttle", gtfs("113")), hops)  # 157 St, before the second

    def test_across_the_work_by_train_shuttle_and_train(self):
        suspensions = {"segments": {"1": self.closed}, "shuttles": {"1": self.closed}}
        options = self.plan(suspensions, "118", "107")["options"]
        with_bus = [o for o in options if any(leg.get("mode") == shuttles.SHUTTLE_MODE for leg in rides(o))]
        self.assertTrue(with_bus)
        legs = with_bus[0]["legs"]
        bus = next(leg for leg in legs if leg.get("mode") == shuttles.SHUTTLE_MODE)
        self.assertEqual((bus["route"], bus["direction"], bus["to"]["id"]), ("1", "N", gtfs("109")))
        self.assertTrue(bus["estimated"])
        before, after = legs[legs.index(bus) - 1], legs[legs.index(bus) + 1]
        self.assertEqual((before["kind"], before["how"]), ("transfer", shuttles.SHUTTLE_STOP))
        self.assertGreaterEqual(before["minutes"], shuttles.TYPICAL_WAIT_MIN)
        self.assertEqual((after["kind"], after["how"]), ("transfer", shuttles.FROM_SHUTTLE))
        self.assertEqual(with_bus[0]["fare"]["total"], 3.0)
        for option in options:  # still no train on the closed stretch
            for leg in rides(option):
                if leg.get("mode") != shuttles.SHUTTLE_MODE and leg["route"] == "1":
                    self.assertFalse({s["id"] for s in leg["stops"]} & self.closed)

    def test_without_shuttle_buses_none_is_offered(self):
        options = self.plan({"segments": {"1": self.closed}}, "118", "107")["options"]
        self.assertTrue(options)
        self.assertFalse(any(leg.get("mode") == shuttles.SHUTTLE_MODE for o in options for leg in o["legs"]))


class LongShuttleTripTests(SimpleTestCase):
    """CL-84 (BUG-108): a shuttle adds two rides (the bus, then the train again). 116 St (2) to Arthur Kill with the SIR
    closed from Stapleton to Old Town is 2 > N > ferry > SIR > shuttle > SIR, six rides, one more than
    router.MAX_ROUNDS: the planner must still find it instead of showing the SIR running through the closure."""

    WEDNESDAY_2340 = datetime(2017, 7, 12, 23, 40, tzinfo=timetable.NEW_YORK)
    START, GOAL = "440", "523"  # 116 St (2, 3), Arthur Kill (SIR)
    CLOSED = frozenset({"503", "504", "505", "506"})  # Stapleton, Clifton, Grasmere, Old Town

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = timetable.Timetable(timetable._read(FIXTURE))

    def plan(self, suspensions):
        with patch("myapp.timetable.current", return_value=self.table), \
                patch.object(timetable, "downloads_allowed", return_value=False), \
                patch.object(planner, "_blocked_stations", return_value=(set(), True)):
            return planner.plan_timed(start=self.START, goal=self.GOAL, depart=self.WEDNESDAY_2340, live=False,
                                      table=self.table, avoid=("bus",), suspensions=suspensions)

    def test_the_six_ride_trip_takes_the_shuttle(self):
        options = self.plan({"segments": {"SI": self.CLOSED}, "shuttles": {"SI": self.CLOSED}})["options"]
        self.assertTrue(options)
        for option in options:
            for leg in rides(option):
                if leg.get("mode") != shuttles.SHUTTLE_MODE and leg["route"] == "SI":
                    self.assertFalse({s["id"] for s in leg["stops"]} & self.CLOSED,
                                     [(l["route"], l.get("mode")) for l in rides(option)])
        self.assertTrue(any(leg.get("mode") == shuttles.SHUTTLE_MODE for leg in rides(options[0])))
        self.assertGreater(len(rides(options[0])), router.MAX_ROUNDS)

    def test_a_trip_past_five_rides_always_rides_the_shuttle(self):
        # The two extra rides are for the shuttle only: no option without one rides more than router.MAX_ROUNDS times.
        suspensions = {"segments": {"SI": self.CLOSED}, "shuttles": {"SI": self.CLOSED}}
        with patch.object(router, "raptor", wraps=router.raptor) as raptor:
            options = self.plan(suspensions)["options"]
        self.assertTrue(all(call.args[-1].max_rounds == router.MAX_ROUNDS + planner.SHUTTLE_EXTRA_ROUNDS
                            for call in raptor.call_args_list))
        for option in options:
            if not any(leg.get("mode") == shuttles.SHUTTLE_MODE for leg in rides(option)):
                self.assertLessEqual(len(rides(option)), router.MAX_ROUNDS)

    def test_no_extra_rides_without_shuttles(self):
        with patch.object(router, "raptor", wraps=router.raptor) as raptor:
            self.plan({"segments": {"SI": self.CLOSED}})
        self.assertTrue(all(call.args[-1].max_rounds == router.MAX_ROUNDS for call in raptor.call_args_list))

    def test_without_shuttles_the_suspended_line_is_still_the_only_way(self):
        # Unchanged (CL-28): no shuttle and no other way, so the trip shows the suspended SIR, as before.
        options = self.plan({"segments": {"SI": self.CLOSED}})["options"]
        self.assertTrue(options)
        self.assertTrue(any(leg["route"] == "SI" and {s["id"] for s in leg["stops"]} & self.CLOSED
                            for leg in rides(options[0])))
