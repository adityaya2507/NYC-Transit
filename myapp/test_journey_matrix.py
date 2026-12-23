"""CL-17: a sample of the 560-journey check, and the planner bugs it found (BUG-42 to BUG-44 and BUG-47)."""
from datetime import datetime
from unittest.mock import patch

from django.test import SimpleTestCase

from . import journey_checks, planner, router, timetable
from . import transit as tr

SAMPLE_EVERY = 11  # about 50 of the 560; CI runs them all (journeys.yml)
HERALD_NQRW, HERALD_BDFM, UNION_SQ_NQRW = "12", "227", "15"
F_23, ONE_23 = "228", "320"
PORT_AUTHORITY, TIMES_SQ_7 = "163", "467"
LEX_53, FIFTY_FIRST = "275", "401"


def at(day, hour, minute=0):
    return datetime(2017, 7, day, hour, minute, tzinfo=timetable.NEW_YORK)


class MatrixTests(SimpleTestCase):
    def test_a_sample_of_the_journeys_makes_sense(self):
        checked, wrong, _ = journey_checks.run(every=SAMPLE_EVERY)
        self.assertGreater(checked, 45)
        self.assertEqual([f"{case}: {found}" for case, found in wrong], [])

    def test_there_are_at_least_500_different_journeys_of_every_kind(self):
        table = journey_checks.load_timetable()
        all_cases = journey_checks.cases(table)
        self.assertGreaterEqual(len({str(c) for c in all_cases}), 500)
        self.assertEqual({c.kind for c in all_cases}, set(journey_checks.COUNTS))
        self.assertEqual([str(c) for c in all_cases], [str(c) for c in journey_checks.cases(table)])  # repeatable

    def test_the_rules_notice_a_bad_answer(self):
        table = journey_checks.load_timetable()
        case = next(c for c in journey_checks.cases(table) if c.kind == "arrive_by")
        with patch("myapp.timetable.current", return_value=table):
            answer = planner.plan_timed(live=False, **case.ask)
        self.assertEqual(journey_checks.problems_with(case, answer), [])
        answer["options"][0]["arrive_at"] += 6 * 3600
        answer["options"][0]["transfers"] += 1
        found = journey_checks.problems_with(case, answer)
        self.assertIn("arrives after the deadline", found)
        self.assertIn("wrong number of changes", found)


class PlanTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = journey_checks.load_timetable()

    def plan(self, **ask):
        with patch("myapp.timetable.current", return_value=self.table):
            return planner.plan_timed(live=False, avoid=("bus",), **ask)


class ComplexTests(SimpleTestCase):
    """BUG-47: which stations are joined inside the gates comes from the MTA's own list."""

    def test_joined_and_separate_stations(self):
        self.assertTrue(tr.same_complex(HERALD_NQRW, HERALD_BDFM))
        self.assertFalse(tr.same_complex(HERALD_NQRW, UNION_SQ_NQRW))
        self.assertTrue(tr.same_complex(PORT_AUTHORITY, TIMES_SQ_7))
        self.assertTrue(tr.same_complex(LEX_53, FIFTY_FIRST))
        self.assertFalse(tr.same_complex("456", "461"))  # 61 St-Woodside, Queensboro Plaza

    def test_every_station_has_a_complex(self):
        self.assertEqual(set(tr.load_exits()["complexes"]), {s["id"] for s in tr.catalog()["stations"]})

    def test_a_railroad_station_with_the_same_name_is_not_joined(self):
        lirr = {s["name"]: sid for sid, s in tr.lirr_stations().items()}
        for station in tr.catalog()["stations"]:
            if station["name"] in lirr:
                self.assertFalse(tr.same_complex(station["id"], lirr[station["name"]]), station["name"])

    def test_no_passage_inside_a_station_takes_more_than_ten_minutes(self):
        long = [(a, b, m) for a, links in tr._graph()[2].items() for b, m, inside in links if inside and m > 10]
        self.assertEqual(long, [])

    def test_a_passage_inside_the_station_is_not_a_street_walk(self):
        inside = {other: is_inside for other, _, is_inside in tr._graph()[2][PORT_AUTHORITY]}
        self.assertTrue(inside[TIMES_SQ_7])


