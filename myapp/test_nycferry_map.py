"""IN-06 stage 3: NYC Ferry landings on the map with their next scheduled boats (fixture timetable)."""
from datetime import datetime
from pathlib import Path
from unittest import mock

from django.test import SimpleTestCase

from myapp import nycferry, timetable

FIXTURE = Path(__file__).with_name("testdata") / "nycferry_gtfs"
NY = timetable.NEW_YORK
TUE_0750 = datetime(2026, 12, 22, 7, 50, tzinfo=NY)


def install(start="20261214", end="20271231"):
    table = nycferry.compile_feed(FIXTURE, label="fixture")
    for service in table["services"].values():
        service.update(start=start, end=end)
    nycferry.reset()
    with nycferry._lock:
        nycferry._install(table)


class NextBoatsTests(SimpleTestCase):
    def tearDown(self):
        nycferry.reset()

    def test_next_boats_from_each_landing_in_time_order(self):
        install()
        boats = nycferry.next_boats(TUE_0750)
        pier_11 = boats["NF87"]
        self.assertEqual([(b["route"], b["toward"]) for b in pier_11], [("NYCF-ER", "Greenpoint"), ("NYCF-SB", "Red Hook/Atlantic Basin")])
        self.assertEqual(datetime.fromtimestamp(pier_11[0]["at"], NY).strftime("%H:%M"), "08:00")
        self.assertNotIn("NF24", boats)  # Red Hook is the last stop: nothing leaves from it in the fixture

    def test_boats_already_gone_are_not_listed(self):
        install()
        later = nycferry.next_boats(TUE_0750.replace(hour=8, minute=30))
        self.assertNotIn("NF87", later)
        self.assertEqual([b["route"] for b in later["NF17"]], ["NYCF-ER"])  # the 09:00 back from Greenpoint

    def test_a_timetable_that_doesnt_cover_today_shows_nothing(self):
        install(start="20250101", end="20251231")
        self.assertIsNone(nycferry.next_boats(TUE_0750))


class MapApiTests(SimpleTestCase):
    def tearDown(self):
        nycferry.reset()

    def test_landings_lines_and_next_boats(self):
        install()
        real = nycferry.next_boats
        with mock.patch.object(nycferry, "next_boats", lambda now=None: real(TUE_0750)):
            data = self.client.get("/api/nycferry/", HTTP_HOST="localhost").json()
        self.assertTrue(data["ok"] and data["scheduled"] and data["covers_today"])
        self.assertEqual(sorted(data["routes"]), ["NYCF-ER", "NYCF-SB"])
        pier = next(l for l in data["landings"] if l["id"] == "NF87")
        self.assertTrue(pier["accessible"])
        self.assertEqual(len(pier["next"]), 2)
        self.assertTrue(all(len(shape) >= 2 for shapes in data["lines"].values() for shape in shapes))

    def test_not_built_is_a_503(self):
        nycferry.reset()
        with mock.patch.object(nycferry, "network", return_value={"stations": {}, "lines": {}, "names": {}}):
            self.assertEqual(self.client.get("/api/nycferry/", HTTP_HOST="localhost").status_code, 503)
