"""Offline snapshot lifetime checks at the cache boundary, after parsing."""
import os
import threading
import weakref
from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase

from . import arrivals, bustime, mta

PROFILE = os.environ.get("CX31_PROFILE") == "1"
REFRESHES = 100 if PROFILE else 4
PAYLOAD_BYTES = 2 * 1024 * 1024 if PROFILE else 4096
JOIN_SECONDS = 5


class Payload:
    """Weak-referenceable stand-in for the data owned by a parsed record."""

    def __init__(self):
        self.body = bytearray(PAYLOAD_BYTES)


class FeedRetentionTests(SimpleTestCase):
    def setUp(self):
        self.records = weakref.WeakSet()

    def record(self):
        item = Payload()
        self.records.add(item)
        return item

    def test_train_refresh_releases_old_data_and_exits(self):
        workers = []

        def worker(**kwargs):
            thread = threading.Thread(**kwargs)
            workers.append(thread)
            return thread

        def parse(raw, prefix, station):
            return {"trips": [self.record()], "prefix": prefix}

        subway = next(feed for feed in arrivals.FEEDS if feed not in arrivals.RAIL_FEEDS)
        feeds = [subway, *arrivals.RAIL_FEEDS]
        local_threads = SimpleNamespace(Event=threading.Event, Thread=worker)
        with patch.multiple(arrivals, _cache={}, _fetching={}, _failed={}, threading=local_threads,
                            fetch_feed=lambda feed: b"fixture", parse_feed_full=parse):
            for feed in feeds:
                arrivals.feed_data(feed)
            self.assertEqual(len(self.records), len(feeds))
            for _ in range(REFRESHES):
                for feed in feeds:
                    stamp, old = arrivals._cache[feed]
                    now = stamp + arrivals.FEED_TTL_SECONDS + 1
                    self.assertIs(arrivals.feed_data(feed, now=now), old)
                    thread = workers.pop()
                    thread.join(JOIN_SECONDS)
                    self.assertFalse(thread.is_alive())
                    self.assertNotIn(feed, arrivals._fetching)
                    self.assertIsNot(arrivals._cache[feed][1], old)
                    del old
                    self.assertEqual(len(self.records), len(feeds))

    def test_bus_refresh_releases_old_positions(self):
        fleet = {"at": 0, "vehicles": [], "error": None}
        with patch.multiple(bustime, _fleet=fleet, fetch_vehicle_positions=lambda: [self.record()]):
            bustime.fleet()
            for _ in range(REFRESHES):
                previous = weakref.ref(fleet["vehicles"][0])
                fleet["at"] = 0
                bustime.fleet()
                self.assertIsNone(previous())
                self.assertEqual(len(self.records), 1)

    def test_alert_invalidation_releases_old_rows(self):
        with patch.object(mta, "_alerts_cache", {"at": 0, "alerts": None}), \
                patch.object(mta.ServiceAlert.objects, "all", new=lambda: [self.record()]):
            mta.all_alerts()
            for _ in range(REFRESHES):
                mta.forget_alerts()
                self.assertEqual(len(self.records), 0)
                mta.all_alerts()
                self.assertEqual(len(self.records), 1)
