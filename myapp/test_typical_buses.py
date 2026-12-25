"""CL-55 (BUG-69's bus part): buses in the typical-times planner.

Right after a Render wake the subway timetable isn't loaded yet, so /api/trip/ answers with
`transit.plan_trip`. It had no buses: from 84-42 250th St, Bellerose (the rider's report on #3) every
option began with a 98-minute walk to Jamaica-179 St. The bus schedule is bundled (bus.json.gz), so
the Q43 is there at once. Planned on the bundled bus schedule and the bundled typical subway network.
"""
from datetime import datetime
from unittest.mock import patch

from django.test import SimpleTestCase

from myapp import buses, planner, timetable, transit, typical_buses

NY = timetable.NEW_YORK
BELLEROSE = (40.7366, -73.7146)  # 84-42 250th St, Queens: no subway station within 5 km
TIMES_SQ = (40.7570, -73.9861)  # a place by the subway: no buses added there
WEDNESDAY_8AM = datetime(2026, 12, 30, 8, 0, tzinfo=NY)  # inside the bundled bus schedule (to 2 Jan 2027)
NIGHT = datetime(2026, 12, 30, 3, 30, tzinfo=NY)
WALK_ONLY_MINUTES = 150  # the trip without buses: a 98-minute walk to the F, about 167 minutes in all


def _clark_st():
    return next(sid for sid, s in transit._stations().items() if s["name"] == "Clark St")


def _rides(option):
    return [leg for leg in option["legs"] if leg["kind"] == "ride"]


class TypicalBusesPlanTripTests(SimpleTestCase):
    def plan(self, **kw):
        args = dict(location=BELLEROSE, start_name="84-42 250th St", buses=True, when=WEDNESDAY_8AM)
        args.update(kw)
        return transit.plan_trip(_clark_st(), **args)

    def test_bellerose_takes_the_bus_not_a_long_walk(self):
        without = transit.plan_trip(_clark_st(), location=BELLEROSE)
        self.assertGreater(without["options"][0]["minutes"], WALK_ONLY_MINUTES)  # the bug: walk to Jamaica
        result = self.plan()
        self.assertTrue(result["options"])
        first = result["options"][0]
        self.assertEqual(_rides(first)[0]["mode"], "bus")
        self.assertLess(first["minutes"], WALK_ONLY_MINUTES)
        self.assertLess(first["walk_m"], 1500)
        self.assertEqual(first["fare"]["total"], 3.0)  # bus to subway is a free OMNY transfer

    def test_leg_shapes_match_the_timed_planner(self):
        option = self.plan()["options"][0]
        walk, wait, ride = option["legs"][:3]
        self.assertEqual((walk["kind"], walk["to_bus"]), ("walk", True))
        self.assertIsNone(walk["to"]["id"])
        self.assertNotIn("entrance", walk)  # a bus stop has no station entrance
        self.assertEqual((wait["kind"], wait["how"]), ("transfer", "bus_stop"))
        self.assertEqual(wait["at"]["name"], ride["from"]["name"])
        self.assertGreaterEqual(wait["minutes"], typical_buses.MIN_WAIT_MIN)
        self.assertEqual(ride["mode"], "bus")
        self.assertTrue(ride["from"]["bus_stop"])
        self.assertTrue(ride["estimated"])
        self.assertGreater(ride["every_min"], 0)
        self.assertEqual(len(ride["shape"]), len(ride["stops"]))
        # off the bus, a walk into the subway with its entrance
        after = option["legs"][option["legs"].index(ride) + 1]
        self.assertEqual(after["kind"], "walk")
        self.assertIsNotNone(after["to"]["id"])
        self.assertIn("entrance", after)
        self.assertEqual(option["minutes"], round(sum(leg["minutes"] for leg in option["legs"])))

    def test_a_far_goal_ends_on_the_bus(self):
        result = transit.plan_trip(None, start=_clark_st(), goal_point=BELLEROSE, goal_name="84-42 250th St",
                                   buses=True, when=WEDNESDAY_8AM)
        option = result["options"][0]
        self.assertEqual(_rides(option)[-1]["mode"], "bus")
        final = option["legs"][-1]
        self.assertTrue(final["final"])
        self.assertNotIn("exit", final)  # off a bus, not out of a station
        self.assertLess(option["minutes"], WALK_ONLY_MINUTES)

    def test_avoiding_buses_keeps_the_old_answer(self):
        self.assertEqual(self.plan(buses=False), transit.plan_trip(_clark_st(), location=BELLEROSE, start_name="84-42 250th St"))

    def test_a_place_by_the_subway_gets_no_buses(self):
        plain = transit.plan_trip(_clark_st(), location=TIMES_SQ)
        self.assertEqual(self.plan(location=TIMES_SQ, start_name=None), plain)

    def test_step_free_trips_can_use_the_bus(self):
        result = self.plan(step_free=True)
        self.assertTrue(result["options"])
        self.assertEqual(_rides(result["options"][0])[0]["mode"], "bus")
        self.assertIn("step_free_status", result)

    def test_excluded_bus_route_is_not_ridden(self):
        result = self.plan(exclude=["Q43"])
        self.assertTrue(result["options"])
        self.assertFalse(any(leg["route"] == "Q43" for o in result["options"] for leg in _rides(o)))

    def test_no_bus_schedule_still_answers(self):
        with patch.object(buses, "current", return_value=None):
            result = self.plan()
        self.assertTrue(result["options"])
        self.assertFalse(any(leg.get("mode") == "bus" for o in result["options"] for leg in _rides(o)))

    def test_a_failing_bus_network_still_answers(self):
        with patch.object(typical_buses, "network", side_effect=RuntimeError("bad bus data")), \
                self.assertLogs("myapp.transit", level="ERROR"):
            result = self.plan()
        self.assertTrue(result["options"])


