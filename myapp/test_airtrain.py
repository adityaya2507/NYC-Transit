"""IN-07: trips to or from the JFK terminals carry the AirTrain's verified fare, outside the total."""
from unittest.mock import patch

from django.test import SimpleTestCase

from myapp import airtrain, planner

TERMINAL_4 = (40.6441, -73.7822)
TERMINAL_8 = (40.6467, -73.7890)
TIMES_SQ = (40.7580, -73.9855)
HOWARD_BEACH = (40.6605, -73.8302)
JAMAICA = (40.6990, -73.8084)


class AirTrainInfoTests(SimpleTestCase):
    def test_terminals_are_inside_and_the_rail_stations_outside(self):
        self.assertTrue(airtrain.at_terminals(TERMINAL_4) and airtrain.at_terminals(TERMINAL_8))
        self.assertFalse(any(airtrain.at_terminals(p) for p in (HOWARD_BEACH, JAMAICA, TIMES_SQ, None)))

    def test_note_to_and_from_the_airport(self):
        to = airtrain.info(TIMES_SQ, TERMINAL_4)
        self.assertEqual((to["fare"], to["in_total"], to["direction"], to["timed"]), (8.75, False, "to_airport", False))
        self.assertEqual(airtrain.info(TERMINAL_4, TIMES_SQ)["direction"], "from_airport")
        self.assertIsNone(airtrain.info(TIMES_SQ, HOWARD_BEACH))


class TripApiTests(SimpleTestCase):
    def get(self, url):
        fake = {"options": [], "no_service": True, "timed": True}
        with patch.object(planner, "plan_timed", return_value=fake):
            return self.client.get(url, HTTP_HOST="localhost").json()

    def test_trip_to_jfk_carries_the_note_and_total_is_untouched(self):
        data = self.get(f"/api/trip/?lat={TIMES_SQ[0]}&lon={TIMES_SQ[1]}&to_lat={TERMINAL_4[0]}&to_lon={TERMINAL_4[1]}")
        self.assertEqual(data["airtrain"]["fare"], 8.75)
        self.assertFalse(data["airtrain"]["in_total"])

    def test_other_trips_have_no_note(self):
        data = self.get(f"/api/trip/?lat={TIMES_SQ[0]}&lon={TIMES_SQ[1]}&to_lat={JAMAICA[0]}&to_lon={JAMAICA[1]}")
        self.assertNotIn("airtrain", data)
