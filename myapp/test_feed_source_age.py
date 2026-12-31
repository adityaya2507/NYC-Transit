"""CX-18: a live feed's age comes from its own timestamp, everywhere, and a download never moves it backwards.

The trip planner and station boards already ignore a feed that is undated or stamped ahead of our clock (BUG-55,
CL-26). The train map, the line pages and /api/health/ used the download time instead, so the same feed was
"scheduled" in a trip and fresh (age 0) beside it. A download older than the copy we hold replaced it."""
from threading import Event
from unittest import mock

from django.test import SimpleTestCase, TestCase

from . import arrivals, lines, trains
from .planner import LIVE_CLOCK_SKEW_SECONDS, LIVE_MAX_AGE_SECONDS
from .test_line_dashboard import DAY, FixtureMixin, _trip_from_table
from .test_transit import fake_feed

NOW = DAY.timestamp()
FEED = arrivals.FEED_FOR_ROUTE["F"]
AHEAD = LIVE_CLOCK_SKEW_SECONDS + 15 * 60  # a clock this far ahead of ours isn't trusted
UNKNOWN_AGE = {"undated": None, "stamped ahead": int(NOW) + AHEAD}


class SourceAgeRuleTests(SimpleTestCase):
    def test_the_rule(self):
        cases = {
            "dated": ({"timestamp": NOW - 40}, 40),
            "small skew counts as now": ({"timestamp": NOW + LIVE_CLOCK_SKEW_SECONDS}, 0),
            "undated": ({"timestamp": 0}, None),
            "no timestamp key": ({}, None),
            "stamped ahead": ({"timestamp": NOW + AHEAD}, None),
            "no data": (None, None),
        }
        for label, (data, age) in cases.items():
            with self.subTest(label):
                self.assertEqual(arrivals.source_age(data, NOW), age)

    def test_health_age_ignores_the_download_time(self):
        for label, stamp in UNKNOWN_AGE.items():
            with self.subTest(label), mock.patch.dict(arrivals._cache, {FEED: (NOW, {"timestamp": stamp})}):
                self.assertIsNone(arrivals.feed_age(FEED, NOW))  # was 0, or -15 min ahead
        with mock.patch.dict(arrivals._cache, {FEED: (NOW, {"timestamp": NOW - 75})}):
            self.assertEqual(arrivals.feed_age(FEED, NOW), 75)


class NewerSnapshotTests(SimpleTestCase):
    """Overlapping answers from the MTA's servers: a download can be older than the copy we hold."""
    now = 1_800_000_000

    def setUp(self):
        self.enterContext(mock.patch.multiple(arrivals, _cache={}, _fetching={}, _failed={}))
        self.enterContext(mock.patch.object(arrivals, "time")).time.return_value = self.now
        self.fetch = self.enterContext(mock.patch.object(arrivals, "fetch_feed"))

    def refresh(self, raw):
        self.fetch.return_value = raw
        done = arrivals._fetching[FEED] = Event()
        arrivals._refresh(FEED, done)
        self.assertTrue(done.is_set())

    def test_an_older_download_keeps_the_newer_copy_and_counts_as_a_check(self):
        newer = {"timestamp": self.now - 10, "index": {"F20N": [(self.now + 60, "F", "F27")]}}
        arrivals._cache[FEED] = (self.now - 25, newer)
        self.refresh(fake_feed([("F", [("F20N", 300)])], self.now - 40))  # made 30 s before the one we hold
        fetched, kept = arrivals._cache[FEED]
        self.assertIs(kept, newer)  # the departed train doesn't come back
        self.assertEqual(fetched, self.now)  # the source was checked just now
        self.assertEqual(arrivals.feed_age(FEED, self.now), 10)

    def test_a_newer_or_equal_download_replaces_it(self):
        for label, made in (("newer", self.now - 2), ("same", self.now - 10)):
            with self.subTest(label):
                arrivals._cache[FEED] = (self.now - 25, {"timestamp": self.now - 10, "index": {}})
                self.refresh(fake_feed([("F", [("F20N", 300)])], made))
                self.assertEqual(arrivals._cache[FEED][1]["timestamp"], made)
                self.assertIn("F20N", arrivals._cache[FEED][1]["index"])

    def test_a_far_future_download_does_not_evict_a_usable_copy(self):
        usable = {"timestamp": self.now - 10, "index": {}}
        for label, raw in (("stamped ahead", fake_feed([("F", [("F20N", 300)])], self.now + AHEAD)),
                           ("undated", fake_feed([("F", [("F20N", 300)])], 0))):
            with self.subTest(label):
                arrivals._cache[FEED] = (self.now - 25, usable)
                self.refresh(raw)
                self.assertIs(arrivals._cache[FEED][1], usable)
                self.assertEqual(arrivals.feed_age(FEED, self.now), 10)

    def test_codex_sequence_a_future_download_between_usable_ones(self):
        """Codex's sequence on #327: clock T, T+30, T+60, T+90; feeds stamped T-10, T+3630, T+55, T+85.
        Before, the T+3630 copy was kept and blocked the next two (ages 10, None, None, None)."""
        clock = self.enterContext(mock.patch.object(arrivals, "time")).time
        ages = []
        for offset, made in ((0, -10), (30, 3630), (60, 55), (90, 85)):
            clock.return_value = self.now + offset
            self.refresh(fake_feed([("F", [("F20N", 300)])], self.now + made))
            ages.append(arrivals.feed_age(FEED, self.now + offset))
        self.assertEqual(ages, [10, 40, 5, 5])  # T-10 kept through the future copy, then T+55 and T+85 replace it

    def test_a_held_far_future_copy_yields_to_the_next_usable_download(self):
        arrivals._cache[FEED] = (self.now - 25, {"timestamp": self.now + AHEAD, "index": {}})
        self.refresh(fake_feed([("F", [("F20N", 300)])], self.now - 40))  # older by number, but usable
        self.assertEqual(arrivals.feed_age(FEED, self.now), 40)

    def test_a_cold_future_only_cache_recovers_on_the_next_usable_download(self):
        self.refresh(fake_feed([("F", [("F20N", 300)])], self.now + AHEAD))  # nothing better to keep
        self.assertIsNone(arrivals.feed_age(FEED, self.now))
        self.refresh(fake_feed([("F", [("F20N", 300)])], self.now - 5))
        self.assertEqual(arrivals.feed_age(FEED, self.now), 5)

    def test_an_undated_copy_is_replaced_by_any_valid_download(self):
        arrivals._cache[FEED] = (self.now - 25, {"timestamp": 0, "index": {}})
        self.refresh(fake_feed([("F", [("F20N", 300)])], self.now - 40))
        self.assertEqual(arrivals._cache[FEED][1]["timestamp"], self.now - 40)