class TypicalBusNetworkTests(SimpleTestCase):
    def net(self, when):
        day, seconds = timetable.service_day(when)
        return day, seconds, typical_buses.network([BELLEROSE], day, seconds)

    def test_only_buses_running_around_the_time_of_travel(self):
        schedule = buses.current(wait_seconds=typical_buses.BUS_LOAD_WAIT_SECONDS)
        for when in (WEDNESDAY_8AM, NIGHT):
            day, seconds, net = self.net(when)
            self.assertTrue(net, when)
            for direction, wait in net["waits"].items():
                self.assertTrue(typical_buses.MIN_WAIT_MIN <= wait <= typical_buses.MAX_WAIT_MIN)
                p = schedule.patterns[typical_buses._pattern_index(direction)]
                lo, hi = seconds - p.offsets[-1], seconds + typical_buses.WINDOW_AFTER_SECONDS
                route_starts = [s for pi, q in enumerate(schedule.patterns) if q.route == p.route and q.dir == p.dir
                                for s in schedule.starts(pi, day) if lo - 4 * 3600 <= s <= hi]
                self.assertTrue(route_starts, f"{p.route} runs around {when}")

    def test_night_buses_are_fewer_and_wait_longer(self):
        _, _, morning = self.net(WEDNESDAY_8AM)
        _, _, night = self.net(NIGHT)
        route = lambda net: {(k[0]) for k in net["hops"]}
        self.assertLessEqual(len(route(night)), len(route(morning)))
        q43 = lambda net: max(w for d, w in net["waits"].items() if any(k[0] == "Q43" and k[1] == d for k in net["hops"]))
        self.assertGreater(q43(night), q43(morning))

    def test_bus_directions_never_look_like_subway_directions(self):
        _, _, net = self.net(WEDNESDAY_8AM)
        for _, direction, node in net["hops"]:
            self.assertTrue(typical_buses.is_bus_direction(direction))
            self.assertTrue(buses.is_node(node))
        self.assertFalse(typical_buses.is_bus_direction(transit.NORTH))

    def test_usual_gap(self):
        self.assertIsNone(typical_buses._usual_gap([100, 200], 300, 400))
        self.assertEqual(typical_buses._usual_gap([0, 600, 1200, 2400], 0, 3000), 600)
        self.assertEqual(typical_buses._usual_gap([500], 0, 3000), typical_buses.SINGLE_BUS_GAP_SECONDS)


