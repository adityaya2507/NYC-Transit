"""CL-62 (BUG-86): the free passage between 42 St-Bryant Pk and the Times Sq-42 St shuttle (the MTA's 42 St
Connection, open since Sept 2021) isn't in the MTA's station list or transfers.txt, so F -> Times Sq trips walked
the street and paid twice. Planned on the bundled 2017 subway timetable, like test_bus_feeder_choice."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from django.test import SimpleTestCase

from myapp import planner, timetable
from myapp import transit as tr

FIXTURE = Path(__file__).with_name("testdata") / "timetable_2017.json.gz"
NY = timetable.NEW_YORK
BRYANT_PARK = "226"
TIMES_SQ = {"468", "317", "11", "467", "163"}  # the shuttle, 1/2/3, N/Q/R/W, 7 and 42 St-Port Authority (A/C/E)
JAMAICA_179 = "254"  # on the F
LINCOLN_CENTER = "314"  # 66 St-Lincoln Center, on the 1
HOUR = 3600


def through_passage(option):
    return [leg for leg in option["legs"] if leg["kind"] == "walk" and leg.get("transfer")
            and {leg["from"].get("id"), leg["to"].get("id")} & {BRYANT_PARK}
            and {leg["from"].get("id"), leg["to"].get("id")} & TIMES_SQ]


class PassageDataTests(SimpleTestCase):
    def test_bryant_park_joins_every_part_of_times_sq_both_ways(self):
        pairs = {(p.a, p.b) for p in tr.extra_passages()}
        for sid in TIMES_SQ:
            self.assertIn((BRYANT_PARK, sid), pairs)
            self.assertIn((sid, BRYANT_PARK), pairs)

    def test_the_change_time_inside_times_sq_is_added(self):
        by_pair = {(p.a, p.b): p for p in tr.extra_passages()}
        shuttle, red_line = by_pair[(BRYANT_PARK, "468")], by_pair[(BRYANT_PARK, "317")]
        self.assertEqual(red_line.minutes, shuttle.minutes + tr.passage_minutes("468", "317", 0))

    def test_open_six_to_midnight_and_never_step_free(self):
        p = next(p for p in tr.extra_passages() if (p.a, p.b) == (BRYANT_PARK, "317"))
        self.assertFalse(p.step_free)
        self.assertFalse(p.open_at(6 * HOUR - 1))
        self.assertTrue(p.open_at(6 * HOUR))
        self.assertTrue(p.open_at(24 * HOUR - 1))
        self.assertFalse(p.open_at(24 * HOUR + 30 * 60))  # 00:30 the next morning, on the service day's clock

    def test_a_passage_replaces_the_street_walk_and_leaves_the_shared_walks_alone(self):
        walks = tr._graph()[2]
        before = list(walks[BRYANT_PARK])
        merged = planner._with_passages(walks, tr.extra_passages())
        links = [w for w in merged[BRYANT_PARK] if w[0] == "317"]
        self.assertEqual(len(links), 1)
        self.assertIs(links[0][2], True)  # inside the fare gates
        self.assertEqual(walks[BRYANT_PARK], before)
        self.assertIn(("317", next(w[1] for w in before if w[0] == "317"), False), walks[BRYANT_PARK])


class PassageTripTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = timetable.Timetable(timetable._read(FIXTURE))

    def plan(self, hour, minute=0, reverse=False, **kw):
        a, b = (LINCOLN_CENTER, JAMAICA_179) if reverse else (JAMAICA_179, LINCOLN_CENTER)
        with patch("myapp.timetable.current", return_value=self.table), \
                patch.object(timetable, "downloads_allowed", return_value=False):
            return planner.plan_timed(start=a, goal=b, start_name=tr.station_name(a),
                                      goal_name=tr.station_name(b), depart=datetime(2017, 7, 12, hour, minute, tzinfo=NY),
                                      live=False, table=self.table, **kw)["options"]

    def test_f_to_the_1_through_the_passage_is_one_fare(self):
        options = self.plan(10)
        inside = [o for o in options if through_passage(o)]
        self.assertTrue(inside, [o["routes"] for o in options])
        for o in inside:
            self.assertTrue(all(leg["how"] == tr.WALK_INSIDE for leg in through_passage(o)))
            self.assertEqual(o["fare"]["total"], 3.0, o["routes"])

    def test_the_one_fare_trip_is_shown_beside_a_quicker_one_on_the_same_lines_that_pays_twice(self):
        # F -> walk 47-50 Sts to 50 St -> 1 ($6) is quicker by more than SECOND_FARE_MIN_SAVING_SECONDS, so it
        # stays first; the same F and 1 through the passage ($3) used to be dropped as "the same lines"
        options = self.plan(10)
        fares = {o["fare"]["total"] for o in options if o["routes"] == ["F", "1"]}
        self.assertEqual(fares, {3.0, 6.0}, [(o["routes"], o["fare"]["total"]) for o in options])

    def test_closed_at_night_back_out_on_the_street(self):
        options = self.plan(2, 30)
        self.assertTrue(options)
        self.assertFalse([o["routes"] for o in options if any(leg["how"] == tr.WALK_INSIDE for leg in through_passage(o))])

    def test_a_trip_reaching_it_after_midnight_does_not_use_it(self):
        found = {"parts": [("start", JAMAICA_179, 0, 23 * HOUR), ("walk", BRYANT_PARK, "317", 24 * HOUR + 60, 24 * HOUR + 540, True)]}
        self.assertTrue(planner._through_closed_passage(found, tr.extra_passages()))
        found["parts"][1] = ("walk", BRYANT_PARK, "317", 23 * HOUR, 23 * HOUR + 480, True)
        self.assertFalse(planner._through_closed_passage(found, tr.extra_passages()))

    def test_a_walk_still_inside_at_closing_time_does_not_use_it(self):
        # Account 3 on #179: in at 23:52:30, out at 00:00:30, in either direction
        passages = tr.extra_passages()
        for a, b in ((BRYANT_PARK, "317"), ("317", BRYANT_PARK)):
            late = {"parts": [("start", JAMAICA_179, 0, 23 * HOUR), ("walk", a, b, 23 * HOUR + 3150, 24 * HOUR + 30, True)]}
            self.assertTrue(planner._through_closed_passage(late, passages), (a, b))
            at_close = {"parts": [("start", JAMAICA_179, 0, 23 * HOUR), ("walk", a, b, 23 * HOUR + 3120, 24 * HOUR, True)]}
            self.assertTrue(planner._through_closed_passage(at_close, passages), (a, b))  # out at 24:00: closed
            before = {"parts": [("start", JAMAICA_179, 0, 23 * HOUR), ("walk", a, b, 23 * HOUR + 3000, 24 * HOUR - 1, True)]}
            self.assertFalse(planner._through_closed_passage(before, passages), (a, b))

    def test_trips_near_midnight_never_come_out_of_the_passage_after_it_closes(self):
        # leaving Jamaica-179 St 22:00-23:54 every 6 min (Account 3 sampled every 3 on #179), and the other way
        midnight = timetable.midnight_epoch(datetime(2017, 7, 13).date())
        used = 0
        for hour, minute in [(h, m) for h in (22, 23) for m in range(0, 60, 6)]:
            for option in self.plan(hour, minute) + self.plan(hour, minute, reverse=True):
                legs = option["legs"]
                for i, leg in enumerate(legs):
                    if leg in through_passage(option) and leg["how"] == tr.WALK_INSIDE:
                        arrived = next(x["arrive"] for x in reversed(legs[:i]) if x["kind"] == "ride")
                        used += 1
                        self.assertLess(arrived + leg["minutes"] * 60, midnight, (hour, minute, option["routes"]))
        self.assertTrue(used)  # the passage is still used before closing time

    def test_never_on_a_step_free_trip(self):
        passage = tr.Passage(BRYANT_PARK, "317", 8, 6 * HOUR, 24 * HOUR, False)
        with patch.object(tr, "extra_passages", return_value=(passage,)), \
                patch.object(planner, "_with_passages", wraps=planner._with_passages) as merged:
            self.plan(10, step_free=True)
        self.assertEqual(merged.call_args.args[1], [])


class OneFareChoiceTests(SimpleTestCase):
    """Codex's #177 replay on #179 (Jamaica-179 St to Times Sq, 2026 archive): the $3 one-fare Q43 -> F -> 2 was
    cut because the limit was counted from a $13 LIRR trip, and a tie between Q36 and Q43 went by input order."""

    @staticmethod
    def trip(name, leave, arrive, rides=3, walk_m=600, premium=False):
        from types import SimpleNamespace
        route = SimpleNamespace(starts=[leave], offsets=[0])
        return {"name": name, "parts": [("start", "x", 0, leave), ("ride", route, 0, 0, 0)], "arrive": arrive,
                "rides": rides, "walk_m": walk_m, "premium": premium}

    def test_the_one_fare_limit_counts_from_the_quickest_regular_trip(self):
        cost, premium = (lambda j: j["arrive"]), (lambda j: j["premium"])
        lirr = self.trip("LIRR-4/2", 37920, 42540, rides=2, premium=True)
        six = self.trip("Q43/F/3", 37740, 43200)
        three = self.trip("Q43/F/2", 37740, 43500)
        limit = 42540 + 900  # Codex's trace: best 42540, limit 43440, so the $3 trip missed it by 60 s
        regular = planner._regular_fare_limit([lirr, six, three], cost, premium, 42540, limit)
        self.assertEqual(regular, 43200 + 900)
        self.assertLessEqual(cost(three), regular)

    def test_never_tighter_than_the_usual_limit(self):
        cost, premium = (lambda j: j["arrive"]), (lambda j: j["premium"])
        quick = self.trip("F/2", 37800, 43000)
        self.assertEqual(planner._regular_fare_limit([quick], cost, premium, 43000, 43900), 43900)
        lirr = self.trip("LIRR", 37800, 42000, premium=True)
        self.assertEqual(planner._regular_fare_limit([lirr], cost, premium, 42000, 42900), 42900)  # nothing regular

    def test_a_tie_goes_to_the_later_departure_whatever_the_order(self):
        cost, walking = (lambda j: j["arrive"]), (lambda j: j["walk_m"])
        q36 = self.trip("Q36/F/2", 37380, 43500, walk_m=621)
        q43 = self.trip("Q43/F/2", 37740, 43500, walk_m=653)
        for pool in ([q36, q43], [q43, q36]):
            self.assertEqual(min(pool, key=lambda j: planner._variety_order(j, cost, walking))["name"], "Q43/F/2")

    def test_then_less_walking(self):
        cost, walking = (lambda j: j["arrive"]), (lambda j: j["walk_m"])
        near = self.trip("near", 37740, 43500, walk_m=300)
        far = self.trip("far", 37740, 43500, walk_m=900)
        for pool in ([near, far], [far, near]):
            self.assertEqual(min(pool, key=lambda j: planner._variety_order(j, cost, walking))["name"], "near")