class LiveSourceAgeTests(FixtureMixin, TestCase):
    def feed(self, stamp, minutes_late=0):
        trip, p, _ = _trip_from_table(self.table, "F", "N", DAY.date(), 8 * 3600)
        late = dict(trip, stops=[(g, d + 60 * minutes_late, a + 60 * minutes_late) for g, d, a in trip["stops"]])
        data = {"trips": [late], "vehicles": {}, "index": {}, "cancelled": []}
        if stamp is not None:
            data["timestamp"] = stamp
        station = next(s for s, (_g, _d, arr) in zip(p["stops"], late["stops"]) if arr > NOW + 120)
        return data, station

    def test_train_map_shows_no_positions_of_unknown_age(self):
        dated, _ = self.feed(int(NOW) - 20)
        with mock.patch("myapp.arrivals.feed_data", return_value=dated):
            out = trains.all_trains(now=NOW, routes=["F"])
        self.assertTrue(out["trains"])  # control: a dated feed draws its train
        self.assertEqual(out["feeds"][FEED], {"ok": True, "age": 20, "stale": False})
        for label, stamp in UNKNOWN_AGE.items():
            with self.subTest(label):
                data, _ = self.feed(stamp)
                with mock.patch("myapp.arrivals.feed_data", return_value=data):
                    out = trains.all_trains(now=NOW, routes=["F"])
                self.assertEqual(out["trains"], [])
                self.assertEqual(out["feeds"][FEED], {"ok": False, "age": None, "stale": True})

    def test_line_header_says_unknown_not_zero_when_the_feed_is_too_old_to_draw(self):
        old, _ = self.feed(int(NOW) - trains.DROP_SECONDS - 60)
        with mock.patch("myapp.arrivals.feed_data", return_value=old):
            out = trains.all_trains(now=NOW, routes=["F"])
            line_trains, feeds = lines.live_trains("F", now=NOW)
        self.assertEqual(out["feeds"][FEED]["ok"], False)
        self.assertEqual(out["feeds"][FEED]["age"], trains.DROP_SECONDS + 60)
        self.assertIsNone(line_trains)  # "unknown", not "0 trains running"

    def test_station_board_keeps_the_timetable_when_the_feed_age_is_unknown_or_old(self):
        cases = {**UNKNOWN_AGE, "old": int(NOW) - LIVE_MAX_AGE_SECONDS - 60}
        for label, stamp in cases.items():
            with self.subTest(label):
                data, station = self.feed(stamp, minutes_late=6)
                with mock.patch("myapp.arrivals.feed_data", return_value=data):
                    board = lines.board("F", station, now=NOW)
                rows = board["departures"]["N"]
                self.assertFalse(board["live"])
                self.assertIsNone(board["feed_age"])
                self.assertTrue(rows)
                self.assertTrue(all(r["source"] == "scheduled" for r in rows), rows[:2])

    def test_station_board_uses_a_current_feed(self):
        data, station = self.feed(int(NOW) - 20, minutes_late=6)
        with mock.patch("myapp.arrivals.feed_data", return_value=data):
            board = lines.board("F", station, now=NOW)
        self.assertTrue(board["live"])
        self.assertEqual(board["feed_age"], 20)
        self.assertTrue(any(r["source"] == "live" for r in board["departures"]["N"]))