class TripApiTests(SimpleTestCase):
    def test_api_answers_with_the_bus_before_the_timetable_loads(self):
        params = {"lat": BELLEROSE[0], "lon": BELLEROSE[1], "from_name": "84-42 250th St", "to": _clark_st(),
                  "depart": int(WEDNESDAY_8AM.timestamp())}
        with patch.object(planner, "plan_timed", return_value=None):  # the timetable isn't loaded yet
            data = self.client.get("/api/trip/", params).json()
            avoided = self.client.get("/api/trip/", {**params, "avoid": "bus"}).json()
        self.assertEqual(data["basis"], "typical")
        self.assertEqual(_rides(data["options"][0])[0]["mode"], "bus")
        self.assertFalse(any(leg.get("mode") == "bus" for o in avoided["options"] for leg in _rides(o)))


class ExpressBusTests(SimpleTestCase):
    def test_no_premium_express_buses_in_typical_times(self):
        """$7.25 express buses lead the timed planner only when they save a lot; typical times leave them out."""
        staten_island = (40.5800, -74.1500)
        day, seconds = timetable.service_day(WEDNESDAY_8AM)
        net = typical_buses.network([staten_island], day, seconds)
        self.assertTrue(net)
        self.assertFalse(any(buses.is_express(route) for route, _, _ in net["hops"]))


class OutdatedBusScheduleTests(SimpleTestCase):
    """Codex on #157: after the bundled bus schedule ends (2 Jan 2027) bus times come from a stand-in week.
    The typical planner must mark that like plan_timed does (option.bus_schedule_outdated, leg.schedule_outdated).
    Whether a day is covered is controlled here (Buses.reference_day's "exact" flag), so a renewed bus feed
    can't turn these tests on their heads (Codex's follow-up at 1e2f554)."""

    def plan(self, exact, **kw):
        real = buses.Buses.reference_day
        with patch.object(buses.Buses, "reference_day", lambda self, day: (real(self, day)[0], exact)):
            return transit.plan_trip(_clark_st(), location=BELLEROSE, buses=True, when=WEDNESDAY_8AM, **kw)

    def test_a_stand_in_week_is_marked(self):
        result = self.plan(exact=False)
        bus_options = [o for o in result["options"] if any(leg.get("mode") == "bus" for leg in _rides(o))]
        self.assertTrue(bus_options)
        for option in result["options"]:
            has_bus = option in bus_options
            self.assertEqual(option.get("bus_schedule_outdated", False), has_bus)
            for leg in _rides(option):
                self.assertEqual(leg.get("schedule_outdated", False), leg.get("mode") == "bus")

    def test_inside_the_schedule_nothing_is_marked(self):
        result = self.plan(exact=True)
        self.assertTrue(result["options"])
        for option in result["options"]:
            self.assertNotIn("bus_schedule_outdated", option)
            self.assertFalse(any(leg.get("schedule_outdated") for leg in option["legs"]))

    def test_api_carries_the_flag(self):
        params = {"lat": BELLEROSE[0], "lon": BELLEROSE[1], "to": _clark_st(), "depart": int(WEDNESDAY_8AM.timestamp())}
        real = buses.Buses.reference_day
        with patch.object(planner, "plan_timed", return_value=None), \
                patch.object(buses.Buses, "reference_day", lambda self, day: (real(self, day)[0], False)):
            data = self.client.get("/api/trip/", params).json()
        self.assertEqual(data["basis"], "typical")
        self.assertTrue(data["options"][0]["bus_schedule_outdated"])
