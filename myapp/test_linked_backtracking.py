"""CL-85 (BUG-109): no riding past a linked station and coming back through it on the next train.

`router._no_backtracking` moved a change to the first station both trains share only when both stop at the same
station id. Where the next train stops at a station linked to it by a passage inside (the two levels of 149 St-Grand
Concourse; Canal St's 6 and J platforms), the trip rode on and came back: found by running CL-72's route-quality
check overnight (Wed 01:30 and 05:10 on the 2017 test timetable). Now the change goes through the passage, when the
same next train is still caught."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from django.test import SimpleTestCase

from myapp import planner, router, timetable
from myapp import transit as tr

FIXTURE = Path(__file__).with_name("testdata") / "timetable_2017.json.gz"
NY = timetable.NEW_YORK
PASSAGE_MINUTES = 3


class PassageChangeTests(SimpleTestCase):
    """The 5 from Intervale Av (I) past 149 St's lower level (L) to 138 St (G); the 4 from 138 St back through 149 St's
    upper level (U) to Woodlawn (W). L and U are joined by a passage inside."""

    def journey(self, second_start=900, inside=True, boardable=None, passage_extra=0):
        first = router.Route("5", "S", ["I", "L", "G"], [0, 300, 480], [0])
        second = router.Route("4", "N", ["G", "U", "W"], [0, 120, 1200], [second_start])
        serving = router.index_routes([first, second])
        walks = {"L": [("U", PASSAGE_MINUTES, inside)], "U": [("L", PASSAGE_MINUTES, inside)]}
        options = router.Options(boardable=boardable, passage_extra=passage_extra, change=lambda sid, same: 180)
        return router.raptor([first, second], serving, walks, [("I", 0)], {"W": 0}, 0, options)[-1]

    @staticmethod
    def shape(journey):
        return [(p[1].route, p[1].stops[p[3]], p[1].stops[p[4]]) if p[0] == "ride" else (p[0], p[1], p[2])
                for p in journey["parts"] if p[0] != "start"]

    def test_the_change_goes_through_the_passage(self):
        journey = self.journey()
        self.assertEqual(self.shape(journey), [("5", "I", "L"), ("walk", "L", "U"), ("4", "U", "W")])
        self.assertEqual(journey["arrive"], 900 + 1200)  # the same 4 train
        walk = next(p for p in journey["parts"] if p[0] == "walk")
        self.assertEqual(walk[3:], (300, 300 + PASSAGE_MINUTES * 60, True))

    def test_not_along_the_street(self):
        """A walk outside between the two means a second fare: riding on to change inside is better."""
        self.assertEqual(self.shape(self.journey(inside=False)), [("5", "I", "G"), ("4", "G", "W")])

    def test_not_when_the_passage_misses_that_train(self):
        # the 4 is at U at 1020 s; off the 5 at L at 300 s + 180 s passage is in time, + 600 s more isn't
        self.assertEqual(self.shape(self.journey(passage_extra=600)), [("5", "I", "G"), ("4", "G", "W")])

    def test_not_at_a_station_a_step_free_rider_cannot_use(self):
        journey = self.journey(boardable=lambda sid: sid != "U")
        self.assertEqual(self.shape(journey), [("5", "I", "G"), ("4", "G", "W")])

    def test_step_free_passage_time_is_counted(self):
        walk = next(p for p in self.journey(passage_extra=120)["parts"] if p[0] == "walk")
        self.assertEqual(walk[4], 300 + PASSAGE_MINUTES * 60 + 120)


def backtracks(option):
    """Two rides that pass through the same two stations (linked stations counted as one), as CL-72's check."""
    seen = []
    for leg in option["legs"]:
        if leg["kind"] == "ride":
            seen.append({min(map(str, tr._siblings(s["id"]))) for s in leg.get("stops", [])})
    return any(len(seen[i] & seen[j]) > 1 for i in range(len(seen)) for j in range(i + 1, len(seen)))


class OvernightTripTests(SimpleTestCase):
    """The trips CL-72's check flagged overnight, on the bundled 2017 timetable (12 Jul 2017 is a Wednesday)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = timetable.Timetable(timetable._read(FIXTURE))

    def plan(self, start, goal, hour, minute):
        with patch("myapp.timetable.current", return_value=self.table), \
                patch.object(timetable, "downloads_allowed", return_value=False):
            return planner.plan_timed(start=start, goal=goal, depart=datetime(2017, 7, 12, hour, minute, tzinfo=NY),
                                      live=False, table=self.table, avoid=("bus",))["options"]

    def test_intervale_av_to_woodlawn_changes_at_149_st(self):
        options = self.plan("431", "378", 5, 10)
        self.assertTrue(options)
        for option in options:
            self.assertFalse(backtracks(option), option["legs"])
            first = next(leg for leg in option["legs"] if leg["kind"] == "ride")
            self.assertEqual(first["to"]["id"], "435")  # off at 149 St-Grand Concourse, not on to 138 St
        self.assertEqual(min(o["arrive_at"] for o in options), datetime(2017, 7, 12, 6, 0, tzinfo=NY).timestamp())

    def test_mt_eden_av_to_75_st_changes_to_the_j_at_canal_st(self):
        options = self.plan("386", "85", 1, 30)
        for option in options:
            self.assertFalse(backtracks(option), option["legs"])
        one_fare = [o for o in options if o["fare"]["total"] == 3]
        self.assertEqual(len(one_fare), 1)
        rides = [leg for leg in one_fare[0]["legs"] if leg["kind"] == "ride"]
        self.assertEqual([(r["route"], r["to"]["id"]) for r in rides], [("4", "410"), ("J", "85")])
        # the 4 to Wall St, out along the street to Broad St and the J back through Fulton St ($6) is gone
        self.assertFalse(any(leg.get("from", {}).get("id") == "107" for o in options for leg in o["legs"]))

    def test_broadway_junction_to_astoria_pays_once(self):
        options = self.plan("92", "1", 1, 30)
        self.assertTrue(options)
        self.assertEqual({o["fare"]["total"] for o in options}, {3})
        for option in options:
            self.assertFalse(backtracks(option), option["legs"])
