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


def _walk(a, b, minutes):
    return {"kind": "walk", "from": a, "to": b, "minutes": minutes}


def _ride(route, a, b):
    return {"kind": "ride", "route": route, "from": a, "to": b, "minutes": 20, "toward": ["X"]}


HB = {"id": "198", "name": "Howard Beach-JFK Airport", "lat": HOWARD_BEACH[0], "lon": HOWARD_BEACH[1]}
T4 = {"id": None, "name": None, "lat": TERMINAL_4[0], "lon": TERMINAL_4[1]}
T8 = {"id": None, "name": None, "lat": TERMINAL_8[0], "lon": TERMINAL_8[1]}
TSQ = {"id": None, "name": None, "lat": TIMES_SQ[0], "lon": TIMES_SQ[1]}
STOP = {"id": None, "name": "Terminal 8", "lat": 40.6466, "lon": -73.7892, "bus_stop": "1"}
LEAVE = 1_500_000_000


def _a_train_option():
    """Times Sq -> A -> Howard Beach -> a 69-minute 'walk' to Terminal 4 (what the planner gives)."""
    return {"legs": [_walk(TSQ, {"id": "1"}, 3), _ride("A", {"id": "1"}, HB), _walk(HB, T4, 69)],
            "minutes": 100, "leave_at": LEAVE, "arrive_at": LEAVE + 100 * 60, "walk_m": 4600}


def _bus_option():
    """Reaches the terminals on the Q3: no AirTrain."""
    return {"legs": [_walk(TSQ, {"id": "1"}, 3), _ride("Q3", {"id": "1"}, STOP), _walk(STOP, T8, 2)],
            "minutes": 80, "leave_at": LEAVE, "arrive_at": LEAVE + 80 * 60, "walk_m": 300}


class OptionTests(SimpleTestCase):
    """Review of #44: the note goes on the options that use the AirTrain, and the hour's walk becomes it."""

    def test_the_a_train_option_takes_the_airtrain_instead_of_walking_an_hour(self):
        option = _a_train_option()
        airtrain.annotate({"options": [option]}, 64)
        leg = option["legs"][-1]
        self.assertEqual((leg["how"], leg["minutes"], leg["walked_minutes"]), ("airtrain", airtrain.ALLOWANCE_MIN, 69))
        self.assertFalse(leg["airtrain"]["timed"])
        self.assertEqual(option["airtrain"]["direction"], "to_airport")
        self.assertFalse(option["airtrain"]["in_total"])
        self.assertTrue(option["times_estimated"])
        saved = 69 - airtrain.ALLOWANCE_MIN
        self.assertEqual(option["minutes"], 100 - saved)
        self.assertEqual(option["arrive_at"], LEAVE + (100 - saved) * 60)
        self.assertEqual(option["leave_at"], LEAVE)
        self.assertEqual(option["walk_m"], 4600 - 69 * 64)

    def test_a_bus_to_the_terminals_gets_no_note(self):
        option = _bus_option()
        before = repr(option)
        airtrain.annotate({"options": [option]}, 64)
        self.assertEqual(repr(option), before)

    def test_from_the_airport_the_first_walk_becomes_the_airtrain_and_you_leave_later(self):
        option = {"legs": [_walk(T8, HB, 58), _ride("A", HB, {"id": "184"})], "minutes": 90,
                  "leave_at": LEAVE, "arrive_at": LEAVE + 90 * 60, "walk_m": 3800}
        airtrain.annotate({"options": [option]}, 64)
        saved = 58 - airtrain.ALLOWANCE_MIN
        self.assertEqual(option["airtrain"]["direction"], "from_airport")
        self.assertEqual(option["leave_at"], LEAVE + saved * 60)
        self.assertEqual(option["arrive_at"], LEAVE + 90 * 60)

    def test_lirr_jamaica_counts_and_a_walk_from_jamaica_center_does_not(self):
        jamaica = {"id": "L1", "name": "Jamaica", "lat": 40.6995, "lon": -73.8085}
        center = {"id": "278", "name": "Jamaica Center-Parsons/Archer", "lat": 40.7021, "lon": -73.8011}
        self.assertEqual(airtrain.airtrain_leg({"legs": [_walk(jamaica, T4, 50)]}), (0, "to_airport"))
        self.assertIsNone(airtrain.airtrain_leg({"legs": [_walk(center, T4, 50)]}))


class TripApiTests(SimpleTestCase):
    def get(self, url, options=()):
        fake = {"options": list(options), "no_service": not options, "timed": True}
        with patch.object(planner, "plan_timed", return_value=fake):
            return self.client.get(url, HTTP_HOST="localhost").json()

    def test_only_the_option_that_uses_the_airtrain_carries_the_note(self):
        data = self.get(f"/api/trip/?lat={TIMES_SQ[0]}&lon={TIMES_SQ[1]}&to_lat={TERMINAL_4[0]}&to_lon={TERMINAL_4[1]}",
                        [_bus_option(), _a_train_option()])
        self.assertNotIn("airtrain", data)
        bus, a_train = data["options"]
        self.assertNotIn("airtrain", bus)
        self.assertEqual(a_train["airtrain"]["fare"], 8.75)
        self.assertFalse(a_train["airtrain"]["in_total"])
        self.assertEqual(a_train["legs"][-1]["how"], "airtrain")

    def test_other_trips_are_untouched(self):
        option = _a_train_option()
        option["legs"][-1]["to"] = {"id": None, "name": None, "lat": JAMAICA[0], "lon": JAMAICA[1]}
        data = self.get(f"/api/trip/?lat={TIMES_SQ[0]}&lon={TIMES_SQ[1]}&to_lat={JAMAICA[0]}&to_lon={JAMAICA[1]}", [option])
        self.assertNotIn("airtrain", data["options"][0])
