"""CL-74: what a trip costs, table by table, against the official rules (ChatGPT's sprint item 5 on #3).

Sources (each row below cites one; recorded with their dates in docs/fare-rules.md):
- [FARES] mta.info/fares-tolls/subway-bus (fetched 28-29 Dec 2026): $3 subway and local bus, $7.25 express;
  "one free transfer within two hours of paying your fare ... subway to bus, bus to subway, or bus to bus";
  express step-up = the difference; Lexington Av/59 St <-> Lexington Av/63 St free out-of-system transfer.
- [TARIFF] NYCT Passenger Tariff, effective 4 Jan 2026 (mta.info/document/195636). Section V: local bus <-> local
  bus (different route), local bus <-> subway, express -> local bus or subway, local/subway -> express (step-up),
  express -> express (different route), each one transfer within two hours. Section VI: "SIR to and from Subway:
  Free transfer within two hours of SIR or subway fare payment"; local bus <-> SIR free; express bus -> SIR free;
  SIR -> express bus with a step-up.
- [APPX] Special Transfer Rules, effective 4 Jan 2026 (mta.info/document/195641). Appendix I: the two free
  out-of-system subway transfers (Lexington Av, Junius St/Livonia Av) within two hours. Appendix IV(1): a fare paid
  on a Staten Island local bus carries the SIR (boarded Tottenville-Stapleton), and then a Lower Manhattan subway
  station or the M15/M20/M55, free. Appendix IV(3): Staten Island-bound, a fare paid at a subway station or on a
  Manhattan local bus carries the SIR from St George and then a listed Staten Island bus.
- [SIR] fares.py's module docstring: the SIR fare is collected only at St George and Tompkinsville.
- [SIF] The Staten Island Ferry is free (NYC DOT, nyc.gov/html/dot/html/ferrybus/sif-traveler-info.shtml).
- [NYCF] NYC Ferry: its own ticket, $5.00 one way (its GTFS fare), changes within 120 minutes free.
- [LIRR] LIRR CityTicket inside the city: $5.25 off-peak (fares.LIRR_CITY_OFF_PEAK; test_lirr_zone_fares).

BUG-102 (found on #273): after an SIR fare paid at St George and the ferry, the R at Whitehall St was free (by
accident, as "a change inside the subway") but the 4 at Bowling Green cost $3 more. [TARIFF] VI makes both free.
"""
from datetime import datetime
from unittest.mock import patch

from django.test import SimpleTestCase

from myapp import fares, timetable

NY = timetable.NEW_YORK
T0 = int(datetime(2026, 12, 30, 11, 0, tzinfo=NY).timestamp())  # a Wednesday, off-peak
MIN = 60
TWO_HOURS = 2 * 3600
NYC_FERRY_PRICE = 5.00

# Station ids (myapp/data/stations.json)
ST_GEORGE, TOMPKINSVILLE, STAPLETON, NEW_DORP, GREAT_KILLS, TOTTENVILLE = "501", "502", "503", "510", "513", "522"
WHITEHALL, SOUTH_FERRY, BOWLING_GREEN, WALL_ST, FULTON = "23", "330", "414", "413", "412"
TIMES_SQ, PENN, GRAND_CENTRAL, UNION_SQ = "317", "318", "402", "117"
LEX_59, LEX_63, JUNIUS, LIVONIA = "7", "223", "349", "135"
WHITEHALL_LANDING = SOUTH_FERRY  # the ferry's Manhattan end (the planner uses 330)


def ride(route, a, b, at, minutes=10, mode=None):
    leg = {"kind": "ride", "route": route, "from": {"id": a}, "to": {"id": b}, "depart": T0 + at * MIN,
           "arrive": T0 + (at + minutes) * MIN}
    if mode:
        leg["mode"] = mode
    return leg


def walk(a, b, how="outside"):
    return {"kind": "walk", "from": {"id": a}, "to": {"id": b}, "minutes": 3, "how": how}


def subway(route, a, b, at, minutes=10):
    return ride(route, a, b, at, minutes)


def bus(route, at, minutes=10):
    return ride(route, None, None, at, minutes, mode="bus")


def sir(a, b, at, minutes=25):
    return ride("SI", a, b, at, minutes)


def ferry(to_staten_island, at):
    a, b = (WHITEHALL_LANDING, ST_GEORGE) if to_staten_island else (ST_GEORGE, WHITEHALL_LANDING)
    return ride("SIF", a, b, at, 25, mode="ferry")


