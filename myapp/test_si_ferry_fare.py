"""CL-61 / BUG-85: one fare from a Staten Island local bus, over the SIR and the ferry, into Lower Manhattan.

NYCT tariff, Special Transfer Rules, Appendix IV (effective 4 Jan 2026, mta.info/document/195641)."""
from django.test import SimpleTestCase

from . import fares
from . import transit as tr

ST_GEORGE, GREAT_KILLS, SOUTH_FERRY, BOWLING_GREEN, FULTON_45, CHAMBERS_1 = "501", "513", "330", "414", "412", "327"
MIN = 60


def ride(route, a, b, depart, arrive, mode=None):
    leg = {"kind": "ride", "route": route, "from": {"id": a, "name": tr.station_name(a) if a else ""},
           "to": {"id": b, "name": tr.station_name(b) if b else ""}, "depart": depart, "arrive": arrive}
    if mode:
        leg["mode"] = mode
    return leg


def bus(route, depart, arrive):
    return {"kind": "ride", "mode": "bus", "route": route, "from": {"name": "a stop"}, "to": {"name": "a stop"},
            "depart": depart, "arrive": arrive}


def walk(a, b):
    return {"kind": "walk", "from": {"id": a, "name": tr.station_name(a)}, "to": {"id": b, "name": tr.station_name(b)},
            "how": "outside"}


def to_manhattan(onward, start=0, first=None, sir_from=GREAT_KILLS):
    """A Staten Island bus (or `first`), the SIR to St George, the ferry, then `onward` legs."""
    head = first if first is not None else [bus("S78", start, start + 15 * MIN)]
    return [*head,
            ride("SI", sir_from, ST_GEORGE, start + 20 * MIN, start + 45 * MIN),
            ride("SIF", ST_GEORGE, SOUTH_FERRY, start + 50 * MIN, start + 75 * MIN, mode="ferry"),
            *onward]


