"""CL-79 (BUG-101): a trip from a station also starts from the station next door when that is clearly better.

The timed search never walks the street before the first ride, and the trips from a station a short walk away
were searched only when skipping the fastest trip's first line found nothing, and then only filled the "other
line" slot. So 34 St-Penn Station -> Parkside Av offered 5 > Q with a change, not the Q from 34 St-Herald Sq,
and Junius St -> Broadway Junction offered the 3 one stop, a walk back and a second fare, not the L from Livonia Av."""
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase

from myapp import planner, timetable
from myapp import transit as tr

FIXTURE = Path(__file__).with_name("testdata") / "timetable_2017.json.gz"
JUNIUS_ST, BROADWAY_JUNCTION = "349", "184"
HEWES_ST, TWENTY_FIRST_ST = "100", "282"
PENN_STATION, PARKSIDE_AV = "318", "43"  # 34 St-Penn Station (1/2/3), Parkside Av (Q)
CHAMBERS_ST, COURT_SQ = "170", "274"  # Chambers St (A/C), Court Sq-23 St (E)
WEDNESDAY_1300 = datetime(2017, 7, 12, 13, 0, tzinfo=timetable.NEW_YORK)
WEDNESDAY_0815 = datetime(2017, 7, 12, 8, 15, tzinfo=timetable.NEW_YORK)
SATURDAY_1745 = datetime(2017, 7, 15, 17, 45, tzinfo=timetable.NEW_YORK)


def rides(option):
    return [leg["route"] for leg in option["legs"] if leg["kind"] == "ride"]


def boards_at(option):
    return next(leg["from"]["name"] for leg in option["legs"] if leg["kind"] == "ride")


class NextDoorStartTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = timetable.Timetable(timetable._read(FIXTURE))

    def options(self, start, goal, **kwargs):
        with patch("myapp.timetable.current", return_value=self.table):
            return planner.plan_timed(start=start, goal=goal, live=False, table=self.table, avoid=("bus",),
                                      **kwargs)["options"]

    def test_penn_station_to_parkside_av_takes_the_q_from_herald_sq(self):
        options = self.options(PENN_STATION, PARKSIDE_AV, depart=SATURDAY_1745)
        first = options[0]
        self.assertEqual(rides(first), ["Q"])
        self.assertEqual(boards_at(first), "34 St-Herald Sq")
        self.assertEqual(first["legs"][0]["kind"], "walk")  # out along the street to Herald Sq first
        self.assertIn("fastest", first["labels"])
        self.assertEqual(first["fare"]["total"], 3.0)
        # The trip from the rider's own station is still offered.
        self.assertIn(["5", "Q"], [rides(o) for o in options])

    def test_junius_st_walks_to_the_l_at_livonia_av_for_one_fare(self):
        options = self.options(JUNIUS_ST, BROADWAY_JUNCTION, depart=WEDNESDAY_1300)
        self.assertEqual((rides(options[0]), options[0]["fare"]["total"]), (["L"], 3.0))
        self.assertEqual(boards_at(options[0]), "Livonia Av")

    def test_hewes_st_walks_to_the_g_at_broadway(self):
        options = self.options(HEWES_ST, TWENTY_FIRST_ST, depart=WEDNESDAY_1300)
        self.assertEqual((rides(options[0]), options[0]["fare"]["total"]), (["G"], 3.0))

    def test_arrive_by_also_finds_the_station_next_door(self):
        deadline = datetime(2017, 7, 15, 18, 30, tzinfo=timetable.NEW_YORK)
        options = self.options(PENN_STATION, PARKSIDE_AV, arrive_by=deadline)
        q = [o for o in options if rides(o) == ["Q"]]
        self.assertEqual(len(q), 1)
        self.assertLessEqual(q[0]["arrive_at"], deadline.timestamp())

    def test_a_slower_next_door_trip_with_fewer_changes_is_not_added(self):
        # Chambers St -> Court Sq, Wed 08:15: A > E in 24 min. The E from World Trade Center along the street is one
        # ride but about six minutes later, more than a change is worth (SIMILAR_SLACK_SECONDS), so it isn't shown.
        # (Through the passage inside, CL-71 / #288, it is the station's own trip: not what this checks.)
        options = self.options(CHAMBERS_ST, COURT_SQ, depart=WEDNESDAY_0815)
        self.assertEqual(rides(options[0]), ["A", "E"])
        street_first = lambda o: o["legs"][0]["kind"] == "walk" and o["legs"][0].get("how") == tr.WALK_OUTSIDE
        self.assertNotIn(["E"], [rides(o) for o in options if street_first(o)])

    def test_step_free_from_a_station_with_stairs_does_not_walk_out_to_the_next_one(self):
        # Junius St isn't step-free: leaving it for Livonia Av means its stairs, so no search from the next-door station.
        with patch.object(planner, "_nearby_starts", wraps=planner._nearby_starts) as nearby:
            self.options(JUNIUS_ST, BROADWAY_JUNCTION, depart=WEDNESDAY_1300, step_free=True)
        self.assertEqual(nearby.call_count, 0)