def nycferry(route, at, minutes=20):
    return ride(route, None, None, at, minutes, mode="nycferry")


def lirr(a, b, at, minutes=20):
    leg = ride("LIRR-1", None, None, at, minutes, mode="lirr")
    leg["from"], leg["to"] = {"name": a, "lon": -73.99 if a == "Penn Station" else -73.81}, \
        {"name": b, "lon": -73.99 if b == "Penn Station" else -73.81}
    return leg


def shuttle(at):
    return ride("SHUTTLE", None, None, at, 10, mode="shuttle")


# (name, legs, expected OMNY total, source). Totals are what a full-fare OMNY rider pays.
CASES = [
    # --- subway and local bus [FARES] [TARIFF] V
    ("subway alone", [subway("1", TIMES_SQ, UNION_SQ, 0)], 3.00, "FARES"),
    ("change trains inside the subway", [subway("1", TIMES_SQ, UNION_SQ, 0), subway("L", UNION_SQ, UNION_SQ, 12)], 3.00, "FARES"),
    ("three trains inside the subway", [subway("1", TIMES_SQ, UNION_SQ, 0), subway("4", UNION_SQ, BOWLING_GREEN, 12),
                                        subway("5", BOWLING_GREEN, FULTON, 30)], 3.00, "FARES"),
    ("walk out and back into the subway", [subway("N", TIMES_SQ, UNION_SQ, 0), walk(UNION_SQ, GRAND_CENTRAL),
                                          subway("7", GRAND_CENTRAL, TIMES_SQ, 20)], 6.00, "FARES"),
    ("Lex/59 -> Lex/63 out of system", [subway("N", TIMES_SQ, LEX_59, 0), walk(LEX_59, LEX_63),
                                       subway("F", LEX_63, LEX_63, 15)], 3.00, "APPX I"),
    ("Lex/63 -> Lex/59 out of system", [subway("F", LEX_63, LEX_63, 0), walk(LEX_63, LEX_59),
                                       subway("N", LEX_59, TIMES_SQ, 15)], 3.00, "APPX I"),
    ("Junius St -> Livonia Av out of system", [subway("3", TIMES_SQ, JUNIUS, 0), walk(JUNIUS, LIVONIA),
                                              subway("L", LIVONIA, LIVONIA, 50)], 3.00, "APPX I"),
    ("Livonia Av -> Junius St out of system", [subway("L", LIVONIA, LIVONIA, 0), walk(LIVONIA, JUNIUS),
                                              subway("3", JUNIUS, TIMES_SQ, 15)], 3.00, "APPX I"),
    ("local bus alone", [bus("M15", 0)], 3.00, "FARES"),
    ("Select Bus Service alone", [bus("M15-SBS", 0)], 3.00, "FARES"),
    ("bus -> bus", [bus("M15", 0), bus("M14A", 20)], 3.00, "TARIFF V"),
    ("bus -> bus at 1h59", [bus("M15", 0), bus("M14A", 119)], 3.00, "TARIFF V"),
    ("bus -> bus after two hours", [bus("M15", 0), bus("M14A", 125)], 6.00, "TARIFF V"),
    ("bus -> subway", [bus("M15", 0), subway("6", UNION_SQ, GRAND_CENTRAL, 20)], 3.00, "TARIFF V"),
    ("subway -> bus", [subway("6", GRAND_CENTRAL, UNION_SQ, 0), bus("M14A", 15)], 3.00, "TARIFF V"),
    ("subway -> bus after two hours", [subway("6", GRAND_CENTRAL, UNION_SQ, 0), bus("M14A", 130)], 6.00, "TARIFF V"),
    ("bus -> subway -> bus: one transfer only", [bus("M15", 0), subway("6", UNION_SQ, GRAND_CENTRAL, 20),
                                                bus("M42", 40)], 6.00, "FARES"),
    ("bus -> bus -> bus: one transfer only", [bus("M15", 0), bus("M14A", 15), bus("M42", 30)], 6.00, "FARES"),
    ("subway -> bus -> bus", [subway("1", TIMES_SQ, UNION_SQ, 0), bus("M14A", 15), bus("M15", 30)], 6.00, "FARES"),
    ("subway -> bus -> subway", [subway("1", TIMES_SQ, UNION_SQ, 0), bus("M14A", 15),
                                 subway("L", UNION_SQ, UNION_SQ, 30)], 6.00, "FARES"),
    # --- express bus [FARES] [TARIFF] V
    ("express bus alone", [bus("BM1", 0, 40)], 7.25, "FARES"),
    ("subway -> express bus: step-up", [subway("1", TIMES_SQ, UNION_SQ, 0), bus("X27", 20, 40)], 7.25, "TARIFF V"),
    ("local bus -> express bus: step-up", [bus("M15", 0), bus("QM2", 20, 40)], 7.25, "TARIFF V"),
    ("express bus -> subway", [bus("BxM1", 0, 40), subway("4", GRAND_CENTRAL, UNION_SQ, 45)], 7.25, "TARIFF V"),
    ("express bus -> local bus", [bus("BxM1", 0, 40), bus("M15", 45)], 7.25, "TARIFF V"),
    ("express bus -> express bus", [bus("X27", 0, 40), bus("X28", 45, 30)], 7.25, "TARIFF V"),
    ("express bus -> subway after two hours", [bus("BxM1", 0, 40), subway("4", GRAND_CENTRAL, UNION_SQ, 130)], 10.25,
     "TARIFF V"),
    ("subway -> express bus after two hours", [subway("1", TIMES_SQ, UNION_SQ, 0), bus("X27", 125, 40)], 10.25,
     "TARIFF V"),
    # --- Staten Island Railway [SIR] [TARIFF] VI
    ("SIR between unfared stations", [sir(GREAT_KILLS, NEW_DORP, 0, 6)], 0.00, "SIR"),
    ("SIR Tottenville -> Stapleton", [sir(TOTTENVILLE, STAPLETON, 0, 35)], 0.00, "SIR"),
    ("SIR to St George", [sir(GREAT_KILLS, ST_GEORGE, 0)], 3.00, "SIR"),
    ("SIR from St George", [sir(ST_GEORGE, GREAT_KILLS, 0)], 3.00, "SIR"),
    ("SIR from Tompkinsville", [sir(TOMPKINSVILLE, NEW_DORP, 0)], 3.00, "SIR"),
    ("SIR to Tompkinsville", [sir(NEW_DORP, TOMPKINSVILLE, 0)], 3.00, "SIR"),
    ("SIR -> ferry -> R at Whitehall", [sir(GREAT_KILLS, ST_GEORGE, 0), ferry(False, 30),
                                       subway("R", WHITEHALL, TIMES_SQ, 60, 20)], 3.00, "TARIFF VI"),
    ("SIR -> ferry -> 4 at Bowling Green (BUG-102)", [sir(NEW_DORP, ST_GEORGE, 0), ferry(False, 30),
                                                    walk(WHITEHALL_LANDING, BOWLING_GREEN),
                                                    subway("4", BOWLING_GREEN, GRAND_CENTRAL, 62, 12)], 3.00, "TARIFF VI"),
    ("SIR -> ferry -> 1 at South Ferry", [sir(GREAT_KILLS, ST_GEORGE, 0), ferry(False, 30),
                                         walk(WHITEHALL_LANDING, SOUTH_FERRY),
                                         subway("1", SOUTH_FERRY, TIMES_SQ, 60, 20)], 3.00, "TARIFF VI"),
    ("SIR -> ferry -> 2 at Wall St", [sir(GREAT_KILLS, ST_GEORGE, 0), ferry(False, 30), walk(WHITEHALL_LANDING, WALL_ST),
                                     subway("2", WALL_ST, TIMES_SQ, 64, 15)], 3.00, "TARIFF VI"),
    ("SIR from Tompkinsville -> ferry -> 4", [sir(TOMPKINSVILLE, ST_GEORGE, 0, 3), ferry(False, 10),
                                             walk(WHITEHALL_LANDING, BOWLING_GREEN),
                                             subway("4", BOWLING_GREEN, GRAND_CENTRAL, 40, 12)], 3.00, "TARIFF VI"),
    ("SIR -> ferry -> subway after two hours", [sir(GREAT_KILLS, ST_GEORGE, 0), ferry(False, 30),
                                               walk(WHITEHALL_LANDING, BOWLING_GREEN),
                                               subway("4", BOWLING_GREEN, GRAND_CENTRAL, 125)], 6.00, "TARIFF VI"),
    ("SIR -> ferry -> subway -> bus: one transfer only", [sir(GREAT_KILLS, ST_GEORGE, 0), ferry(False, 30),
                                                         walk(WHITEHALL_LANDING, BOWLING_GREEN),
                                                         subway("4", BOWLING_GREEN, GRAND_CENTRAL, 62, 12),
                                                         bus("M42", 80)], 6.00, "FARES"),
    ("SIR -> ferry -> R -> bus: the R used the transfer", [sir(GREAT_KILLS, ST_GEORGE, 0), ferry(False, 30),
                                                           subway("R", WHITEHALL, UNION_SQ, 60, 12), bus("M14A", 80)],
     6.00, "TARIFF VI"),
    ("SIR -> ferry -> M15", [sir(GREAT_KILLS, ST_GEORGE, 0), ferry(False, 30), bus("M15", 60)], 3.00, "TARIFF VI"),
    ("subway -> ferry -> SIR", [subway("1", TIMES_SQ, SOUTH_FERRY, 0, 20), ferry(True, 25),
                                sir(ST_GEORGE, GREAT_KILLS, 55)], 3.00, "APPX IV(3)"),
    ("subway -> ferry -> SIR -> S78", [subway("1", TIMES_SQ, SOUTH_FERRY, 0, 20), ferry(True, 25),
                                       sir(ST_GEORGE, GREAT_KILLS, 55), bus("S78", 82)], 3.00, "APPX IV(3)"),
    ("Manhattan bus -> ferry -> SIR", [bus("M15", 0), ferry(True, 25), sir(ST_GEORGE, GREAT_KILLS, 55)], 3.00,
     "APPX IV(3)"),
    ("Staten Island bus -> SIR to St George", [bus("S79-SBS", 0), sir(GREAT_KILLS, ST_GEORGE, 15)], 3.00, "TARIFF VI"),
    ("Staten Island bus -> SIR -> ferry -> 4", [bus("S79-SBS", 0), sir(GREAT_KILLS, ST_GEORGE, 15), ferry(False, 45),
                                                walk(WHITEHALL_LANDING, BOWLING_GREEN),
                                                subway("4", BOWLING_GREEN, GRAND_CENTRAL, 75, 12)], 3.00, "APPX IV(1)"),
    ("Staten Island bus -> SIR -> ferry -> M20", [bus("S79-SBS", 0), sir(GREAT_KILLS, ST_GEORGE, 15), ferry(False, 45),
                                                  bus("M20", 75)], 3.00, "APPX IV(1)"),
    ("SIR at St George -> Staten Island bus", [sir(ST_GEORGE, GREAT_KILLS, 0), bus("S78", 30)], 3.00, "TARIFF VI"),
    ("SIR -> express bus: step-up", [sir(GREAT_KILLS, ST_GEORGE, 0), bus("SIM1", 30, 40)], 7.25, "TARIFF VI"),
    ("express bus -> SIR", [bus("SIM1", 0, 40), sir(ST_GEORGE, GREAT_KILLS, 45)], 7.25, "TARIFF VI"),
    # --- Staten Island Ferry [SIF]
    ("Staten Island Ferry alone", [ferry(False, 0)], 0.00, "SIF"),
    ("ferry -> subway", [ferry(False, 0), walk(WHITEHALL_LANDING, BOWLING_GREEN),
                         subway("4", BOWLING_GREEN, GRAND_CENTRAL, 30)], 3.00, "SIF"),
    ("subway -> ferry", [subway("1", TIMES_SQ, SOUTH_FERRY, 0, 20), ferry(True, 25)], 3.00, "SIF"),
    ("ferry -> Staten Island bus", [ferry(True, 0), bus("S40", 30)], 3.00, "SIF"),
    # --- replacement shuttle bus (CL-38, D-014)
    ("subway -> shuttle -> subway", [subway("N", TIMES_SQ, UNION_SQ, 0), shuttle(12),
                                     subway("N", UNION_SQ, UNION_SQ, 25)], 3.00, "D-014"),
]

