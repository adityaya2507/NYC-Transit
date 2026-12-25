"""BUG-63: a railroad ride (its own ticket) between two OMNY rides doesn't turn them into a free
subway-to-subway transfer. OMNY's free transfer is subway<->bus and bus<->bus within two hours;
leaving the subway, riding the LIRR or Metro-North and entering the subway again is a new fare."""
from unittest.mock import patch

from django.test import SimpleTestCase

from myapp import fares

LIRR_TICKET = 7.75
MNR_TICKET = 5.00
T0 = 1_800_000_000  # any time; the rules below depend only on the gaps between rides


def subway(route, depart, a="A", b="B"):
    return {"kind": "ride", "mode": "subway", "route": route, "depart": depart, "arrive": depart + 900,
            "from": {"name": a}, "to": {"name": b}}


def bus(route, depart):
    return {"kind": "ride", "mode": "bus", "route": route, "depart": depart, "arrive": depart + 900,
            "from": {"name": "stop 1"}, "to": {"name": "stop 2"}}


def rail(mode, depart):
    return {"kind": "ride", "mode": mode, "route": f"{mode.upper()}-1", "depart": depart, "arrive": depart + 1200,
            "from": {"name": "Jamaica"}, "to": {"name": "Penn Station"}}


def walk(a, b):
    return {"kind": "walk", "from": {"name": a}, "to": {"name": b}}


class OwnTicketBetweenOmnyRides(SimpleTestCase):
    def fare(self, legs):
        with patch.object(fares, "lirr_price", return_value=(LIRR_TICKET, "peak")), \
                patch.object(fares, "_mnr_tickets", side_effect=lambda stretch: [stretch]), \
                patch.object(fares, "mnr_price", return_value=(MNR_TICKET, "peak")):
            result = fares.trip_fare(legs)
        return result, [leg.get("fare_paid") for leg in legs if leg["kind"] == "ride"]

    def test_subway_lirr_subway_pays_the_subway_twice(self):
        legs = [subway("E", T0, b="Jamaica Center"), walk("Sutphin Blvd", "Jamaica"), rail("lirr", T0 + 1200),
                walk("Penn Station", "34 St-Penn Station"), subway("1", T0 + 2700, a="34 St-Penn Station")]
        result, paid = self.fare(legs)
        self.assertEqual(paid, [fares.BASE, LIRR_TICKET, fares.BASE])
        self.assertEqual(result["omny_total"], 2 * fares.BASE)
        self.assertEqual(result["rides_paid"], 2)

    def test_subway_metro_north_subway_pays_the_subway_twice(self):
        legs = [subway("4", T0), rail("mnr", T0 + 1200), subway("6", T0 + 2700)]
        result, paid = self.fare(legs)
        self.assertEqual(paid, [fares.BASE, MNR_TICKET, fares.BASE])
        self.assertEqual(result["omny_total"], 2 * fares.BASE)

    def test_subway_lirr_bus_keeps_the_free_transfer(self):
        result, paid = self.fare([subway("E", T0), rail("lirr", T0 + 1200), bus("Q44", T0 + 2700)])
        self.assertEqual(paid, [fares.BASE, LIRR_TICKET, 0.0])
        self.assertEqual(result["omny_total"], fares.BASE)

    def test_bus_lirr_subway_keeps_the_free_transfer(self):
        result, paid = self.fare([bus("Q44", T0), rail("lirr", T0 + 1200), subway("E", T0 + 2700)])
        self.assertEqual(paid, [fares.BASE, LIRR_TICKET, 0.0])

    def test_bus_lirr_bus_keeps_the_free_transfer(self):
        result, paid = self.fare([bus("Q44", T0), rail("lirr", T0 + 1200), bus("Q10", T0 + 2700)])
        self.assertEqual(paid, [fares.BASE, LIRR_TICKET, 0.0])

    def test_express_bus_after_the_railroad_steps_up_from_a_local_bus(self):
        result, paid = self.fare([bus("Q44", T0), rail("lirr", T0 + 1200), bus("QM2", T0 + 2700)])
        self.assertEqual(paid, [fares.BASE, LIRR_TICKET, fares.EXPRESS - fares.BASE])
        self.assertIn("express_step_up", result["notes"])

    def test_out_of_the_two_hour_window_pays_again(self):
        result, paid = self.fare([bus("Q44", T0), rail("lirr", T0 + 1200), bus("Q10", T0 + fares.TRANSFER_WINDOW_SECONDS + 60)])
        self.assertEqual(paid, [fares.BASE, LIRR_TICKET, fares.BASE])

    def test_subway_change_without_a_railroad_is_still_free(self):
        result, paid = self.fare([subway("A", T0), subway("C", T0 + 1000)])
        self.assertEqual(paid, [fares.BASE, 0.0])
