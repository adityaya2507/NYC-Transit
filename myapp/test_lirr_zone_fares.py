"""LIRR fares by zone, from the official chart ("MTA/Long Island Rail Road Station Fares, effective
January 4, 2026", mta.info/document/194866) and the zone list (mta.info/document/186866)."""

from datetime import datetime
from zoneinfo import ZoneInfo

from django.test import SimpleTestCase

from myapp import fares
from myapp import transit as tr

NY = ZoneInfo("America/New_York")
TUESDAY_8AM = int(datetime(2027, 1, 12, 8, 0, tzinfo=NY).timestamp())
TUESDAY_NOON = int(datetime(2027, 1, 12, 12, 0, tzinfo=NY).timestamp())
NOT_FARE_STATIONS = {"Hillside Facility"}  # a yard in the GTFS, never a rider's stop


def lirr(a, b, depart, minutes=30):
    # West-bound when b is further west: lirr_peak reads the direction from longitude.
    lon = {a: -73.5, b: -73.99} if a != b else {a: -73.5}
    return {"kind": "ride", "mode": "lirr", "route": "LIRR-1", "depart": depart, "arrive": depart + minutes * 60,
            "from": {"name": a, "lon": lon[a]}, "to": {"name": b, "lon": lon.get(b, -73.99)}}


class ZoneTableTest(SimpleTestCase):
    def test_every_station_the_planner_uses_has_a_zone(self):
        names = {s["name"] for s in tr.lirr_stations().values()} - NOT_FARE_STATIONS
        self.assertEqual(sorted(names - set(fares.LIRR_ZONES)), [])

    def test_the_chart_is_symmetric_and_flat_within_zones_4_to_14(self):
        n = len(fares.LIRR_ZONE_ORDER)
        for i in range(n):
            for j in range(n):
                self.assertEqual(fares.LIRR_ZONE_PEAK[i][j], fares.LIRR_ZONE_PEAK[j][i])
                self.assertEqual(fares.LIRR_ZONE_OFF_PEAK[i][j], fares.LIRR_ZONE_OFF_PEAK[j][i])
                if fares.LIRR_ZONE_ORDER[i] >= 4 and fares.LIRR_ZONE_ORDER[j] >= 4:
                    self.assertEqual(fares.LIRR_ZONE_PEAK[i][j], fares.LIRR_ZONE_OFF_PEAK[i][j])

    def test_jamaica_is_zone_3(self):
        self.assertEqual(fares.LIRR_ZONES["Jamaica"], 3)


class ZonePriceTest(SimpleTestCase):
    def price(self, a, b, at):
        return fares.lirr_price(lirr(a, b, at))[0]

    def test_jamaica_to_mineola_is_the_zone_3_to_4_fare(self):
        # Before: Jamaica was taken as Zone 1, so this said $13.50 / $10.00.
        self.assertEqual(self.price("Mineola", "Jamaica", TUESDAY_8AM), 9.00)
        self.assertEqual(self.price("Mineola", "Jamaica", TUESDAY_NOON), 6.75)

    def test_city_terminal_to_nassau_and_suffolk(self):
        self.assertEqual(self.price("Mineola", "Penn Station", TUESDAY_8AM), 13.50)
        self.assertEqual(self.price("Hicksville", "Penn Station", TUESDAY_8AM), 15.25)
        self.assertEqual(self.price("Ronkonkoma", "Penn Station", TUESDAY_8AM), 21.50)
        self.assertEqual(self.price("Ronkonkoma", "Penn Station", TUESDAY_NOON), 16.00)
        self.assertEqual(self.price("Montauk", "Atlantic Terminal", TUESDAY_NOON), 24.50)

    def test_within_the_city_never_more_than_cityticket(self):
        self.assertEqual(self.price("Jamaica", "Penn Station", TUESDAY_8AM), fares.LIRR_CITY_PEAK)
        self.assertEqual(self.price("Far Rockaway", "Penn Station", TUESDAY_8AM), fares.LIRR_CITY_PEAK)
        self.assertEqual(self.price("Far Rockaway", "Jamaica", TUESDAY_NOON), fares.LIRR_CITY_OFF_PEAK)
        # Zone 3 to Zone 3 is cheaper on the chart than CityTicket.
        self.assertEqual(self.price("Bayside", "Jamaica", TUESDAY_8AM), 6.00)
        self.assertEqual(self.price("Bayside", "Jamaica", TUESDAY_NOON), 4.50)

    def test_between_outer_zones_peak_and_off_peak_cost_the_same(self):
        self.assertEqual(self.price("Inwood", "Far Rockaway", TUESDAY_8AM), 3.75)
        self.assertEqual(self.price("Babylon", "Freeport", TUESDAY_8AM), 3.75)
        self.assertEqual(self.price("Ronkonkoma", "Mineola", TUESDAY_8AM), 8.25)
        self.assertEqual(self.price("Ronkonkoma", "Mineola", TUESDAY_NOON), 8.25)

    def test_unknown_station_stays_unpriced(self):
        self.assertIsNone(self.price("Hillside Facility", "Penn Station", TUESDAY_8AM))

    def test_a_priced_lirr_ticket_is_in_the_total_but_not_the_omny_figure(self):
        legs = [lirr("Mineola", "Jamaica", TUESDAY_NOON)]
        trip = fares.trip_fare(legs)
        self.assertEqual(legs[0]["fare_paid"], 6.75)
        self.assertFalse(trip.get("lirr_unpriced"))
        self.assertEqual(trip["omny_total"], 0)