# NYC Ferry and the LIRR are their own tickets: (name, legs, total, OMNY part, source).
OWN_TICKET_CASES = [
    ("NYC Ferry alone", [nycferry("NYCF-ER", 0)], NYC_FERRY_PRICE, 0.00, "NYCF"),
    ("NYC Ferry -> NYC Ferry within 120 min", [nycferry("NYCF-ER", 0), nycferry("NYCF-SB", 30)], NYC_FERRY_PRICE, 0.00,
     "NYCF"),
    ("NYC Ferry -> NYC Ferry after 120 min", [nycferry("NYCF-ER", 0), nycferry("NYCF-SB", 125)], 2 * NYC_FERRY_PRICE,
     0.00, "NYCF"),
    ("NYC Ferry -> subway: no transfer", [nycferry("NYCF-ER", 0), subway("7", GRAND_CENTRAL, TIMES_SQ, 30)],
     NYC_FERRY_PRICE + 3.00, 3.00, "NYCF"),
    ("subway -> NYC Ferry: no transfer", [subway("7", TIMES_SQ, GRAND_CENTRAL, 0), nycferry("NYCF-ER", 20)],
     NYC_FERRY_PRICE + 3.00, 3.00, "NYCF"),
    ("bus -> NYC Ferry -> bus", [bus("M15", 0), nycferry("NYCF-ER", 20), bus("B32", 50)], NYC_FERRY_PRICE + 3.00, 3.00,
     "NYCF"),
    ("LIRR in the city, off-peak", [lirr("Penn Station", "Jamaica", 0)], fares.LIRR_CITY_OFF_PEAK, 0.00, "LIRR"),
    ("LIRR -> subway: no transfer", [lirr("Penn Station", "Jamaica", 0), subway("E", "279", "279", 30)],
     fares.LIRR_CITY_OFF_PEAK + 3.00, 3.00, "LIRR"),
    ("subway -> LIRR: no transfer", [subway("E", PENN, PENN, 0), lirr("Penn Station", "Jamaica", 15)],
     fares.LIRR_CITY_OFF_PEAK + 3.00, 3.00, "LIRR"),
    ("subway -> LIRR -> subway: two fares", [subway("1", TIMES_SQ, PENN, 0), lirr("Penn Station", "Jamaica", 10),
                                             subway("E", "279", "279", 40)], fares.LIRR_CITY_OFF_PEAK + 6.00, 6.00,
     "LIRR, BUG-63"),
]


