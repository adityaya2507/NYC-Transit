"""CL-60: the typical-times planner on the journey matrix, and the zero-stop rides it found (BUG-84)."""
import copy
from unittest import mock

from django.test import SimpleTestCase

from . import journey_checks, typical_journey_checks
from . import transit as tr

SAMPLE_EVERY = 10  # about 215 of the 2,150 (about 5 s); `check_journeys` and the Journeys job run them all
JAY_ST, DEKALB = "25", "26"
WOODHAVEN_A, WOODHAVEN_B = (40.69082, -73.86032), (40.68914, -73.87086)  # near 75 St-Elderts Ln and 85 St


def rides(option):
    return [leg for leg in option["legs"] if leg["kind"] == "ride"]


class ZeroStopRideTests(SimpleTestCase):
    """BUG-84: boarding and getting off at once made a walk look like a ride."""

    def assert_every_ride_moves(self, answer):
        self.assertTrue(answer["options"])
        for option in answer["options"]:
            for leg in rides(option):
                with self.subTest(route=leg["route"], at=leg["from"].get("name")):
                    self.assertNotEqual(leg["from"].get("id"), leg["to"].get("id"))
                    self.assertGreaterEqual(len(leg["stops"]), 2)
                    self.assertGreater(leg["minutes"], 0)

    def test_jay_st_to_dekalb_step_free_rides_the_r_rather_than_a_zero_stop_b(self):
        answer = tr.plan_trip(DEKALB, start=JAY_ST, step_free=True)
        self.assert_every_ride_moves(answer)
        self.assertIn(["R"], [[leg["route"] for leg in rides(o)] for o in answer["options"]])

    def test_two_places_near_the_j_and_z_get_no_zero_stop_z(self):
        answer = tr.plan_trip(None, location=WOODHAVEN_A, goal_point=WOODHAVEN_B)
        self.assert_every_ride_moves(answer)

    def test_a_change_still_works_after_the_fix(self):
        """Getting off is only blocked straight after boarding: changing trains still happens."""
        answer = tr.plan_trip("383", start="519")  # Richmond Valley -> 183 St: the SIR, the ferry, the 4
        self.assert_every_ride_moves(answer)
        self.assertGreaterEqual(answer["options"][0]["transfers"], 1)


class TypicalMatrixTests(SimpleTestCase):
    def test_a_sample_of_the_journeys_makes_sense_with_typical_times(self):
        checked, wrong, _ = typical_journey_checks.run(every=SAMPLE_EVERY)
        self.assertGreater(checked, 200)
        self.assertEqual([f"{case}: {found}" for case, found in wrong], [])

    def test_the_rules_notice_a_bad_answer(self):
        cases = journey_checks.cases(journey_checks.load_timetable())
        case = next(c for c in cases if c.kind == "depart")
        answer = tr.plan_trip(**typical_journey_checks._ask(case))
        self.assertEqual(typical_journey_checks.problems_with(case, answer), [])

        bad = copy.deepcopy(answer)
        option = bad["options"][0]
        ride = rides(option)[0]
        ride["to"] = dict(ride["from"])
        ride["minutes"] = 0.0
        option["transfers"] += 1
        option["minutes"] += 30
        found = typical_journey_checks.problems_with(case, bad)
        for problem in ("a ride that doesn't move", "a ride takes no time", "wrong number of changes",
                        "minutes don't add up"):
            self.assertIn(problem, found)
        self.assertIn("doesn't end where the rider asked" if len(rides(option)) == 1 else "rides don't join", found)

        twice = copy.deepcopy(answer)
        twice["options"].append(copy.deepcopy(twice["options"][0]))
        self.assertIn("the same trip twice", typical_journey_checks.problems_with(case, twice))

    def test_no_answer_and_no_options_are_wrong_but_one_place_is_not(self):
        case = journey_checks.Case("depart", {"start": JAY_ST, "goal": DEKALB})
        self.assertEqual(typical_journey_checks.problems_with(case, None), ["no answer"])
        self.assertEqual(typical_journey_checks.problems_with(case, {"options": []}), ["no options"])
        self.assertEqual(typical_journey_checks.problems_with(case, {"options": [], "same_place": True}), [])


def _stop(sid):
    return {"id": sid, "name": sid}


def _ride(route, stops, mode=None):
    leg = {"kind": "ride", "route": route, "from": _stop(stops[0]), "to": _stop(stops[-1]), "minutes": 2.0 * (len(stops) - 1),
           "stops": [_stop(s) for s in stops]}
    if mode:
        leg["mode"] = mode
    return leg


def _option(*rides_):
    legs = []
    for ride in rides_:
        if legs:
            legs.append({"kind": "transfer", "at": dict(ride["from"]), "minutes": 0.0})
        legs.append(ride)
    return {"legs": legs, "transfers": len(rides_) - 1, "minutes": sum(r["minutes"] for r in rides_), "labels": []}