class SiFerryCorridorTests(SimpleTestCase):
    def test_bus_sir_ferry_then_the_4_at_bowling_green_is_one_fare(self):
        legs = to_manhattan([walk(SOUTH_FERRY, BOWLING_GREEN), ride("4", BOWLING_GREEN, "383", 80 * MIN, 118 * MIN)])
        fare = fares.trip_fare(legs)
        self.assertEqual((fare["total"], fare["rides_paid"]), (3.0, 1))
        self.assertEqual(legs[-1]["fare_paid"], 0.0)
        self.assertTrue(legs[-1]["si_ferry_transfer"])
        self.assertIn(fares.SI_FERRY_TRANSFER_NOTE, fare["notes"])
        self.assertNotIn("second_fare", fare["notes"])

    def test_the_1_at_south_ferry_and_a_change_inside_stay_one_fare(self):
        legs = to_manhattan([ride("1", SOUTH_FERRY, CHAMBERS_1, 80 * MIN, 88 * MIN),
                             ride("2", CHAMBERS_1, "317", 90 * MIN, 100 * MIN)])
        self.assertEqual(fares.trip_fare(legs)["total"], 3.0)

    def test_the_m15_from_the_ferry_is_free_too(self):
        legs = to_manhattan([bus("M15", 80 * MIN, 110 * MIN)])
        self.assertEqual(fares.trip_fare(legs)["total"], 3.0)

    def test_a_station_the_appendix_does_not_list_is_a_second_fare(self):
        legs = to_manhattan([walk(SOUTH_FERRY, CHAMBERS_1), ride("1", CHAMBERS_1, "317", 90 * MIN, 100 * MIN)])
        fare = fares.trip_fare(legs)
        self.assertEqual(fare["total"], 6.0)
        self.assertIn("second_fare", fare["notes"])

    def test_fulton_st_is_the_lower_manhattan_complex_not_the_g_in_brooklyn(self):
        manhattan = to_manhattan([walk(SOUTH_FERRY, FULTON_45), ride("4", FULTON_45, "383", 90 * MIN, 120 * MIN)])
        self.assertEqual(fares.trip_fare(manhattan)["total"], 3.0)
        brooklyn = to_manhattan([walk(SOUTH_FERRY, "292"), ride("G", "292", "282", 100 * MIN, 110 * MIN)])
        self.assertEqual(fares.trip_fare(brooklyn)["total"], 6.0)

    def test_boarding_the_sir_at_tompkinsville_is_not_the_corridor(self):
        """Appendix IV(1)/(2): the SIR is boarded "at any station between Tottenville and Stapleton" (Muse, #173)."""
        legs = to_manhattan([walk(SOUTH_FERRY, BOWLING_GREEN), ride("4", BOWLING_GREEN, "383", 80 * MIN, 118 * MIN)],
                            sir_from="502")
        fare = fares.trip_fare(legs)
        self.assertEqual(fare["total"], 6.0)
        self.assertNotIn(fares.SI_FERRY_TRANSFER_NOTE, fare["notes"])

    def test_a_third_ride_after_the_corridor_m15_is_a_second_fare(self):
        legs = to_manhattan([bus("M15", 80 * MIN, 95 * MIN), ride("6", "403", "401", 100 * MIN, 110 * MIN)])
        fare = fares.trip_fare(legs)
        self.assertEqual(fare["total"], 6.0)
        self.assertIn("second_fare", fare["notes"])

    def test_a_bus_not_on_the_list_is_a_second_fare(self):
        legs = to_manhattan([bus("M5", 80 * MIN, 110 * MIN)])
        self.assertEqual(fares.trip_fare(legs)["total"], 6.0)

    def test_over_two_hours_after_the_bus_fare_is_a_second_fare(self):
        legs = to_manhattan([walk(SOUTH_FERRY, BOWLING_GREEN), ride("4", BOWLING_GREEN, "383", 125 * MIN, 160 * MIN)])
        self.assertEqual(fares.trip_fare(legs)["total"], 6.0)

    def test_a_fare_paid_on_the_sir_itself_carries_the_subway(self):
        """Appendix IV covers a fare paid on a Staten Island bus. A ride that starts on the SIR was left at $6 here;
        the Passenger Tariff's Section VI ("SIR to and from Subway: Free transfer within two hours of SIR or subway
        fare payment", effective 4 Jan 2026) makes it $3 (CL-74, BUG-102)."""
        legs = to_manhattan([walk(SOUTH_FERRY, BOWLING_GREEN), ride("4", BOWLING_GREEN, "383", 80 * MIN, 118 * MIN)], first=[])
        self.assertEqual(fares.trip_fare(legs)["total"], 3.0)

    def test_an_express_bus_first_is_not_the_corridor(self):
        legs = to_manhattan([walk(SOUTH_FERRY, BOWLING_GREEN), ride("4", BOWLING_GREEN, "383", 80 * MIN, 118 * MIN)],
                            first=[bus("SIM1C", 0, 15 * MIN)])
        self.assertNotIn(fares.SI_FERRY_TRANSFER_NOTE, fares.trip_fare(legs)["notes"])

    def test_a_ride_in_between_breaks_the_corridor(self):
        legs = [bus("S78", 0, 15 * MIN), ride("SI", GREAT_KILLS, ST_GEORGE, 20 * MIN, 45 * MIN), bus("S40", 47 * MIN, 55 * MIN),
                ride("SIF", ST_GEORGE, SOUTH_FERRY, 60 * MIN, 85 * MIN, mode="ferry"),
                walk(SOUTH_FERRY, BOWLING_GREEN), ride("4", BOWLING_GREEN, "383", 90 * MIN, 118 * MIN)]
        self.assertNotIn(fares.SI_FERRY_TRANSFER_NOTE, fares.trip_fare(legs)["notes"])

    def test_staten_island_bound_subway_ferry_sir_and_a_bus_is_one_fare(self):
        legs = to_staten_island([ride("4", "383", BOWLING_GREEN, 0, 38 * MIN), walk(BOWLING_GREEN, SOUTH_FERRY)])
        fare = fares.trip_fare(legs)
        self.assertEqual((fare["total"], fare["rides_paid"]), (3.0, 1))
        self.assertEqual([leg.get("fare_paid") for leg in legs if leg["kind"] == "ride"], [3.0, 0.0, 0.0, 0.0])

    def test_staten_island_bound_the_free_bus_is_one_of_the_listed_routes(self):
        """Appendix IV(3) lists the buses (S51/81 ... S89). The S79-SBS and a paired limited number count; the S44
        isn't listed, so it's the subway fare's ordinary transfer, not the corridor's (Muse, #173)."""
        for route in ("S79-SBS", "S81", "S89"):
            with self.subTest(route=route):
                legs = to_staten_island([ride("4", "383", BOWLING_GREEN, 0, 38 * MIN), walk(BOWLING_GREEN, SOUTH_FERRY)],
                                        bus_route=route)
                fares.trip_fare(legs)
                self.assertTrue(legs[-1].get("si_ferry_transfer"))
        legs = to_staten_island([ride("4", "383", BOWLING_GREEN, 0, 38 * MIN), walk(BOWLING_GREEN, SOUTH_FERRY)],
                                bus_route="S44")
        fares.trip_fare(legs)
        self.assertNotIn("si_ferry_transfer", legs[-1])

    def test_staten_island_bound_from_a_manhattan_local_bus(self):
        self.assertEqual(fares.trip_fare(to_staten_island([bus("M15", 0, 30 * MIN)]))["total"], 3.0)

    def test_staten_island_bound_off_at_tompkinsville_the_bus_is_not_the_corridor_one(self):
        """Appendix IV's free bus is for leaving the SIR between Stapleton and Tottenville. At Tompkinsville the
        bus is the subway fare's ordinary transfer (still unused here), so the total is the same."""
        legs = to_staten_island([ride("4", "383", BOWLING_GREEN, 0, 38 * MIN), walk(BOWLING_GREEN, SOUTH_FERRY)],
                                sir_to="502")
        self.assertEqual(fares.trip_fare(legs)["total"], 3.0)
        self.assertNotIn("si_ferry_transfer", legs[-1])

    def test_staten_island_bound_after_two_hours_is_a_second_fare(self):
        legs = to_staten_island([ride("4", "383", BOWLING_GREEN, 0, 38 * MIN), walk(BOWLING_GREEN, SOUTH_FERRY)],
                                late=60 * MIN)
        self.assertGreater(fares.trip_fare(legs)["total"], 3.0)


def to_staten_island(head, sir_to=GREAT_KILLS, late=0, bus_route="S78"):
    return [*head, ride("SIF", SOUTH_FERRY, ST_GEORGE, 45 * MIN, 70 * MIN, mode="ferry"),
            ride("SI", ST_GEORGE, sir_to, 75 * MIN + late, 100 * MIN + late),
            bus(bus_route, 105 * MIN + late, 115 * MIN + late)]
