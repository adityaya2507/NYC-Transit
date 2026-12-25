"""BUG-75 (CL-53): a trip's walking metres count the walk, not the MTA's minimum change time."""
from django.test import SimpleTestCase

from . import transit as tr

LEX_63 = "223"  # Lexington Av/63 St (F, M, Q)
LEX_59_456 = "400"  # 59 St (4, 5, 6): a street walk away, a free transfer the MTA lists at 5 minutes
FIFTY_SEVENTH = "224"  # 57 St (F, M)
SEVENTY_SEVENTH = "398"  # 77 St (6)
CHAMBERS_JZ = "105"  # Chambers St (J, Z), joined inside to Brooklyn Bridge-City Hall
BROOKLYN_BRIDGE = "411"
STREET_WALK_MINUTES = 4.4  # the walk alone from Lexington Av/63 St to 59 St
STREET_WALK_METRES = 282  # 4.4 minutes on foot
MTA_STREET_MINUTES = 5.0  # CL-48's floor on that change
STEP_FREE_EXTRA_MINUTES = tr.STEP_FREE_CHANGE_SECONDS / 60


def walk(a, b, minutes, **extra):
    return {"kind": "walk", "from": {"id": a, "name": tr.station_name(a)},
            "to": {"id": b, "name": tr.station_name(b)}, "minutes": minutes, **extra}


def metres(minutes):
    return round(minutes * tr.WALK_KM_PER_MIN * tr.METERS_PER_KM / tr.WALK_DETOUR)


class WalkMetresTests(SimpleTestCase):
    def walk_m(self, *legs):
        return tr._metrics(list(legs), {})["walk_m"]

    def test_the_street_walk_alone_is_what_the_graph_plans(self):
        self.assertEqual(tr.passage_minutes(LEX_63, LEX_59_456, STREET_WALK_MINUTES), MTA_STREET_MINUTES)
        self.assertEqual(metres(STREET_WALK_MINUTES), STREET_WALK_METRES)

    def test_street_change_floor_is_not_metres(self):
        # Codex's CX-26 case 64: the 5-minute floor showed as 320 m, 38 m more than the walk.
        leg = walk(LEX_63, LEX_59_456, MTA_STREET_MINUTES, transfer=True, how=tr.WALK_OUTSIDE)
        self.assertEqual(self.walk_m(leg), STREET_WALK_METRES)

    def test_elevator_time_is_not_metres(self):
        leg = walk(LEX_63, LEX_59_456, MTA_STREET_MINUTES + STEP_FREE_EXTRA_MINUTES, transfer=True)
        self.assertEqual(self.walk_m(leg), STREET_WALK_METRES)
        inside = walk(CHAMBERS_JZ, BROOKLYN_BRIDGE, 3.0 + STEP_FREE_EXTRA_MINUTES, transfer=True)
        self.assertEqual(self.walk_m(inside), metres(3.0))

    def test_passage_inside_a_complex_keeps_the_mta_time(self):
        # The two stations' points are nearly the same spot; the corridor between them isn't.
        self.assertTrue(tr.same_complex(CHAMBERS_JZ, BROOKLYN_BRIDGE))
        self.assertEqual(self.walk_m(walk(CHAMBERS_JZ, BROOKLYN_BRIDGE, 3.0, transfer=True)), metres(3.0))

    def test_a_shorter_walk_never_grows(self):
        self.assertEqual(self.walk_m(walk(LEX_63, LEX_59_456, 2.0)), metres(2.0))

    def test_walks_to_and_from_places_count_their_minutes(self):
        start = {"kind": "walk", "from": {"id": None, "name": "Home", "lat": 40.76, "lon": -73.96},
                 "to": {"id": LEX_63, "name": "Lexington Av/63 St"}, "minutes": 6.0}
        self.assertEqual(self.walk_m(start), metres(6.0))
        self.assertEqual(self.walk_m({"kind": "walk", "minutes": 3.0}), metres(3.0))

    def test_typical_trip_metres_and_time(self):
        # 57 St → 77 St: M → Lexington Av/63 St → walk → 59 St → 6. The time keeps the MTA's 5 minutes.
        result = tr.plan_trip(goal=SEVENTY_SEVENTH, start=FIFTY_SEVENTH)
        option = next(o for o in result["options"]
                      if any(l["kind"] == "walk" and l["from"].get("id") == LEX_63 and l["to"].get("id") == LEX_59_456
                             for l in o["legs"]))
        street = next(l for l in option["legs"] if l["kind"] == "walk" and l["from"].get("id") == LEX_63)
        self.assertEqual(street["minutes"], MTA_STREET_MINUTES)
        self.assertEqual(option["walk_m"], STREET_WALK_METRES)

    def test_max_walk_setting_uses_the_metres(self):
        result = tr.plan_trip(goal=SEVENTY_SEVENTH, start=FIFTY_SEVENTH)
        tr.mark_walk_limit(result, 300)
        first = result["options"][0]
        self.assertFalse(first.get("over_max_walk"))
        self.assertLessEqual(first["walk_m"], 300)
