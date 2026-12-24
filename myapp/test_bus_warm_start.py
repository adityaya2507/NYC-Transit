"""IN-17: the bus schedule starts loading at start-up, not on the first trip that needs a bus."""
from unittest.mock import patch

from django.test import SimpleTestCase

from myapp import buses


class WarmStartTests(SimpleTestCase):
    def setUp(self):
        self.saved = dict(buses._state)
        buses._state.update({"buses": None, "loading": False, "error": None})

    def tearDown(self):
        buses._state.clear()
        buses._state.update(self.saved)

    def test_it_loads_in_the_background_once_the_timetable_is_done(self):
        busy = iter([True, True, False])
        with patch.object(buses, "load", return_value="schedule") as load, \
                patch.object(buses, "WARM_START_POLL_SECONDS", 0.01):
            buses.warm_start(busy=lambda: next(busy)).join(timeout=5)
            buses.current(wait_seconds=5)
        load.assert_called_once()
        self.assertEqual(buses._state["buses"], "schedule")

    def test_a_broken_busy_check_still_loads(self):
        def broken():
            raise RuntimeError("no timetable")
        with patch.object(buses, "load", return_value="schedule"):
            buses.warm_start(busy=broken).join(timeout=5)
            buses.current(wait_seconds=5)
        self.assertEqual(buses._state["buses"], "schedule")

    def test_it_gives_up_waiting_and_loads_anyway(self):
        with patch.object(buses, "load", return_value="schedule"), \
                patch.object(buses, "WARM_START_MAX_WAIT_SECONDS", 0.05), \
                patch.object(buses, "WARM_START_POLL_SECONDS", 0.01):
            buses.warm_start(busy=lambda: True).join(timeout=5)
            buses.current(wait_seconds=5)
        self.assertEqual(buses._state["buses"], "schedule")

    def test_wsgi_starts_it(self):
        from pathlib import Path
        text = (Path(buses.__file__).parent.parent / "nyctransit" / "wsgi.py").read_text()
        self.assertIn("buses.warm_start(", text)
