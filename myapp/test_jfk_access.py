"""CL-70 (Gemini's C09 on #3, BUG-48): getting to and from the JFK terminals.

There is no verified pedestrian path from the terminals to the city's streets: the terminals are joined
to Howard Beach and Jamaica by the AirTrain, and to each other by the free AirTrain loop, not by
sidewalks. On main, a trip from Terminal 4 walked 19 minutes along airport roads to the Q6 at
"Eastern Rd/Building 77" (the cargo area), the typical planner's starts were 58-minute walks to Laurelton and
Locust Manor, and a trip to Terminal 4 walked 8 minutes from the Q3's Terminal 8 stop to Terminal 4.

Now, from a point at the terminals: the subway and the LIRR are reached only by the AirTrain (Howard Beach,
Sutphin Blvd-Archer Av, Jamaica), planned at airtrain.ALLOWANCE_MIN and marked not timed; a bus is
boarded only at a stop that is a short walk from that point (TERMINAL_WALK_M). Both directions, both planners.
"""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from django.test import SimpleTestCase

from myapp import airtrain, planner, timetable, transit as tr
from myapp.map_data import distance_km

FIXTURE = Path(__file__).with_name("testdata") / "timetable_2017.json.gz"
WEDNESDAY_10AM = datetime(2017, 7, 12, 10, 0, tzinfo=timetable.NEW_YORK)
TERMINALS = {
    "T1": (40.6432, -73.7898), "T4": (40.6441, -73.7822), "T5": (40.6457, -73.7766),
    "T7": (40.6487, -73.7832), "T8": (40.6467, -73.7890),
    "T5 east": (40.6430, -73.7744),  # the journey matrix's spread around Terminals 4 and 5 (east of the old box)
}
PENN = "318"
HOWARD_BEACH, SUTPHIN, JAMAICA_LIRR = "198", "279", "L102"
METRES_PER_KM = 1000
LEG_SUM_TOLERANCE_MIN = 1.5  # rounding of leg minutes


def _point(end):
    end = end or {}
    return (end["lat"], end["lon"]) if end.get("lat") is not None and end.get("lon") is not None else None


def _airport_walks(option):
    """Street walks with an end at the terminals that are longer than a walk along one terminal frontage."""
    bad = []
    for leg in option.get("legs") or []:
        if leg.get("kind") != "walk" or leg.get("how") == "airtrain":
            continue
        a, b = _point(leg.get("from")), _point(leg.get("to"))
        if a and b and (airtrain.at_terminals(a) or airtrain.at_terminals(b)) \
                and distance_km(a, b) * METRES_PER_KM > airtrain.TERMINAL_WALK_M:
            bad.append(leg)
    return bad


def _summary(option):
    return " ".join(f"{leg.get('how') or leg.get('route') or leg.get('kind')}:{(leg.get('to') or {}).get('name')}"
                    for leg in option.get("legs") or [])


class StartPointTests(SimpleTestCase):
    def test_from_a_terminal_the_subway_is_reached_by_the_airtrain_only(self):
        for name, point in TERMINALS.items():
            starts = dict(tr.access_points(None, point, skip=tr.rail_stations()))
            self.assertEqual(set(starts), {HOWARD_BEACH, SUTPHIN}, name)  # never Laurelton or Locust Manor
            self.assertTrue(all(m == airtrain.ALLOWANCE_MIN for m in starts.values()), (name, starts))

    def test_the_lirr_is_reached_at_jamaica(self):
        subway_only = set(tr._stations()) - set(tr.rail_stations())
        self.assertEqual(dict(tr.access_points(None, TERMINALS["T4"], skip=subway_only)), {JAMAICA_LIRR: airtrain.ALLOWANCE_MIN})

    def test_step_free_leaves_out_a_station_whose_elevator_is_out(self):
        starts = dict(tr.access_points(None, TERMINALS["T4"], step_free=True, skip=tr.rail_stations(), blocked={HOWARD_BEACH}))
        self.assertEqual(set(starts), {SUTPHIN})

    def test_places_outside_the_terminals_are_unchanged(self):
        howard_beach_street = (40.6604, -73.8303)
        self.assertEqual(tr.access_points(None, howard_beach_street)[0][0], HOWARD_BEACH)
        self.assertLess(tr.access_points(None, howard_beach_street)[0][1], 5)


class TerminalAreaTests(SimpleTestCase):
    def test_the_terminal_area_includes_terminal_5_and_not_the_cargo_area(self):
        self.assertTrue(airtrain.at_terminals((40.6413, -73.7781)))  # Codex's JFK fixture
        self.assertTrue(airtrain.at_terminals(TERMINALS["T5 east"]))
        self.assertFalse(airtrain.at_terminals((40.65118, -73.766303)))  # Eastern Rd/Building 77


