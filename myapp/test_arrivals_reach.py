"""CL-44: a live train that won't stop where you get off is not offered for that ride (it skips the
stop, ends before it or takes another branch: all are a later stop list without your station).

Clark St (334, 2/3) to Wall St (333), northbound. Fixture trains are GTFS-realtime trip updates; a skipped
stop is left out of the parsed trip exactly as STOP_SKIPPED is (arrivals.parse_feed_full).
"""
import time
from unittest.mock import patch

from django.test import SimpleTestCase

from . import arrivals
from .stations import catalog
from .test_transit import fake_feed

CLARK_ST, WALL_ST = "334", "333"


def station(sid):
    return next(s for s in catalog()["stations"] if s["id"] == sid)


class ReachesYourStopTests(SimpleTestCase):
    def setUp(self):
        arrivals._cache.clear()
        self.now = time.time()
        self.feed = fake_feed([
            ("2", [("231N", 120), ("229N", 300), ("201N", 2400)]),  # skips Wall St (planned work, express run)
            ("2", [("231N", 360), ("230N", 480), ("201N", 2600)]),  # stops at Wall St
            ("3", [("231N", 600), ("230N", 720), ("301N", 2900)]),  # stops at Wall St
        ], self.now)

    def board(self, to=None):
        with patch.object(arrivals, "fetch_feed", return_value=self.feed):
            return arrivals.station_arrivals(station(CLARK_ST), now=self.now, to=to)["arrivals"]["N"]

    def test_trains_that_skip_or_never_reach_your_stop_say_so(self):
        north = self.board(to=station(WALL_ST))
        self.assertEqual([(a["route"], a["minutes"], a.get("stops_at")) for a in north],
                         [("2", 2, False), ("2", 6, True), ("3", 10, True)])

    def test_without_a_stop_the_board_is_unchanged(self):
        north = self.board()
        self.assertEqual([(a["route"], a["minutes"]) for a in north], [("2", 2), ("2", 6), ("3", 10)])
        self.assertTrue(all("stops_at" not in a for a in north))

    def test_the_api_takes_the_stop_and_ignores_an_unknown_one(self):
        with patch.object(arrivals, "fetch_feed", return_value=self.feed):
            known = self.client.get(f"/api/arrivals/?station={CLARK_ST}&to={WALL_ST}", HTTP_HOST="localhost").json()
            arrivals._cache.clear()
            unknown = self.client.get(f"/api/arrivals/?station={CLARK_ST}&to=nope", HTTP_HOST="localhost")
        self.assertEqual([a.get("stops_at") for a in known["arrivals"]["N"]], [False, True, True])
        self.assertEqual(unknown.status_code, 200)
        self.assertTrue(all("stops_at" not in a for a in unknown.json()["arrivals"]["N"]))

    def test_two_trains_at_the_same_second_that_disagree_are_left_unlabelled(self):
        # Review on #142: the board can't tell them apart, so neither may be dropped or vouched for.
        self.feed = fake_feed([
            ("2", [("231N", 120), ("229N", 300)]),  # skips Wall St
            ("2", [("231N", 120), ("230N", 240)]),  # same line, same stop, same second: stops at Wall St
            ("3", [("231N", 600), ("230N", 720)]),
        ], self.now)
        north = self.board(to=station(WALL_ST))
        self.assertEqual([(a["route"], a["minutes"], a.get("stops_at")) for a in north],
                         [("2", 2, None), ("2", 2, None), ("3", 10, True)])


W4_ST = "167"  # W 4 St-Wash Sq: A, C, E upstairs (A32) and B, D, F, M downstairs (D20)


class CrowdedBoardTests(SimpleTestCase):
    """CL-45: the board keeps the next PER_DIRECTION trains each way, counting every line and every train that
    skips your stop. A ride's own train could be cut off the list while it was live, and the rider got the
    timetable time instead (Muse's follow-up on #142)."""

    def setUp(self):
        arrivals._cache.clear()
        self.now = time.time()

    def board(self, feed, sid, to=None, lines=None):
        # One fake feed stands in for every line, so only the first line's feed returns it (W 4 St reads two).
        first = arrivals.FEED_FOR_ROUTE[station(sid)["lines"][0]]
        empty = fake_feed([], self.now)
        with patch.object(arrivals, "fetch_feed", side_effect=lambda f: feed if f == first else empty):
            return arrivals.station_arrivals(station(sid), now=self.now, to=to, lines=lines)["arrivals"]["N"]

    def test_trains_that_skip_your_stop_dont_push_yours_off_the_list(self):
        skipping = [("2", [("231N", 60 * m), ("229N", 60 * m + 180)]) for m in range(1, arrivals.PER_DIRECTION + 2)]
        stopping = [("3", [("231N", 60 * 12), ("230N", 60 * 14)])]
        north = self.board(fake_feed(skipping + stopping, self.now), CLARK_ST, to=station(WALL_ST))
        self.assertIn(("3", 12, True), [(a["route"], a["minutes"], a.get("stops_at")) for a in north])

    def test_other_lines_dont_push_yours_off_the_list(self):
        others = [(r, [("A32N" if r in "AC" else "D20N", 60 * m), ("A31N" if r in "AC" else "D19N", 60 * m + 120)])
                  for m, r in enumerate("ACBDFMAC", start=1)]
        mine = [("E", [("A32N", 60 * 11), ("A31N", 60 * 13)])]
        feed = fake_feed(others + mine, self.now)
        self.assertNotIn("E", [a["route"] for a in self.board(feed, W4_ST)])  # the station board: next 6, as before
        arrivals._cache.clear()
        north = self.board(feed, W4_ST, lines=["E"])
        self.assertEqual([(a["route"], a["minutes"]) for a in north], [("E", 11)])

    def test_without_to_or_lines_the_board_is_unchanged(self):
        trains = [("2", [("231N", 60 * m), ("230N", 60 * m + 120)]) for m in range(1, arrivals.PER_DIRECTION + 3)]
        north = self.board(fake_feed(trains, self.now), CLARK_ST)
        self.assertEqual(len(north), arrivals.PER_DIRECTION)
        self.assertEqual([a["minutes"] for a in north], list(range(1, arrivals.PER_DIRECTION + 1)))

    def test_the_api_takes_the_lines(self):
        feed = fake_feed([("2", [("231N", 60), ("230N", 180)]), ("3", [("231N", 300), ("230N", 420)])], self.now)
        with patch.object(arrivals, "fetch_feed", return_value=feed):
            data = self.client.get(f"/api/arrivals/?station={CLARK_ST}&lines=3,X", HTTP_HOST="localhost").json()
        self.assertEqual([a["route"] for a in data["arrivals"]["N"]], ["3"])