class FareTableTests(SimpleTestCase):
    """Every row of CASES and OWN_TICKET_CASES: the OMNY total (and the railroad or NYC Ferry ticket)."""

    def test_omny_fares(self):
        for name, legs, total, source in CASES:
            with self.subTest(name, source=source):
                result = fares.trip_fare(legs)
                self.assertEqual(result["total"], total, f"{name} [{source}]: {[leg.get('fare_paid') for leg in legs]}")
                self.assertEqual(result["omny_total"], total, name)

    def test_own_tickets(self):
        with patch.object(fares, "nycferry_price", return_value=NYC_FERRY_PRICE):
            for name, legs, total, omny, source in OWN_TICKET_CASES:
                with self.subTest(name, source=source):
                    result = fares.trip_fare(legs)
                    self.assertEqual((result["total"], result["omny_total"]), (total, omny), name)

    def test_there_are_at_least_sixty_combinations(self):
        self.assertGreaterEqual(len(CASES) + len(OWN_TICKET_CASES), 60)


class SirTransferTests(SimpleTestCase):
    """BUG-102: the SIR -> subway transfer is the rider's one free transfer, wherever they board in Lower Manhattan."""

    def test_the_subway_after_the_sir_is_a_free_transfer_and_uses_it(self):
        legs = [sir(NEW_DORP, ST_GEORGE, 0), ferry(False, 30), walk(WHITEHALL_LANDING, BOWLING_GREEN),
                subway("4", BOWLING_GREEN, GRAND_CENTRAL, 62, 12)]
        result = fares.trip_fare(legs)
        self.assertEqual([leg.get("fare_paid") for leg in legs if leg["kind"] == "ride"], [3.0, 0.0, 0.0])
        self.assertNotIn("second_fare", result["notes"])

    def test_whitehall_and_bowling_green_cost_the_same(self):
        r_train = [sir(GREAT_KILLS, ST_GEORGE, 0), ferry(False, 30), subway("R", WHITEHALL, TIMES_SQ, 60, 20)]
        four = [sir(GREAT_KILLS, ST_GEORGE, 0), ferry(False, 30), walk(WHITEHALL_LANDING, BOWLING_GREEN),
                subway("4", BOWLING_GREEN, TIMES_SQ, 62, 18)]
        self.assertEqual(fares.trip_fare(r_train)["total"], fares.trip_fare(four)["total"])