class NoWalkTests(SimpleTestCase):
    """For /api/walk/ (Codex on #273): T4 <-> T8 got an 803 m estimate and T4 <-> Howard Beach a 69 min one."""

    def test_no_walk_off_the_terminal_frontage(self):
        howard_beach = (40.6605, -73.8302)
        for a, b in ((TERMINALS["T4"], TERMINALS["T8"]), (TERMINALS["T4"], howard_beach)):
            self.assertTrue(airtrain.no_walk(a, b) and airtrain.no_walk(b, a), (a, b))

    def test_every_pair_of_terminals_by_identity_not_radius(self):
        # Codex on #273: T1 and T8 are 395 m apart, under TERMINAL_WALK_M, with no pedestrian path between them.
        names = [n for n in TERMINALS if n != "T5 east"]
        for a in names:
            for b in names:
                if a != b:
                    self.assertTrue(airtrain.no_walk(TERMINALS[a], TERMINALS[b]), (a, b))
        self.assertEqual(airtrain.terminal_of(TERMINALS["T5 east"]), "5")
        self.assertIsNone(airtrain.terminal_of((40.6605, -73.8302)))

    def test_a_bus_stop_at_another_terminal_is_not_walkable(self):
        t8_stop = (40.646928, -73.788956)  # the Q3's Terminal 8 stop
        near = [(395.0, "t8")]
        where = lambda found: t8_stop
        self.assertEqual(airtrain.walkable_stops(TERMINALS["T1"], near, where), [])
        self.assertEqual(airtrain.walkable_stops(TERMINALS["T8"], [(25.0, "t8")], where), [(25.0, "t8")])

    def test_a_walk_along_one_terminal_or_elsewhere_is_left_alone(self):
        self.assertFalse(airtrain.no_walk(TERMINALS["T8"], (40.646928, -73.788956)))  # to the Q3's Terminal 8 stop
        self.assertFalse(airtrain.no_walk((40.7580, -73.9855), (40.7527, -73.9772)))


class BusStopTests(SimpleTestCase):
    def test_only_stops_a_short_walk_from_the_terminal(self):
        near = [(150.0, "t8"), (600.0, "t8-from-t4"), (1500.0, "building-77")]
        self.assertEqual(airtrain.walkable_stops(TERMINALS["T8"], near), [(150.0, "t8")])
        self.assertEqual(airtrain.walkable_stops(TERMINALS["T4"], [(600.0, "t8"), (1500.0, "building-77")]), [])

    def test_elsewhere_every_stop_is_kept(self):
        near = [(150.0, "a"), (1500.0, "b")]
        self.assertEqual(airtrain.walkable_stops((40.7580, -73.9855), near), near)
        self.assertEqual(airtrain.walkable_stops(None, near), near)