class DisruptionRuleTests(SimpleTestCase):
    """The timed matrix's planned-work, suspension, shuttle and backtracking rules, for typical times too."""

    def test_a_suspended_line_when_another_option_avoids_it(self):
        case = journey_checks.Case("disrupted", {"start": "24", "goal": "27", "problems": {"R": "Suspended"}})
        answer = {"options": [_option(_ride("R", ["24", "25", "26", "27"])), _option(_ride("N", ["24", "27"]))]}
        self.assertIn("uses a suspended line though another way exists", typical_journey_checks.problems_with(case, answer))
        answer["options"].pop()  # nothing else gets there: shown with the alert, not wrong
        self.assertNotIn("uses a suspended line though another way exists", typical_journey_checks.problems_with(case, answer))

    def test_riding_through_planned_work_when_another_option_avoids_it(self):
        case = journey_checks.Case("planned_work", {"start": "24", "goal": "27",
                                                    "suspensions": {"segments": {"R": frozenset({"25", "26"})}}})
        answer = {"options": [_option(_ride("R", ["24", "25", "26", "27"])), _option(_ride("N", ["24", "27"]))]}
        self.assertIn("rides through planned work though another way exists", typical_journey_checks.problems_with(case, answer))

    def test_every_option_through_planned_work_is_wrong_only_if_a_way_round_exists(self):
        case = journey_checks.Case("planned_work", {"start": "24", "goal": "27",
                                                    "suspensions": {"segments": {"R": frozenset({"25", "26"})}}})
        answer = {"options": [_option(_ride("R", ["24", "25", "26", "27"]))]}
        self.assertEqual(typical_journey_checks._planned_work_avoidable(case, {"options": []}), [])
        with mock.patch.object(typical_journey_checks.tr, "plan_trip", return_value={"options": [_option(_ride("N", ["24", "27"]))]}) as plan:
            self.assertEqual(typical_journey_checks._planned_work_avoidable(case, answer),
                             ["rides through planned work though another way exists"])
        self.assertIn("R", plan.call_args.kwargs["exclude"])
        with mock.patch.object(typical_journey_checks.tr, "plan_trip", return_value={"options": []}):
            self.assertEqual(typical_journey_checks._planned_work_avoidable(case, answer), [])

    def test_a_shuttle_bus_only_where_the_alert_says_one_runs(self):
        shut = frozenset({"25", "26"})
        nowhere = journey_checks.Case("planned_work", {"start": "24", "goal": "27", "suspensions": {"segments": {"R": shut}}})
        answer = {"options": [_option(_ride("R", ["24", "25", "26", "27"], mode="shuttle"))]}
        self.assertIn("a shuttle bus where none runs", typical_journey_checks.problems_with(nowhere, answer))
        elsewhere = journey_checks.Case("planned_work_shuttle", {"start": "24", "goal": "27", "suspensions": {
            "segments": {"R": shut}, "shuttles": {"R": frozenset({"31", "32"})}}})
        self.assertIn("a shuttle bus away from the closed stretch", typical_journey_checks.problems_with(elsewhere, answer))
        right = journey_checks.Case("planned_work_shuttle", {"start": "24", "goal": "27", "suspensions": {
            "segments": {"R": shut}, "shuttles": {"R": shut}}})
        found = typical_journey_checks.problems_with(right, answer)
        self.assertNotIn("a shuttle bus where none runs", found)
        self.assertNotIn("a shuttle bus away from the closed stretch", found)

    def test_riding_through_a_station_twice(self):
        # R from Court St past DeKalb Av to Atlantic Av, then back through DeKalb Av: it could have changed there.
        option = _option(_ride("R", ["24", "25", "26", "27"]), _ride("Q", ["27", "26", "30"]))
        case = journey_checks.Case("depart", {"start": "24", "goal": "30"})
        self.assertIn("rides through a station twice", typical_journey_checks.problems_with(case, {"options": [option]}))

    def test_on_a_step_free_trip_coming_back_through_a_station_that_cant_be_used_is_not_backtracking(self):
        option = _option(_ride("R", ["24", "25", "26", "27"]), _ride("Q", ["27", "26", "30"]))
        case = journey_checks.Case("step_free", {"start": "24", "goal": "30", "step_free": True})
        with mock.patch.object(typical_journey_checks.tr, "is_step_free", side_effect=lambda sid: sid != "26"):
            self.assertNotIn("rides through a station twice", typical_journey_checks.problems_with(case, {"options": [option]}))
        blocked = journey_checks.Case("step_free", {"start": "24", "goal": "30", "step_free": True}, blocked=frozenset({"26"}))
        with mock.patch.object(typical_journey_checks.tr, "is_step_free", return_value=True):
            self.assertNotIn("rides through a station twice", typical_journey_checks.problems_with(blocked, {"options": [option]}))
            self.assertIn("rides through a station twice", typical_journey_checks.problems_with(case, {"options": [option]}))

    def test_a_one_way_stop_may_be_reached_by_riding_past_and_back(self):
        option = _option(_ride("A", ["184", "190", "197"]), _ride("A", ["197", "190", "196"]))
        case = journey_checks.Case("depart", {"start": "184", "goal": "196"})
        with mock.patch.dict(typical_journey_checks._ONE_WAY, {"stations": frozenset({"196"})}):
            self.assertNotIn("rides through a station twice", typical_journey_checks.problems_with(case, {"options": [option]}))
        with mock.patch.dict(typical_journey_checks._ONE_WAY, {"stations": frozenset()}):
            self.assertIn("rides through a station twice", typical_journey_checks.problems_with(case, {"options": [option]}))

    def test_one_way_stations_come_from_the_timetable(self):
        table = mock.Mock(patterns=[{"dir": "N", "stops": ["1", "2", "3"]}, {"dir": "S", "stops": ["3", "1"]}])
        self.assertEqual(typical_journey_checks.one_way_stations(table), frozenset({"2"}))


