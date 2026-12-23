"""Metro-North fares inside New York City, from official MTA rules (CityTicket and the Zone 2
intermediate fare). Trips leaving the city stay unpriced."""

from datetime import datetime
from zoneinfo import ZoneInfo

from django.test import SimpleTestCase

from myapp import fares, mnr
from myapp import transit as tr

NY = ZoneInfo("America/New_York")


def at(y, m, d, hh, mm):
    return int(datetime(y, m, d, hh, mm, tzinfo=NY).timestamp())


def ride(a, b, depart, minutes=15, route="MNR-1"):
    return {"kind": "ride", "mode": "mnr", "route": route, "depart": depart, "arrive": depart + minutes * 60,
            "from": tr._place(a), "to": tr._place(b)}


SUBWAY = {"kind": "ride", "route": "4", "from": {"name": "Grand Central-42 St"}, "to": {"name": "Wall St"}}
TUESDAY, SATURDAY = (2027, 1, 12), (2027, 1, 16)


class _Bundled(SimpleTestCase):
    def setUp(self):
        mnr.reset()
        for fn in (tr.lines, tr._stations, tr._graph):
            fn.cache_clear()


class StationListTests(_Bundled):
    def test_official_station_names_match_the_feed(self):
        for sid, name in {**fares.MNR_ZONE_1, **fares.MNR_ZONE_2}.items():
            self.assertEqual(tr.station(sid)["name"], name, sid)

    def test_city_stations_are_south_of_the_city_line(self):
        # Wakefield is the northernmost Bronx stop; Mt Vernon West (Westchester) is not in the list.
        city = {**fares.MNR_ZONE_1, **fares.MNR_ZONE_2}
        outside = [s for sid, s in tr.mnr_stations().items() if sid not in city]
        self.assertTrue(all(s["name"] not in city.values() for s in outside))
        self.assertTrue(any(s["name"] == "Mt Vernon West" for s in outside))


class InCityFareTests(_Bundled):
    def test_grand_central_to_fordham_morning_inbound_is_peak(self):
        legs = [ride("MN56", "MN1", at(*TUESDAY, 8, 20), route="MNR-2")]
        fare = fares.trip_fare(legs)
        self.assertEqual((legs[0]["fare_paid"], legs[0]["mnr_period"]), (fares.MNR_CITY_PEAK, "peak"))
        self.assertEqual((fare["total"], fare["omny_total"], fare["mnr_unpriced"]), (7.25, 0.0, False))

    def test_midday_and_weekend_are_off_peak(self):
        for day, hour in ((TUESDAY, 12), (SATURDAY, 8)):
            legs = [ride("MN1", "MN56", at(*day, hour, 0), route="MNR-2")]
            fares.trip_fare(legs)
            self.assertEqual((legs[0]["fare_paid"], legs[0]["mnr_period"]), (fares.MNR_CITY_OFF_PEAK, "off_peak"), day)

    def test_evening_outbound_and_reverse_peak_morning_from_grand_central(self):
        for hour in (17, 7):
            legs = [ride("MN1", "MN11", at(*TUESDAY, hour, 10))]
            fares.trip_fare(legs)
            self.assertEqual(legs[0]["mnr_period"], "peak", hour)

    def test_bronx_to_bronx_is_the_flat_intermediate_fare(self):
        legs = [ride("MN9", "MN16", at(*TUESDAY, 8, 0))]
        fare = fares.trip_fare(legs)
        self.assertEqual((legs[0]["fare_paid"], legs[0]["mnr_period"], fare["total"]), (3.50, "any", 3.50))

    def test_then_the_subway_pays_one_omny_fare_kept_apart(self):
        legs = [ride("MN11", "MN1", at(*TUESDAY, 12, 0)), dict(SUBWAY, depart=at(*TUESDAY, 12, 30), arrive=at(*TUESDAY, 12, 45))]
        fare = fares.trip_fare(legs)
        self.assertEqual(fare["total"], fares.MNR_CITY_OFF_PEAK + fares.BASE)
        self.assertEqual(fare["omny_total"], fares.BASE)  # the railroad ticket is never an OMNY tap
        self.assertEqual(legs[1]["fare_paid"], fares.BASE)

    def test_change_of_direction_needs_two_tickets(self):
        # Marble Hill -> Harlem-125 St (inbound), then Harlem-125 St -> Fordham (outbound).
        noon = at(*TUESDAY, 12, 0)
        legs = [ride("MN11", "MN4", noon), ride("MN4", "MN56", noon + 1800, route="MNR-2")]
        fare = fares.trip_fare(legs)
        self.assertEqual([l["fare_paid"] for l in legs], [5.25, 5.25])
        self.assertEqual(fare["total"], 10.50)

    def test_same_direction_change_is_one_ticket(self):
        # Harlem line to Fordham then a New Haven train onward in the same direction stays one ticket.
        noon = at(*TUESDAY, 12, 0)
        legs = [ride("MN1", "MN4", noon, 10, "MNR-2"), ride("MN4", "MN56", noon + 900, 10, "MNR-3")]
        fare = fares.trip_fare(legs)
        self.assertEqual([l["fare_paid"] for l in legs], [5.25, 0.0])
        self.assertEqual(fare["total"], 5.25)


class OutsideTheCityTests(_Bundled):
    def test_westchester_stays_unpriced(self):
        white_plains = next(sid for sid, s in tr.mnr_stations().items() if s["name"] == "White Plains")
        legs = [ride(white_plains, "MN1", at(*TUESDAY, 8, 0), 40, "MNR-2")]
        fare = fares.trip_fare(legs)
        self.assertIsNone(legs[0]["fare_paid"])  # never a made-up number
        self.assertTrue(fare["mnr_unpriced"])
        self.assertEqual(fare["total"], 0.0)

    def test_a_city_ticket_and_an_unpriced_one_mark_the_trip_unpriced(self):
        noon = at(*TUESDAY, 12, 0)
        yonkers = next(sid for sid, s in tr.mnr_stations().items() if s["name"] == "Yonkers")
        legs = [ride("MN56", "MN4", noon, 10, "MNR-2"), ride("MN4", yonkers, noon + 1200, 25)]
        fare = fares.trip_fare(legs)
        self.assertEqual([l["fare_paid"] for l in legs], [5.25, None])
        self.assertTrue(fare["mnr_unpriced"])