class PlannerTests(SimpleTestCase):
    """Every terminal to and from Penn Station, timed and typical, through the AirTrain note as /api/trip/ does."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = timetable.Timetable(timetable._read(FIXTURE))

    def timed(self, **ask):
        with patch("myapp.timetable.current", return_value=self.table), \
                patch.object(timetable, "downloads_allowed", return_value=False):
            result = planner.plan_timed(depart=WEDNESDAY_10AM, live=False, table=self.table, **ask)
        tr._airtrain_note(result, ask.get("location"), ask.get("goal_point"), ask.get("start"), ask.get("goal"),
                          when=WEDNESDAY_10AM)
        return result

    def typical(self, **ask):
        with patch("myapp.timetable.current", return_value=self.table), \
                patch.object(timetable, "downloads_allowed", return_value=False):
            result = tr.plan_trip(buses=True, when=WEDNESDAY_10AM, **ask)
        tr._airtrain_note(result, ask.get("location"), ask.get("goal_point"), ask.get("start"), ask.get("goal"))
        return result

    def check(self, label, result, direction):
        options = result["options"]
        self.assertTrue(options, label)
        for option in options:
            self.assertEqual(_airport_walks(option), [], f"{label}: {_summary(option)}")
            stops = {(leg.get(end) or {}).get("name") for leg in option["legs"] for end in ("from", "to")}
            self.assertNotIn("Eastern Rd/Building 77", stops, label)
        by_airtrain = [o for o in options if o.get("airtrain")]
        self.assertTrue(by_airtrain, f"{label}: no AirTrain option in {[_summary(o) for o in options]}")
        for option in by_airtrain:
            self.assertEqual(option["airtrain"]["direction"], direction, label)
            self.assertFalse(option["airtrain"]["in_total"], label)
            step = [leg for leg in option["legs"] if leg.get("how") == "airtrain"]
            self.assertEqual(len(step), 1, label)
            self.assertEqual(step[0]["minutes"], airtrain.ALLOWANCE_MIN, label)
            # the card's total is the steps' total (Gemini's card-vs-steps mismatch)
            legs = sum(leg.get("minutes") or 0 for leg in option["legs"])
            self.assertLessEqual(abs(option["minutes"] - legs), LEG_SUM_TOLERANCE_MIN, f"{label}: {option['minutes']} vs {legs}")

    def test_from_every_terminal_to_penn(self):
        for name, point in TERMINALS.items():
            self.check(f"timed {name}->Penn", self.timed(location=point, goal=PENN), "from_airport")
            self.check(f"typical {name}->Penn", self.typical(location=point, goal=PENN), "from_airport")

    def test_from_penn_to_every_terminal(self):
        for name, point in TERMINALS.items():
            self.check(f"timed Penn->{name}", self.timed(start=PENN, goal_point=point), "to_airport")
            self.check(f"typical Penn->{name}", self.typical(start=PENN, goal_point=point), "to_airport")

    def test_a_bus_from_the_terminal_8_stop_still_counts_at_terminal_8(self):
        # The Q3's stop is at Terminal 8: a rider there may take it (a 1-minute walk); one at Terminal 4 may not.
        q3 = lambda r: [o for o in r["options"] if any(leg.get("route") == "Q3" for leg in o["legs"])]
        self.assertEqual([_summary(o) for o in q3(self.timed(start=PENN, goal_point=TERMINALS["T4"]))], [])


class AirTrainOnlyTests(SimpleTestCase):
    """Trips that are only the AirTrain. Before: Terminal 4 -> Terminal 8 rode the E, the F and an hour of Q3 (typical)
    or walked 18 min along the cargo roads (timed); Sutphin Blvd -> Terminal 4 rode the J to Broadway Junction and the
    A back to Howard Beach; Terminal 4 -> Jamaica walked 58 min to Locust Manor."""

    def api(self, query):
        with patch.object(planner, "plan_timed", return_value=None):  # typical times, as right after a wake
            return self.client.get(f"/api/trip/?{query}&modes=subway", HTTP_HOST="localhost").json()

    def only(self, data):
        self.assertTrue(data["options"], data)
        first = data["options"][0]
        self.assertTrue(first.get("airtrain_only"), [_summary(o) for o in data["options"]])
        self.assertEqual(first["fare"]["omny_total"], 0.0)  # never an OMNY tap
        self.assertNotIn("airtrain", first)  # no "not included in the fare shown" note beside the card (Codex on #273)
        steps = [leg for leg in first["legs"] if leg.get("how") == "airtrain"]
        self.assertEqual(len(steps), 1)
        self.assertEqual(first["minutes"], round(sum(leg["minutes"] for leg in first["legs"])))
        self.assertTrue(all(o["minutes"] < first["minutes"] for o in data["options"][1:]))
        return first

    def test_between_terminals_is_the_free_airtrain(self):
        t4, t8 = TERMINALS["T4"], TERMINALS["T8"]
        first = self.only(self.api(f"lat={t4[0]}&lon={t4[1]}&to_lat={t8[0]}&to_lon={t8[1]}"))
        self.assertEqual(len(first["legs"]), 1)
        # free between terminals: the card, the step and the fare notes all say so (Codex on #273: the step said 8.75)
        self.assertEqual((first["fare"]["total"], first["legs"][0]["airtrain"]["fare"], first["fare"]["notes"]), (0.0, 0.0, []))

    def test_to_and_from_the_airtrain_stations(self):
        t4 = TERMINALS["T4"]
        for query, station in (
                (f"lat={t4[0]}&lon={t4[1]}&to={JAMAICA_LIRR}", "Jamaica"),
                (f"lat={t4[0]}&lon={t4[1]}&to={HOWARD_BEACH}", "Howard Beach-JFK Airport"),
                (f"from={SUTPHIN}&to_lat={t4[0]}&to_lon={t4[1]}", "Sutphin Blvd-Archer Av-JFK Airport")):
            first = self.only(self.api(query))
            # the AirTrain is the whole trip, so the card's fare is its $8.75 (not "free"), outside OMNY
            self.assertEqual((first["fare"]["total"], first["fare"]["airtrain"]), (airtrain.FARE, airtrain.FARE), query)
            self.assertEqual(first["fare"]["notes"], [airtrain.AIRTRAIN_FARE_NOTE], query)
            self.assertEqual([leg["airtrain"]["fare"] for leg in first["legs"] if leg.get("how") == "airtrain"], [airtrain.FARE])
            names = {(leg.get(end) or {}).get("name") for leg in first["legs"] for end in ("from", "to")}
            self.assertIn(station, names, query)

    def test_a_place_by_howard_beach_walks_the_last_minute(self):
        t4, street = TERMINALS["T4"], (40.6604, -73.8303)
        first = self.only(self.api(f"lat={street[0]}&lon={street[1]}&to_lat={t4[0]}&to_lon={t4[1]}"))
        self.assertEqual([leg.get("how") for leg in first["legs"]], [None, "airtrain"])
        self.assertLess(first["walk_m"], airtrain.TERMINAL_WALK_M)

    def test_a_timed_answer_gets_times(self):
        t4 = TERMINALS["T4"]
        timed = {"options": [], "timed": True, "basis": "timetable"}
        leave = 1499868000
        with patch.object(planner, "plan_timed", return_value={**timed, "options": [{"legs": [], "minutes": 99}]}):
            data = self.client.get(f"/api/trip/?lat={t4[0]}&lon={t4[1]}&to={JAMAICA_LIRR}&depart={leave}&modes=subway",
                                   HTTP_HOST="localhost").json()
        first = data["options"][0]
        self.assertTrue(first["airtrain_only"])
        self.assertEqual((first["leave_at"], first["arrive_at"]), (leave, leave + airtrain.ALLOWANCE_MIN * 60))
        self.assertEqual(len(data["options"]), 1)  # the 99-minute option is dropped

    def test_the_same_terminal_is_no_airtrain_trip(self):
        t4 = TERMINALS["T4"]
        data = self.api(f"lat={t4[0]}&lon={t4[1]}&to_lat={t4[0]}&to_lon={t4[1]}")
        self.assertFalse(any(o.get("airtrain_only") for o in data.get("options", [])), data)
        near = (t4[0] + 0.0005, t4[1])  # ~55 m along the same frontage
        self.assertIsNone(airtrain.direct_option({"id": None, "lat": t4[0], "lon": t4[1]},
                                                 {"id": None, "lat": near[0], "lon": near[1]}, tr._stations(), lambda m: 1))

    def test_step_free_airtrain_is_graded_but_never_verified(self):
        from myapp import accessibility
        t4 = TERMINALS["T4"]
        clear = accessibility.Status(blocked=frozenset(), known=True)
        with patch.object(accessibility, "status", return_value=clear):
            data = self.api(f"lat={t4[0]}&lon={t4[1]}&to={HOWARD_BEACH}&step_free=1")
        first = data["options"][0]
        self.assertTrue(first["airtrain_only"])
        self.assertEqual(first["accessibility"]["status"], accessibility.UNVERIFIED)
        self.assertIn(airtrain.AIRTRAIN_ACCESS_UNVERIFIED, first["accessibility"]["reasons"])
        self.assertEqual(data["step_free_status"], accessibility.UNVERIFIED)
        blocked = accessibility.Status(blocked=frozenset({HOWARD_BEACH}), known=True)
        with patch.object(accessibility, "status", return_value=blocked):
            data = self.api(f"lat={t4[0]}&lon={t4[1]}&to={HOWARD_BEACH}&step_free=1")
        self.assertEqual(data["options"][0]["accessibility"]["status"], accessibility.NOT_STEP_FREE)

    def test_ordinary_trips_get_no_airtrain_only_option(self):
        self.assertIsNone(airtrain.direct_option({"id": None, "lat": 40.7580, "lon": -73.9855},
                                                 {"id": PENN, "name": "34 St-Penn Station"}, tr._stations(), lambda m: 1))
        far = (40.7000, -73.9000)  # a terminal to a place nowhere near Howard Beach or Jamaica: the planners decide
        self.assertIsNone(airtrain.direct_option({"id": None, "lat": TERMINALS["T4"][0], "lon": TERMINALS["T4"][1]},
                                                 {"id": None, "lat": far[0], "lon": far[1]}, tr._stations(), lambda m: 1))

    def test_the_airtrain_step_is_not_a_long_walk_waiting_for_buses(self):
        t4 = TERMINALS["T4"]
        from myapp import buses
        with patch.object(buses, "status", return_value={"ready": False}):
            data = self.api(f"lat={t4[0]}&lon={t4[1]}&to={HOWARD_BEACH}")
        self.assertNotIn("bus_pending", data)
