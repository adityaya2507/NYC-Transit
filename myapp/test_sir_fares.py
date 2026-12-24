"""IN-08: Staten Island Railway fares are collected only at St George and Tompkinsville."""
from django.test import SimpleTestCase

from myapp import fares

ST_GEORGE, TOMPKINSVILLE, GREAT_KILLS, TOTTENVILLE, NEW_DORP = "501", "502", "513", "522", "510"


def sir(a, b, depart=1000):
    return {"kind": "ride", "route": "SI", "depart": depart, "arrive": depart + 1200, "from": {"id": a, "name": a}, "to": {"id": b, "name": b}}


def bus(route="S79-SBS", depart=3000):
    return {"kind": "ride", "mode": "bus", "route": route, "depart": depart, "arrive": depart + 900, "from": {"name": "x"}, "to": {"name": "y"}}


class SirFareTests(SimpleTestCase):
    def test_ride_between_other_stations_is_free(self):
        legs = [sir(TOTTENVILLE, GREAT_KILLS)]
        fare = fares.trip_fare(legs)
        self.assertEqual((fare["total"], legs[0]["fare_paid"], legs[0]["sir_free"]), (0.0, 0.0, True))

    def test_to_or_from_st_george_or_tompkinsville_pays(self):
        for a, b in ((TOTTENVILLE, ST_GEORGE), (TOMPKINSVILLE, NEW_DORP), (ST_GEORGE, GREAT_KILLS)):
            self.assertEqual(fares.trip_fare([sir(a, b)])["total"], fares.BASE, (a, b))

    def test_a_free_ride_then_a_bus_pays_one_fare(self):
        legs = [sir(TOTTENVILLE, NEW_DORP), bus()]
        fare = fares.trip_fare(legs)
        self.assertEqual((fare["total"], legs[1]["fare_paid"]), (fares.BASE, fares.BASE))

    def test_unknown_station_ids_are_charged_as_before(self):
        leg = {"kind": "ride", "route": "SI", "depart": 0, "arrive": 600, "from": {"name": "a"}, "to": {"name": "b"}}
        self.assertEqual(fares.trip_fare([leg])["total"], fares.BASE)

    def test_station_ids_are_the_right_stations(self):
        from myapp.stations import catalog

        names = {s["id"]: s["name"] for s in catalog()["stations"]}
        self.assertEqual((names[ST_GEORGE], names[TOMPKINSVILLE]), ("St George", "Tompkinsville"))