class OutAndBackTests(SimpleTestCase):
    """Account 3's review of #172: with zero-stop rides gone, a trip whose stop nearest both ends is the same one
    rode out and back to it. Such a trip is searched again without that end station (`_no_out_and_back`)."""

    @staticmethod
    def point(sid):
        s = tr._stations()[sid]
        return s["lat"], s["lon"]

    def assert_no_ride_comes_back(self, answer):
        for option in answer["options"]:
            legs = rides(option)
            with self.subTest(option=[(leg["route"], leg["from"].get("id"), leg["to"].get("id")) for leg in legs]):
                if legs:
                    self.assertNotEqual(legs[0]["from"].get("id"), legs[-1]["to"].get("id"))
                for leg in legs:
                    self.assertNotEqual(leg["from"].get("id"), leg["to"].get("id"))

    def test_hewes_st_to_marcy_av_step_free(self):
        # was: J from Marcy Av to Flushing Av, then J back to Marcy Av
        self.assert_no_ride_comes_back(tr.plan_trip(None, location=self.point("100"), goal_point=self.point("101"),
                                                    step_free=True))

    def test_kings_hwy_to_avenue_u_on_the_f_step_free(self):
        self.assert_no_ride_comes_back(tr.plan_trip(None, location=self.point("250"), goal_point=self.point("251"),
                                                    step_free=True))

    def test_broadway_to_murray_hill_lirr_stations(self):
        # was (not step-free): the 7 from Flushing-Main St to Mets-Willets Point and back
        self.assert_no_ride_comes_back(tr.plan_trip(None, location=(40.76165, -73.80177), goal_point=(40.76271, -73.81454)))

    def test_a_change_inside_a_complex_is_still_a_trip(self):
        # same complex, different platform ids: Jay St-MetroTech (A/C/F, R) is one station here, so ride on and change
        answer = tr.plan_trip(DEKALB, start=JAY_ST)
        self.assertTrue(answer["options"])
        self.assert_no_ride_comes_back(answer)

    def test_the_helper_finds_the_station_it_came_back_to(self):
        path = [(("at", "101", True), 2.0), (("board", "101", "J", "S"), 0.0), (("ride", "98", "J", "S"), 2.0),
                (("at", "98", False), 0.0), (("board", "98", "J", "N"), 4.0), (("ride", "101", "J", "N"), 2.0),
                (("at", "101", False), 0.0), (tr.END, 3.0)]
        self.assertEqual(tr._back_where_it_boarded(path), "101")
        onward = path[:3] + [(("at", "98", False), 0.0), (tr.END, 3.0)]
        self.assertIsNone(tr._back_where_it_boarded(onward))

    def test_no_out_and_back_searches_again_without_that_end_and_gives_up_cleanly(self):
        loop = [(("at", "101", True), 2.0), (("board", "101", "J", "S"), 0.0), (("ride", "98", "J", "S"), 2.0),
                (("at", "98", False), 0.0), (("board", "98", "J", "N"), 4.0), (("ride", "101", "J", "N"), 2.0),
                (("at", "101", False), 0.0), (tr.END, 3.0)]
        asked = []
        self.assertIsNone(tr._no_out_and_back(loop, {"101": 3.0}, lambda ends: asked.append(dict(ends))))
        self.assertEqual(asked, [])  # no end left: no search, and no trip (the page offers the walk)
        other = [(("at", "101", True), 2.0), (("board", "101", "M", "S"), 0.0), (("ride", "98", "M", "S"), 2.0),
                 (("at", "98", False), 0.0), (tr.END, 1.0)]
        self.assertIs(tr._no_out_and_back(loop, {"101": 3.0, "98": 1.0}, lambda ends: asked.append(dict(ends)) or other), other)
        self.assertEqual(asked, [{"98": 1.0}])
