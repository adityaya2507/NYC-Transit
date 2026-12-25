"""CL-51 (CX-26 case 68 on #3, BUG-76): a trip that walks along the street from one subway station to another pays
a second $3.00, but `_choose` let it push out trips that stay inside the fare gates: one with a change fewer
and within 2 minutes, or one arriving no later with less walking. So every trip shown could cost $6.00, and
a $6.00 trip could lead the list for a minute's saving. Planned on the bundled 2017 subway timetable, like
test_routing_matrix."""
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase

from myapp import planner, timetable
from myapp import transit as tr

FIXTURE = Path(__file__).with_name("testdata") / "timetable_2017.json.gz"
NY = timetable.NEW_YORK
BASE_FARE = 3.00


def street_changes(option):
    """Walks along the street between two trains, as the trip card shows them."""
    legs = option["legs"]
    rides = [n for n, leg in enumerate(legs) if leg["kind"] == "ride"]
    return [leg for n, leg in enumerate(legs) if leg["kind"] == "walk" and leg.get("how") == tr.WALK_OUTSIDE
            and rides and rides[0] < n < rides[-1]]


class OneFareChoiceTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = timetable.Timetable(timetable._read(FIXTURE))

    def plan(self, start, goal, when, **kw):
        with patch("myapp.timetable.current", return_value=self.table), \
                patch.object(timetable, "downloads_allowed", return_value=False), \
                patch.object(planner, "EXTRA_SEARCH_BUDGET_SECONDS", 60):
            return planner.plan_timed(start=start, goal=goal, depart=when, live=False, table=self.table, **kw)["options"]

    def test_a_one_fare_trip_is_offered_when_every_other_pays_twice(self):
        # Sunday 00:25, Elmhurst Av -> Bedford Park Blvd-Lehman College: before, only E -> walk -> D and E -> walk -> 4,
        # both $6.00. E -> D -> 4 stays inside the gates and gets there 4.5 minutes after the quickest.
        options = self.plan("266", "380", datetime(2017, 7, 16, 0, 25, tzinfo=NY))
        one_fare = [o for o in options if o["fare"]["total"] == BASE_FARE]
        self.assertTrue(one_fare, [(o["routes"], o["fare"]["total"]) for o in options])
        self.assertFalse(street_changes(one_fare[0]))
        self.assertIn("cheapest", one_fare[0]["labels"])

    def test_a_trip_paying_twice_leads_only_when_it_saves_enough(self):
        # Wednesday 12:32, Broad Channel -> 14 St (F/M): A -> walk -> 3 ($6.00) is 4 minutes quicker than the A alone
        # ($3.00, then the walk from 14 St-8 Av).
        options = self.plan("199", "229", datetime(2017, 7, 12, 12, 32, tzinfo=NY))
        lead = options[0]
        self.assertEqual(lead["fare"]["total"], BASE_FARE, [(o["routes"], o["fare"]["total"]) for o in options])
        quickest = min(options, key=lambda o: o["arrive_at"])
        self.assertLess(lead["arrive_at"] - quickest["arrive_at"], planner.SECOND_FARE_MIN_SAVING_SECONDS)
        self.assertIn(tr.FASTEST, quickest["labels"])  # the quicker $6.00 trip is still offered, and says so
        self.assertTrue(street_changes(quickest))

    def test_a_trip_paying_twice_still_leads_when_it_saves_more(self):
        # Tuesday 17:30, 67 Av -> 145 St (CX-26 case 68): R -> walk 57 St -> 7 Av -> D ($6.00) is 6.5 minutes
        # quicker than M -> B ($3.00), which is offered beside it.
        options = self.plan("262", "151", datetime(2017, 7, 11, 17, 30, tzinfo=NY))
        self.assertEqual(options[0]["fare"]["total"], 2 * BASE_FARE)
        self.assertTrue(any(o["fare"]["total"] == BASE_FARE for o in options[1:]))

    def test_every_listed_one_fare_trip_really_costs_one_fare(self):
        for start, goal, when in (("266", "380", datetime(2017, 7, 16, 0, 25, tzinfo=NY)),
                                  ("199", "229", datetime(2017, 7, 12, 12, 32, tzinfo=NY))):
            for o in self.plan(start, goal, when):
                self.assertEqual(bool(street_changes(o)), o["fare"]["total"] > BASE_FARE, (o["routes"], o["fare"]))


def ride(mode="subway"):
    return ("ride", SimpleNamespace(mode=mode), 0, 0, 1)


def walk(a, b, inside=False):
    return ("walk", a, b, 0, 60, inside)


