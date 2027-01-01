"""BUG-110: replay fixed CL-86 cases against the bundled 2017 schedule."""
from unittest.mock import patch

from django.test import SimpleTestCase

from . import journey_checks, planner


class BackupFareTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = journey_checks.load_timetable()
        cls.cases = list(journey_checks.cases(cls.table))

    def choices(self, index):
        case = self.cases[index]
        with patch("myapp.timetable.current", return_value=self.table), patch(
            "myapp.planner._blocked_stations", return_value=(set(case.blocked), True)
        ):
            result = planner.plan_timed(live=False, **case.ask)
        return [(o["routes"], o["fare"]["total"]) for o in result["options"]]

    def test_dearer_backups_without_a_benefit_are_omitted(self):
        for index, routes in [(290, ["L", "4", "SIF", "SI"]), (1809, ["4", "E"])]:
            with self.subTest(index=index):
                self.assertEqual(self.choices(index), [(routes, 3)])

    def test_one_fewer_boarding_is_a_benefit(self):
        choices = self.choices(1014)
        self.assertIn((["E", "A", "A"], 6), choices)
        self.assertIn((["E", "2", "A", "A"], 3), choices)

    def test_equal_fare_backup_stays(self):
        self.assertEqual(self.choices(61), [(["N", "R", "SIF", "SI"], 3), (["F", "R", "SIF", "SI"], 3)])
