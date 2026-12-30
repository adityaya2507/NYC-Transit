"""CL-89: one request never runs the same search twice. A one-ride trip's first line is also its last, so the searches
skipping each searched the same network twice; the disrupted, preferred-line and subway-only searches can repeat one
too. RAPTOR answers a repeated search the same way (CL-76), so the repeat only cost time. Answers are unchanged
(2,150 matrix cases, byte for byte)."""
from collections import Counter
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from django.test import SimpleTestCase

from myapp import buses, planner, router, timetable

FIXTURE = Path(__file__).with_name("testdata") / "timetable_2017.json.gz"
NY = timetable.NEW_YORK


class RepeatedSearches(SimpleTestCase):
    """On the 2017 test timetable and the bundled bus schedule, offline, no elevator outages."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = timetable.Timetable(timetable._read(FIXTURE))
        buses.current(wait_seconds=120)

    def searches(self, blocked=(), **kw):
        """(answer, Counter of searches): a search is its start, departure, the lines it may ride and its walks."""
        seen = Counter()
        real = router.raptor

        def counted(routes, serving, walks, starts, goals, depart, options=None):
            options = options or router.Options()
            allowed = options.allowed or (lambda route: True)
            lines = frozenset(r.route for r in routes if allowed(r.route))
            seen[(tuple(starts), depart, lines, options.street_walks, id(walks))] += 1
            return real(routes, serving, walks, starts, goals, depart, options)

        with patch("myapp.timetable.current", return_value=self.table), \
                patch.object(timetable, "downloads_allowed", return_value=False), \
                patch("myapp.planner._blocked_stations", return_value=(set(blocked), True)), \
                patch.object(planner.router, "raptor", counted):
            answer = planner.plan_timed(live=False, **kw)
        return answer, seen

    def assert_no_repeats(self, seen):
        repeats = [(starts, depart, n) for (starts, depart, *_), n in seen.items() if n > 1]
        self.assertFalse(repeats, f"searches run more than once (start, departure, times): {repeats}")

    def test_a_one_ride_trip_skips_its_line_once(self):
        # Grand St (L) -> Myrtle-Wyckoff Avs (L), Wed 10:00: one ride, so its first line is its last
        answer, seen = self.searches(start="123", goal="128", depart=datetime(2017, 7, 12, 10, 0, tzinfo=NY))
        rides = [o for o in answer["options"] if o["transfers"] == 0]
        self.assertTrue(rides, answer["options"])
        self.assert_no_repeats(seen)

    def test_a_trip_with_a_change_still_skips_first_and_last_lines(self):
        # Grand St (L) -> Grand Central, Wed 10:00: the L, then a change. The first- and last-line searches both run.
        answer, seen = self.searches(start="123", goal="402", depart=datetime(2017, 7, 12, 10, 0, tzinfo=NY))
        self.assertTrue(answer["options"])
        self.assert_no_repeats(seen)
        self.assertGreaterEqual(len(seen), 3)

    def test_arrive_by_one_ride_trip_skips_its_line_once(self):
        answer, seen = self.searches(start="123", goal="128", arrive_by=datetime(2017, 7, 12, 10, 30, tzinfo=NY))
        self.assertTrue(answer["options"])
        self.assert_no_repeats(seen)

    def test_the_regular_fare_search_keeps_its_part_when_it_repeats_another(self):
        # Account 3's journey 657 (CL-87): Washington Hts -> Parkchester, Wed 17:24. The only express bus near by is
        # the BxM8, the fastest trip's last line, so leaving out express buses is the last-line search. Run once, it
        # must still bring the regular-fare alternatives, which find B > 4 > 2 > Q44-SBS for $3 at the same arrival.
        answer, seen = self.searches(location=(40.83757, -73.94226), goal_point=(40.82854, -73.84802), max_walk_m=None,
                                     depart=datetime(2017, 7, 12, 17, 24, tzinfo=NY))
        self.assert_no_repeats(seen)
        by = int(datetime(2017, 7, 12, 18, 25, 6, tzinfo=NY).timestamp())
        self.assertTrue(any(o["fare"]["total"] <= 3.0 and o["arrive_at"] <= by for o in answer["options"]),
                        [(o["routes"], o["fare"]["total"]) for o in answer["options"]])

    def test_each_search_once_in_a_handful_of_matrix_cases(self):
        from myapp import journey_checks
        for n in (3, 65, 369, 816, 1247, 1652):
            case = journey_checks.cases(self.table)[n]
            with self.subTest(n):
                _, seen = self.searches(blocked=case.blocked, **case.ask)
                self.assert_no_repeats(seen)