class NextDoorChoiceTests(SimpleTestCase):
    """The rule in planner._next_door_choice, on bare journeys (cost = arrival seconds)."""
    LIMIT = 3600 + 15 * 60

    @staticmethod
    def journey(arrive, rides, nearby=False, premium=False, fares=1, fare=None):
        return {"arrive": arrive, "rides": rides, "next_door_start": nearby, "premium": premium, "reentries": fares - 1,
                "fare": 3.0 * fares if fare is None else fare}

    def choose(self, walked_there, kept):
        premium = lambda j: j["premium"]
        # as in _choose: o may push out j when j needs a ticket as dear and pays as many fares along the street
        comparable = lambda o, j: (premium(j) or not premium(o)) and o["reentries"] <= j["reentries"]
        return planner._next_door_choice(walked_there, kept, lambda j: j["arrive"], comparable,
                                         walking=lambda j: 0, limit=self.LIMIT, fare=lambda j: j["fare"])

    def test_quicker_by_the_margin_is_shown(self):
        own = self.journey(3600, 2)
        door = self.journey(3600 - planner.NEXT_DOOR_MIN_SAVING_SECONDS, 2, nearby=True)
        self.assertIs(self.choose([door], [own]), door)

    def test_quicker_by_less_than_the_margin_with_as_many_rides_is_not(self):
        own = self.journey(3600, 2)
        door = self.journey(3600 - planner.NEXT_DOOR_MIN_SAVING_SECONDS + 1, 2, nearby=True)
        self.assertIsNone(self.choose([door], [own]))

    def test_fewer_rides_within_the_change_slack_is_shown(self):
        own = self.journey(3600, 2)
        door = self.journey(3600 + planner.SIMILAR_SLACK_SECONDS, 1, nearby=True)
        self.assertIs(self.choose([door], [own]), door)

    def test_fewer_rides_beyond_the_change_slack_is_not(self):
        own = self.journey(3600, 2)
        door = self.journey(3600 + planner.SIMILAR_SLACK_SECONDS + 1, 1, nearby=True)
        self.assertIsNone(self.choose([door], [own]))

    def test_a_dearer_ticket_next_door_never_counts(self):
        own = self.journey(3600, 2)
        door = self.journey(1800, 1, nearby=True, premium=True)  # an express bus or a railroad from next door
        self.assertIsNone(self.choose([door], [own]))

    def test_compared_with_the_quickest_trip_from_the_riders_station(self):
        slow, quick = self.journey(4000, 1), self.journey(3600, 2)
        door = self.journey(3500, 2, nearby=True)  # 100 s quicker than the quickest: not enough
        self.assertIsNone(self.choose([door], [slow, quick]))

    def test_a_two_fare_trip_from_the_riders_station_is_not_the_yardstick_for_a_one_fare_one(self):
        # 96 St (Q) -> Grand Central: Q > 5 for $6 at 17 min, Q > shuttle for $3 at 22 min, the 6 next door for $3 at 20.5.
        two_fares, one_fare = self.journey(1020, 2, fares=2), self.journey(1320, 2)
        door = self.journey(1230, 1, nearby=True)
        self.assertIs(self.choose([door], [two_fares, one_fare]), door)

    def test_one_fare_next_door_when_every_trip_from_the_station_pays_twice(self):
        own = self.journey(3600, 2, fares=2)
        self.assertIsNotNone(self.choose([self.journey(self.LIMIT, 2, nearby=True)], [own]))
        self.assertIsNone(self.choose([self.journey(self.LIMIT + 1, 2, nearby=True)], [own]))

    def test_a_trip_paying_twice_next_door_is_not_held_against_a_one_fare_trip(self):
        own = self.journey(3600, 2)
        door = self.journey(1800, 2, nearby=True, fares=2)
        self.assertIsNone(self.choose([door], [own]))

    def test_one_already_shown_as_the_other_line_does_not_stop_a_better_one(self):
        # World Trade Center -> 33 St: 5 > 6 from Fulton St is shown as the other line; the 6 from Brooklyn Bridge is
        # one ride for $3, against E > M > 6 (three rides) and E > 6 ($6).
        dearer, three_rides = self.journey(1290, 2, fares=2), self.journey(1530, 3)
        other_line = self.journey(1050, 2, nearby=True)
        one_ride = self.journey(1290, 1, nearby=True)
        self.assertIs(self.choose([other_line, one_ride], [dearer, three_rides, other_line]), one_ride)

    def test_a_dearer_total_fare_next_door_is_not_held_against_a_cheaper_trip(self):
        # Clark St -> Bellerose (Codex on #289): A > Z > Q110 > E > Q43 from High St is $6 by its second bus-subway
        # transfer, though it walks no street between trains; the $3 trips from Clark St stand.
        own = self.journey(3600, 3)
        door = self.journey(3000, 5, nearby=True, fare=6.0)
        self.assertIsNone(self.choose([door], [own]))

    def test_never_dearer_than_the_cheapest_trip_shown(self):
        cheap, dear = self.journey(3600, 2), self.journey(3300, 3, fare=6.0)
        door = self.journey(2400, 2, nearby=True, fare=6.0)  # 15 min sooner than the $6 trip, but $3 more than the other
        self.assertIsNone(self.choose([door], [cheap, dear]))

    def test_nothing_from_next_door(self):
        self.assertIsNone(self.choose([], [self.journey(3600, 2)]))


class NearbyStartsOriginTests(SimpleTestCase):
    """Codex on #293 (with #288): a start reached through a passage (nonzero walk) is not an origin for a street walk."""

    def test_only_the_stations_the_rider_is_at_start_a_street_walk(self):
        here, passage_member, own_neighbour, its_neighbour = "466", "226", "318", "11"
        stations = {sid: {} for sid in (here, passage_member, own_neighbour, its_neighbour)}
        walks = {here: [(passage_member, 3.5, True), (own_neighbour, 4.0, False)],
                 passage_member: [(its_neighbour, 3.0, False)]}
        starts = [(here, 0), (passage_member, 210)]  # 226 through the passage, as _passage_starts adds it
        self.assertEqual(planner._nearby_starts(starts, walks, stations, None), [(own_neighbour, 240.0)])

    def test_a_start_with_no_walk_still_counts(self):
        walks = {"466": [("11", 6.5, False)]}
        self.assertEqual(planner._nearby_starts([("466", 0)], walks, {"466": {}, "11": {}}, None), [("11", 390.0)])