class StreetReentryTests(SimpleTestCase):
    """What `_street_reentries` counts as paying again."""
    FIFTY_SEVENTH, SEVENTH_AV = "9", "277"  # 57 St-7 Av (N/Q/R/W) and 7 Av (B/D/E): not joined inside the gates

    def count(self, *parts):
        return planner._street_reentries({"parts": [("start", "x", 0), *parts]})

    def test_a_street_walk_between_two_trains(self):
        self.assertEqual(self.count(ride(), walk(self.FIFTY_SEVENTH, self.SEVENTH_AV), ride()), 1)

    def test_not_a_passage_inside_the_gates(self):
        self.assertEqual(self.count(ride(), walk(self.FIFTY_SEVENTH, self.SEVENTH_AV, inside=True), ride()), 0)

    def test_not_a_walk_at_either_end(self):
        self.assertEqual(self.count(walk(self.FIFTY_SEVENTH, self.SEVENTH_AV), ride()), 0)
        self.assertEqual(self.count(ride(), walk(self.FIFTY_SEVENTH, self.SEVENTH_AV)), 0)

    def test_not_to_or_from_a_bus_or_the_ferry(self):
        self.assertEqual(self.count(ride("bus"), walk(self.FIFTY_SEVENTH, self.SEVENTH_AV), ride()), 0)
        self.assertEqual(self.count(ride(), walk(self.FIFTY_SEVENTH, self.SEVENTH_AV), ride("ferry")), 0)

    def test_not_the_free_out_of_system_transfer(self):
        lex_59 = next(s["id"] for s in tr.catalog()["stations"] if s["name"] == "Lexington Av/59 St")
        lex_63 = next(s["id"] for s in tr.catalog()["stations"] if s["name"] == "Lexington Av/63 St")
        self.assertEqual(self.count(ride(), walk(lex_59, lex_63), ride()), 0)

    def test_the_free_transfer_from_any_part_of_the_complex(self):
        # 59 St on the 4/5/6 is joined inside the gates to Lexington Av/59 St (N/R/W): the street walk from
        # Lexington Av/63 St to either is the MTA's free out-of-system transfer (CX-26 case 31: M -> 5).
        lex_63 = next(s["id"] for s in tr.catalog()["stations"] if s["name"] == "Lexington Av/63 St")
        fifty_ninth_456 = next(s["id"] for s in tr.catalog()["stations"] if s["name"] == "59 St" and "5" in s["lines"])
        self.assertEqual(self.count(ride(), walk(lex_63, fifty_ninth_456), ride()), 0)
        self.assertEqual(self.count(ride(), walk(fifty_ninth_456, lex_63), ride()), 0)


class OutOfSystemFareTests(SimpleTestCase):
    """BUG-77: M to Lexington Av/63 St, walk to 59 St, then the 5 was priced $6.00: the free transfer was
    matched by station name, and the 4/5/6 platforms are called "59 St", not "Lexington Av/59 St"."""

    def legs(self, a, b):
        place = lambda sid: {"id": sid, "name": tr.station_name(sid)}
        return [{"kind": "ride", "route": "M", "mode": "subway", "from": place("97"), "to": place(a), "depart": 0, "arrive": 600},
                {"kind": "walk", "transfer": True, "how": tr.WALK_OUTSIDE, "from": place(a), "to": place(b)},
                {"kind": "ride", "route": "5", "mode": "subway", "from": place(b), "to": place("418"), "depart": 900, "arrive": 2000}]

    def test_lexington_63_to_the_4_5_6_is_one_fare(self):
        from myapp import fares
        self.assertEqual(fares.trip_fare(self.legs("223", "400"))["total"], BASE_FARE)

    def test_lexington_63_to_the_n_r_w_is_still_one_fare(self):
        from myapp import fares
        self.assertEqual(fares.trip_fare(self.legs("223", "7"))["total"], BASE_FARE)

    def test_another_street_walk_still_pays_again(self):
        from myapp import fares
        self.assertEqual(fares.trip_fare(self.legs("9", "277"))["total"], 2 * BASE_FARE)  # 57 St-7 Av -> 7 Av


class FerryAndOneFareTests(SimpleTestCase):
    """Codex's review of #150 after #43: an NYC Ferry trip has its own ticket, so it must never stand in for the
    one-OMNY-fare choice, nor be put first as one. Pier 11 -> Greenpoint, Wednesday 07:40, on the ferry fixture."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = timetable.Timetable(timetable._read(FIXTURE))

    def tearDown(self):
        from myapp import nycferry
        nycferry.reset()
        planner._ferry_days.clear()

    def plan(self, location, goal_point, when):
        from myapp import buses
        from myapp.test_nycferry_planner import _install_fixture
        _install_fixture()
        with patch("myapp.timetable.current", return_value=self.table), \
                patch.object(timetable, "downloads_allowed", return_value=False), \
                patch.object(buses, "current", return_value=None):
            return planner.plan_timed(location=location, goal_point=goal_point, depart=when, live=False, table=self.table,
                                      modes={"subway", "nycferry"})["options"]

    def test_the_ferry_isnt_put_first_as_the_one_fare_trip(self):
        # Greenpoint -> Pier 11, Wednesday 08:30: G -> walk -> 3 ($6.00, two OMNY fares) is quickest, and the only
        # trip without a street walk is the NYC Ferry ($4.50 on its own ticket). The two-fare rule would have put
        # the ferry first; it isn't one OMNY fare, so the quickest trip stays first and the ferry stays offered.
        from myapp.test_nycferry_planner import GREENPOINT, PIER_11, ferry_legs
        options = self.plan(GREENPOINT, PIER_11, datetime(2017, 7, 12, 8, 30, tzinfo=NY))
        self.assertTrue(any(ferry_legs(o) for o in options), [o["routes"] for o in options])
        self.assertFalse(ferry_legs(options[0]), [(o["routes"], o["fare"]["total"]) for o in options])
        self.assertIn(tr.FASTEST, options[0]["labels"])

    def test_the_ferry_doesnt_stand_in_for_a_one_fare_subway_trip(self):
        from myapp.test_nycferry_planner import GREENPOINT, PIER_11, ferry_legs
        for when in (datetime(2017, 7, 12, 7, 40, tzinfo=NY), datetime(2017, 7, 12, 7, 50, tzinfo=NY)):
            options = self.plan(PIER_11, GREENPOINT, when)
            self.assertTrue(any(ferry_legs(o) for o in options))
            self.assertTrue(any(not ferry_legs(o) and o["fare"]["total"] == BASE_FARE and not street_changes(o) for o in options),
                            [(o["routes"], o["fare"]["total"]) for o in options])