class SameNameTests(PlanTests):
    """BUG-42: "23 St" is five different stations."""

    def test_the_other_23_st_is_another_station(self):
        self.assertEqual(tr._siblings(F_23), [F_23])
        self.assertIn(HERALD_BDFM, tr._siblings(HERALD_NQRW))

    def test_a_trip_starts_at_the_station_you_picked(self):
        for option in self.plan(start=F_23, goal="58", depart=at(12, 9))["options"]:
            self.assertEqual(option["legs"][0]["from"]["id"], F_23)

    def test_the_street_walk_to_a_same_named_station_is_shown(self):
        # Parkchester -> 72 St (B, C): one way is the 2 to the other 72 St and a walk across.
        options = self.plan(start="366", goal="160", depart=at(12, 20, 35))["options"]
        for option in options:
            self.assertEqual(option["legs"][-1]["to"]["id"], "160")
        walk = next(o["legs"][-1] for o in options if o["legs"][-1]["kind"] == "walk")
        self.assertEqual((walk["from"]["id"], walk["how"]), ("313", tr.WALK_OUTSIDE))


class ArriveByTests(PlanTests):
    """BUG-43: every option of an arrive-by trip gets there on time, and leaves in the future."""

    def test_every_option_makes_the_deadline(self):
        for start, goal, deadline in (("339", "422", at(12, 18, 45)), ("355", "82", at(12, 13, 45)), ("148", "401", at(12, 22, 12))):
            options = self.plan(start=start, goal=goal, arrive_by=deadline)["options"]
            self.assertTrue(options)
            self.assertLessEqual(max(o["arrive_at"] for o in options), deadline.timestamp(), (start, goal))
            self.assertEqual(options[0]["leave_at"], max(o["leave_at"] for o in options))  # latest departure first

    def test_a_deadline_after_midnight_uses_the_evenings_trains(self):
        answer = self.plan(start="509", goal="458", arrive_by=at(12, 1, 53))  # Grant City, Staten Island -> Queens
        self.assertTrue(answer["options"])
        self.assertLess(answer["options"][0]["leave_at"], at(12, 0).timestamp())

    def test_you_are_never_told_to_leave_in_the_past(self):
        now, deadline = at(12, 9), at(12, 9, 50)
        with patch("myapp.planner.time.time", return_value=now.timestamp()):
            ok = self.plan(start="305", goal="317", arrive_by=deadline)
            late = self.plan(start="360", goal="58", arrive_by=deadline)  # Pelham Bay Park -> Coney Island: 1 h 45
        self.assertNotIn("arrive_by_missed", ok)
        self.assertTrue(all(now.timestamp() <= o["leave_at"] and o["arrive_at"] <= deadline.timestamp() for o in ok["options"]))
        self.assertTrue(late["arrive_by_missed"])
        self.assertTrue(late["options"])
        self.assertTrue(all(o["leave_at"] >= now.timestamp() for o in late["options"]))


class BacktrackingTests(SimpleTestCase):
    """BUG-44: change where the two trains first meet, not one stop further on."""

    def journey(self, second_start, boardable=lambda sid: True):
        first = router.Route("J", "S", ["A", "B", "C"], [0, 300, 600], [0])
        second = router.Route("E", "N", ["C", "B", "D"], [0, 300, 900], [second_start])
        serving = router.index_routes([first, second])
        options = router.Options(boardable=boardable)
        return router.raptor([first, second], serving, {}, [("A", 0)], {"D": 0}, 0, options)[-1]

    def changes_at(self, journey):
        first, second = [p for p in journey["parts"] if p[0] == "ride"]
        self.assertEqual(first[1].stops[first[4]], second[1].stops[second[3]])
        return first[1].stops[first[4]]

    def test_the_change_moves_to_the_first_shared_station(self):
        journey = self.journey(900)
        self.assertEqual(self.changes_at(journey), "B")
        self.assertEqual(journey["arrive"], 1800)  # the same trains, the same arrival

    def test_not_at_a_station_the_rider_cannot_use(self):
        self.assertEqual(self.changes_at(self.journey(900, boardable=lambda sid: sid != "B")), "C")
