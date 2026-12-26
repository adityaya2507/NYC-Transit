"""CL-60: the typical-times planner on the journey matrix, and the zero-stop rides it found (BUG-84)."""
import copy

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
