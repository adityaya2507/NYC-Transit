"""CL-12: a step-free trip never sends a wheelchair user through a station they can't use.

"Can't use" = not on the MTA's fully accessible list, or its accessible elevator is out (now, or
scheduled to be out when the trip runs). The trip's own start and end are allowed, with a warning.
Checked on the real 2017 timetable in testdata/ (see test_phase2) and on the typical-times planner.
"""
import logging
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase, TestCase

from myapp import accessibility, buses, elevators, planner
from myapp import transit as tr
from myapp.test_phase2 import WEEKDAY, at, plan, rides, table

NY = elevators.NEW_YORK
NOW = datetime(2017, 7, 12, 15, tzinfo=NY)
JAY_ST = ("25", "174")  # Jay St-MetroTech: R platform, A/C/F platform (fully accessible)
JAY_ST_POINT = (40.6922, -73.9859)
TIMES_SQ = "317"
CITY_COLLEGE = "305"  # 137 St-City College: fully accessible, but no elevator with coordinates (exits.json)
HARLEM_148 = "436"  # Harlem-148 St: fully accessible, but no elevator or ramp in any of our data (BUG-19)
STAIRS_ONLY_KINDS = ("stairs", "escalator", "passage", "building")


def outage(station, lines=(), kind="Elevator", ada=True, upcoming=False, since=None, back=None):
    return {"station": station, "lines": list(lines), "equipment": "EL1", "type": kind, "serving": "",
            "accessible_route": ada, "reason": "", "since": since, "back": back, "upcoming": upcoming}


def feed(outages, warning=None, age=0.0):
    """Pretend the MTA outage feed returned `outages` (age: seconds since it last worked)."""
    return mock.patch.multiple("myapp.elevators", get_outages=mock.Mock(return_value=(outages, warning)),
                               data_age_seconds=mock.Mock(return_value=age))


def every_station_used(option):
    for leg in option["legs"]:
        if leg["kind"] == "ride":
            yield leg["from"]["id"], "board"
            yield leg["to"]["id"], "get off"
        elif leg["kind"] in ("walk", "transfer"):
            for end in ("from", "to", "at"):
                sid = (leg.get(end) or {}).get("id")
                if sid:
                    yield sid, leg["kind"]


class OutageStatusTests(SimpleTestCase):
    """accessibility.status(): what's blocked, and whether we may say outages were checked."""

    def test_an_accessible_elevator_out_blocks_its_station(self):
        with feed([outage("Jay St-MetroTech")]):
            found = accessibility.status(NOW)
        self.assertTrue(found.known)
        self.assertEqual(found.blocked, set(JAY_ST))

    def test_only_the_platforms_of_the_listed_lines(self):
        with feed([outage("Jay St-MetroTech", lines=["R"])]):
            found = accessibility.status(NOW)
        self.assertEqual(found.blocked, {"25"})

    def test_escalators_and_non_accessible_elevators_do_not_block(self):
        with feed([outage("Jay St-MetroTech", kind="Escalator"), outage("Jay St-MetroTech", ada=False)]):
            found = accessibility.status(NOW)
        self.assertEqual(found.blocked, set())
        self.assertTrue(found.known)

    def test_a_scheduled_outage_counts_when_the_trip_runs(self):
        planned = outage("Jay St-MetroTech", upcoming=True, since=NOW + timedelta(hours=1), back=NOW + timedelta(hours=6))
        with feed([planned]):
            self.assertEqual(accessibility.status(NOW).blocked, set(JAY_ST))  # starts during the trip
            self.assertEqual(accessibility.status(NOW + timedelta(hours=2)).blocked, set(JAY_ST))
            self.assertEqual(accessibility.status(NOW - timedelta(hours=5)).blocked, set())  # trip long over by then
            self.assertEqual(accessibility.status(NOW + timedelta(hours=7)).blocked, set())  # back by then

    def test_a_current_outage_still_counts_for_a_later_trip(self):
        # Estimated return times slip: don't plan through it just because it "should" be back.
        with feed([outage("Jay St-MetroTech", back=NOW + timedelta(minutes=30))]):
            self.assertEqual(accessibility.status(NOW + timedelta(hours=2)).blocked, set(JAY_ST))

    def test_feed_failure_is_not_reported_as_checked(self):
        # The real failure mode: get_outages() never raises, it returns [] and a warning.
        with feed([], warning="Could not refresh elevator outages (timeout); no data yet.", age=None):
            found = accessibility.status(NOW)
        self.assertFalse(found.known)
        self.assertEqual(found.blocked, set())

    def test_a_recent_list_is_kept_through_a_short_feed_blip(self):
        with feed([outage("Jay St-MetroTech")], warning="Could not refresh", age=60):
            found = accessibility.status(NOW)
        self.assertTrue(found.known)
        self.assertEqual(found.blocked, set(JAY_ST))

    def test_an_old_list_is_not_trusted(self):
        with feed([outage("Jay St-MetroTech")], warning="Could not refresh",
                  age=accessibility.STALE_OUTAGES_SECONDS + 1):
            found = accessibility.status(NOW)
        self.assertFalse(found.known)
        self.assertEqual(found.blocked, set(JAY_ST))  # still avoided: it was out when we last knew

    def test_an_outage_we_cannot_place_means_we_did_not_check(self):
        with feed([outage("Nowhere Junction"), outage("Jay St-MetroTech", lines=["7"])]):
            found = accessibility.status(NOW)
        self.assertFalse(found.known)
        self.assertEqual(sorted(found.unmatched), ["Jay St-MetroTech", "Nowhere Junction"])

    def test_the_feed_raising_is_handled(self):
        with mock.patch("myapp.elevators.get_outages", side_effect=OSError("down")):
            found = accessibility.status(NOW)
        self.assertFalse(found.known)

    def test_every_station_has_an_outage_name(self):
        for s in tr.catalog()["stations"]:
            self.assertTrue(s.get("outage_names"), s["id"])


class DataAgeTests(SimpleTestCase):
    def setUp(self):
        elevators.reset_cache()

    def tearDown(self):
        elevators.reset_cache()

    def test_age_is_known_only_after_a_good_fetch(self):
        with mock.patch("myapp.elevators.fetch_payload", side_effect=OSError("down")):
            elevators.get_outages()
        self.assertIsNone(elevators.data_age_seconds())
        row = {"station": "Jay St-MetroTech", "equipment": "EL1", "equipmenttype": "EL", "ADA": "Y"}
        elevators.reset_cache()
        with mock.patch("myapp.elevators.fetch_payload", return_value=[row]):
            elevators.get_outages()
        self.assertLess(elevators.data_age_seconds(), 5)


class JourneyCheckTests(SimpleTestCase):
    """The last line of defence, on hand-made journeys."""

    def ride(self, *stops):
        return ("ride", SimpleNamespace(stops=list(stops)), 0, 0, len(stops) - 1)

    def test_safe_journey_passes(self):
        j = {"goal": TIMES_SQ, "parts": [("start", "174", 0, 0), self.ride("174", "317")]}
        self.assertEqual(accessibility.journey_problems(j, set(), {"174", TIMES_SQ}), [])

    def test_changing_at_an_inaccessible_station_fails(self):
        not_accessible = next(s["id"] for s in tr.catalog()["stations"] if s["accessibility"] == "Not ADA accessible")
        j = {"goal": TIMES_SQ, "parts": [("start", "174", 0, 0), self.ride("174", not_accessible),
                                          self.ride(not_accessible, TIMES_SQ)]}
        problems = accessibility.journey_problems(j, set(), {"174", TIMES_SQ})
        self.assertIn((not_accessible, "get off"), problems)
        self.assertIn((not_accessible, "board"), problems)

    def test_a_blocked_station_fails_even_if_accessible(self):
        j = {"goal": TIMES_SQ, "parts": [("start", "174", 0, 0), self.ride("174", "25"),
                                          ("walk", "25", "26", 0, 60, True), self.ride("26", TIMES_SQ)]}
        problems = accessibility.journey_problems(j, {"25"}, {"174", TIMES_SQ})
        self.assertIn(("25", "get off"), problems)
        self.assertIn(("25", "walk from"), problems)

    def test_ends_and_bus_stops_are_allowed(self):
        stop = buses.NODE_PREFIX + "123"
        j = {"goal": TIMES_SQ, "parts": [("start", stop, 0, 0), self.ride(stop, "174"), self.ride("174", TIMES_SQ)]}
        self.assertEqual(accessibility.journey_problems(j, {TIMES_SQ}, {TIMES_SQ}), [])

    def test_typical_paths_are_checked_too(self):
        path = [(("at", "174", True), 0), (("ride", "174", "A", "N"), 0), (("ride", "25", "A", "N"), 3),
                (("at", "25", False), 0), (tr.END, 0)]
        self.assertEqual(accessibility.path_problems(path, {"25"}, {"174"}), [("25", "stand")])
        self.assertEqual(accessibility.path_problems(path, set(), {"174"}), [])

    def test_unsafe_trips_are_dropped_and_logged(self):
        bad = {"goal": TIMES_SQ, "parts": [("start", "174", 0, 0), self.ride("174", "25"), self.ride("25", TIMES_SQ)]}
        good = {"goal": TIMES_SQ, "parts": [("start", "174", 0, 0), self.ride("174", TIMES_SQ)]}
        with self.assertLogs("myapp.accessibility", logging.ERROR):
            kept = accessibility.drop_unsafe([bad, good], {"25"}, {"174", TIMES_SQ})
        self.assertEqual(kept, [good])


class EntranceTests(SimpleTestCase):
    """A step-free rider is never pointed at stairs."""

    def test_no_known_elevator_means_no_entrance_named(self):
        point = (tr.station(CITY_COLLEGE)["lat"], tr.station(CITY_COLLEGE)["lon"])
        entrance, km = tr.nearest_entrance(CITY_COLLEGE, point, step_free=True)
        self.assertIsNone(entrance)
        self.assertLess(km, 1)
        self.assertIsNone(tr.door(CITY_COLLEGE, {"lat": point[0], "lon": point[1]}, step_free=True))
        self.assertEqual(tr.exits_for(CITY_COLLEGE, step_free=True), [])
        self.assertTrue(tr.exits_for(CITY_COLLEGE))  # the ordinary trip still lists the stairs

    def test_no_accessible_station_offers_stairs_to_a_step_free_trip(self):
        for sid in tr._stations():
            if not tr.is_step_free(sid) or sid in tr.lirr_stations():
                continue
            st = tr.station(sid)
            for entering in (True, False):
                entrance, _ = tr.nearest_entrance(sid, (st["lat"], st["lon"]), step_free=True, entering=entering)
                if entrance is not None:
                    self.assertIn(entrance["kind"], tr.STEP_FREE_ENTRANCE_KINDS, sid)
            for e in tr.exits_for(sid, step_free=True):
                self.assertNotIn(e["kind"], STAIRS_ONLY_KINDS, sid)


class TimedPlannerTests(TestCase):
    """The timetable planner on the 2017 fixture."""

    def assertSafe(self, result, blocked, ends):
        self.assertTrue(result["options"])
        for option in result["options"]:
            graded = option["accessibility"]["status"]
            self.assertIn(graded, (accessibility.VERIFIED, accessibility.UNVERIFIED))
            self.assertIn(accessibility.GRADE_LABEL[graded], option["labels"])
            for sid, how in every_station_used(option):
                if sid in ends or buses.is_node(sid):
                    continue
                self.assertTrue(tr.is_step_free(sid), (sid, how))
                self.assertNotIn(sid, blocked, (sid, how))
            for leg in option["legs"]:
                for door in (leg.get("entrance"), leg.get("exit")):
                    if door:
                        self.assertIn(door["kind"], tr.STEP_FREE_ENTRANCE_KINDS)

    def test_station_to_station(self):
        with mock.patch("myapp.planner._blocked_stations", return_value=(set(), True)):
            result = plan(start="174", goal=TIMES_SQ, depart=at(WEEKDAY, 15), step_free=True)
        self.assertSafe(result, set(), set(JAY_ST) | set(tr._siblings(TIMES_SQ)))
        self.assertTrue(result["elevator_outages_considered"])

    def test_from_a_place_skips_a_nearby_station_whose_elevator_is_out(self):
        with mock.patch("myapp.planner._blocked_stations", return_value=(set(JAY_ST), True)):
            result = plan(location=JAY_ST_POINT, goal=TIMES_SQ, depart=at(WEEKDAY, 15), step_free=True)
        self.assertSafe(result, set(JAY_ST), set(tr._siblings(TIMES_SQ)))
        for option in result["options"]:
            self.assertNotIn(rides(option)[0]["from"]["id"], JAY_ST)
        self.assertNotIn("Jay St-MetroTech", result["not_step_free"])

    def test_to_a_place_skips_a_nearby_station_whose_elevator_is_out(self):
        with mock.patch("myapp.planner._blocked_stations", return_value=(set(JAY_ST), True)):
            result = plan(start=TIMES_SQ, goal_point=JAY_ST_POINT, depart=at(WEEKDAY, 15), step_free=True)
        self.assertSafe(result, set(JAY_ST), set(tr._siblings(TIMES_SQ)))
        for option in result["options"]:
            self.assertNotIn(rides(option)[-1]["to"]["id"], JAY_ST)

    def test_a_blocked_end_the_rider_chose_is_warned_about(self):
        with mock.patch("myapp.planner._blocked_stations", return_value=(set(JAY_ST), True)):
            result = plan(start="174", goal=TIMES_SQ, depart=at(WEEKDAY, 15), step_free=True)
        self.assertIn("Jay St-MetroTech", result["not_step_free"])

    def test_outages_use_the_trip_time(self):
        with mock.patch("myapp.accessibility.status", return_value=accessibility.Status()) as status:
            plan(start="174", goal=TIMES_SQ, depart=at(WEEKDAY, 15), step_free=True)
        status.assert_called_once_with(at(WEEKDAY, 15))

    def test_an_unsafe_journey_from_the_router_is_never_shown(self):
        real = planner.router.raptor

        def no_step_free_check(routes, serving, walks, starts, goals, depart, options=None):
            if options is not None:
                options.boardable = None  # simulate a router bug: ignores accessibility
            return real(routes, serving, walks, starts, goals, depart, options)

        not_accessible = {s["id"] for s in tr.catalog()["stations"] if not tr.is_step_free(s["id"])}
        with mock.patch("myapp.planner._blocked_stations", return_value=(set(), True)), \
                mock.patch("myapp.planner.router.raptor", side_effect=no_step_free_check), \
                self.assertLogs("myapp.accessibility", logging.ERROR):
            # 338 (Atlantic Av D/N/R) to 447 (Flushing): the quickest plain trip changes at a non-accessible station
            result = plan(start="338", goal="447", depart=at(WEEKDAY, 15), step_free=True)
        for option in result["options"]:
            for sid, how in every_station_used(option):
                if sid not in tr._siblings("338") and sid not in tr._siblings("447"):
                    self.assertNotIn(sid, not_accessible, (sid, how))


class TypicalPlannerTests(TestCase):
    """The typical-times planner (used when the timetable can't answer) also respects outages."""

    def stations_used(self, result):
        return {sid for o in result["options"] for sid, _ in every_station_used(o)}

    def test_blocked_stations_are_avoided(self):
        first = tr.plan_trip(goal="447", start="40", step_free=True)
        middle = sorted(self.stations_used(first) - set(tr._siblings("40")) - set(tr._siblings("447")))
        self.assertTrue(middle, "expected a change of trains")
        blocked = frozenset(tr._siblings(middle[0]))
        second = tr.plan_trip(goal="447", start="40", step_free=True, blocked=blocked)
        self.assertFalse(self.stations_used(second) & blocked)
        for sid in self.stations_used(second) - set(tr._siblings("40")) - set(tr._siblings("447")):
            self.assertTrue(tr.is_step_free(sid), sid)

    def test_entrances_are_step_free(self):
        result = tr.plan_trip(goal_point=JAY_ST_POINT, location=(40.7580, -73.9855), step_free=True)
        for option in result["options"]:
            for leg in option["legs"]:
                for door in (leg.get("entrance"), leg.get("exit")):
                    if door:
                        self.assertIn(door["kind"], tr.STEP_FREE_ENTRANCE_KINDS)

    def api(self, outages, warning=None, age=0.0):
        with mock.patch("myapp.planner.plan_timed", return_value=None), \
                mock.patch("myapp.mta.route_statuses", return_value={}), feed(outages, warning, age):
            return self.client.get("/api/trip/", {"from": "40", "to": "447", "step_free": "1"}).json()

    def test_api_says_outages_were_checked(self):
        data = self.api([])
        self.assertEqual(data["basis"], "typical")
        self.assertIs(data["elevator_outages_considered"], True)

    def test_api_says_when_they_were_not(self):
        data = self.api([], warning="Could not refresh elevator outages (timeout); no data yet.", age=None)
        self.assertIs(data["elevator_outages_considered"], False)


# ---------- CL-12 review (PR #2): grades, fail-closed labels, chosen ends, entrances ----------

ONE_AV = "119"  # 1 Av (L): accessible, with an elevator entrance in our data
STAIRS_ONLY_STATION = "309"  # 103 St (1): not accessible
VERIFIED, UNVERIFIED, NOT_STEP_FREE = accessibility.VERIFIED, accessibility.UNVERIFIED, accessibility.NOT_STEP_FREE


def ride(frm, to, route="L"):
    return {"kind": "ride", "route": route, "from": {"id": frm, "name": tr.station_name(frm)},
            "to": {"id": to, "name": tr.station_name(to)}}


class GradeTests(SimpleTestCase):
    """accessibility.grade / grade_options: only a fully checked option is called step-free."""

    def test_verified_needs_usable_stations_checked_outages_and_known_entrances(self):
        self.assertEqual(accessibility.grade({"legs": [ride(TIMES_SQ, ONE_AV)]}, set(), True)["status"], VERIFIED)

    def test_unknown_outages_are_never_verified(self):
        found = accessibility.grade({"legs": [ride(TIMES_SQ, ONE_AV)]}, set(), False)
        self.assertEqual(found["status"], UNVERIFIED)
        self.assertEqual(found["reasons"], [accessibility.OUTAGES_UNKNOWN])

    def test_no_known_step_free_entrance_is_unverified(self):
        found = accessibility.grade({"legs": [ride(HARLEM_148, TIMES_SQ, "3")]}, set(), True)
        self.assertEqual(found["status"], UNVERIFIED)
        self.assertEqual(found["stations"][accessibility.ENTRANCE_UNVERIFIED], ["Harlem-148 St"])

    def test_a_blocked_or_inaccessible_station_is_not_step_free(self):
        blocked = accessibility.grade({"legs": [ride(TIMES_SQ, ONE_AV)]}, {ONE_AV}, True)
        self.assertEqual(blocked["status"], NOT_STEP_FREE)
        self.assertEqual(blocked["stations"][accessibility.STATION_NOT_STEP_FREE], ["1 Av"])
        stairs = next(s for s in tr._stations() if not tr.is_step_free(s) and s not in tr.lirr_stations())
        self.assertEqual(accessibility.grade({"legs": [ride(stairs, TIMES_SQ)]}, set(), True)["status"], NOT_STEP_FREE)

    def test_bus_stops_do_not_count_against_a_trip(self):
        legs = [{"kind": "ride", "mode": "bus", "route": "M15", "from": {"id": "bus:1"}, "to": {"id": "bus:2"}}]
        with mock.patch("myapp.buses.is_node", side_effect=lambda sid: sid.startswith("bus:")):
            self.assertEqual(accessibility.grade({"legs": legs}, set(), True)["status"], VERIFIED)

    def test_options_are_labelled_by_grade_and_the_best_goes_first(self):
        options = [{"legs": [ride(TIMES_SQ, ONE_AV)], "labels": ["fastest", "step_free"]},
                   {"legs": [ride(HARLEM_148, TIMES_SQ, "3")], "labels": []},
                   {"legs": [ride(TIMES_SQ, ONE_AV)], "labels": ["least_walking"]}]
        shown = [options[1], options[0], options[2]]  # the planner put the unverified one first
        self.assertEqual(accessibility.grade_options(shown, set(), True), VERIFIED)
        self.assertEqual(shown, [options[0], options[2], options[1]])  # verified first, order kept within a grade
        self.assertEqual(options[0]["labels"], ["fastest", "step_free"])  # never labelled twice
        self.assertEqual(options[1]["labels"], ["step_free_unverified"])
        self.assertEqual(accessibility.grade_options([], set(), True), accessibility.NO_ROUTE)


class FailClosedTimedTests(TestCase):
    """End to end through /api/trip/ on the timetable planner: unknown outages never say step-free."""

    def api(self, outages, warning=None, age=0.0, start=TIMES_SQ, goal=ONE_AV):
        depart = at(WEEKDAY, 15)
        with mock.patch("myapp.timetable.current", return_value=table()), \
                mock.patch("myapp.planner.datetime") as fake, \
                mock.patch("myapp.mta.route_statuses", return_value={}), feed(outages, warning, age):
            fake.now.return_value = depart
            return self.client.get("/api/trip/", {"from": start, "to": goal, "step_free": "1",
                                                  "depart": int(depart.timestamp())}).json()

    def assertNothingVerified(self, data):
        self.assertEqual(data["basis"], "timetable")
        self.assertTrue(data["options"])
        self.assertIs(data["elevator_outages_considered"], False)
        self.assertNotEqual(data["step_free_status"], VERIFIED)
        for option in data["options"]:
            self.assertNotEqual(option["accessibility"]["status"], VERIFIED)
            self.assertIn(accessibility.OUTAGES_UNKNOWN, option["accessibility"]["reasons"])
            self.assertNotIn("step_free", option["labels"])

    def test_checked_outages_and_elevator_entrances_are_verified(self):
        data = self.api([])
        self.assertEqual(data["step_free_status"], VERIFIED)
        self.assertIn("step_free", data["options"][0]["labels"])

    def test_feed_down_is_unverified(self):
        self.assertNothingVerified(self.api([], warning="Could not refresh elevator outages (timeout); no data yet.", age=None))

    def test_unmatched_outage_is_unverified(self):
        with self.assertLogs("myapp.accessibility", logging.WARNING):
            data = self.api([outage("Nowhere Junction")])
        self.assertNothingVerified(data)

    def test_a_chosen_end_whose_elevator_is_out_is_not_step_free(self):
        data = self.api([outage("1 Av", lines=["L"])])
        self.assertEqual(data["step_free_status"], NOT_STEP_FREE)
        for option in data["options"]:
            self.assertEqual(option["accessibility"]["status"], NOT_STEP_FREE)
            self.assertIn("1 Av", option["accessibility"]["stations"][accessibility.STATION_NOT_STEP_FREE])
            self.assertNotIn("step_free", option["labels"])
        self.assertIn("1 Av", data["not_step_free"])


class FailClosedTypicalTests(TestCase):
    """The same on the typical-times planner (timetable not loaded)."""

    def api(self, outages, warning=None, age=0.0, start=TIMES_SQ, goal=ONE_AV):
        with mock.patch("myapp.planner.plan_timed", return_value=None), \
                mock.patch("myapp.mta.route_statuses", return_value={}), feed(outages, warning, age):
            return self.client.get("/api/trip/", {"from": start, "to": goal, "step_free": "1"}).json()

    def test_checked_is_verified(self):
        data = self.api([])
        self.assertEqual(data["basis"], "typical")
        self.assertEqual(data["step_free_status"], VERIFIED)

    def test_feed_down_and_unmatched_outages_are_unverified(self):
        with self.assertLogs("myapp.accessibility", logging.WARNING):
            unmatched = self.api([outage("Nowhere Junction")])
        for data in (self.api([], warning="feed down", age=None), unmatched):
            self.assertIs(data["elevator_outages_considered"], False)
            self.assertNotEqual(data["step_free_status"], VERIFIED)
            for option in data["options"]:
                self.assertNotIn("step_free", option["labels"])
                self.assertIn(accessibility.OUTAGES_UNKNOWN, option["accessibility"]["reasons"])

    def test_a_chosen_end_whose_elevator_is_out_is_not_step_free(self):
        data = self.api([outage("1 Av", lines=["L"])])
        self.assertEqual(data["step_free_status"], NOT_STEP_FREE)
        for option in data["options"]:
            self.assertNotIn("step_free", option["labels"])
            self.assertIn("not_step_free", option["labels"])

    def test_a_chosen_inaccessible_start_is_not_step_free(self):
        self.assertFalse(tr.is_step_free(STAIRS_ONLY_STATION))
        data = self.api([], start=STAIRS_ONLY_STATION, goal=TIMES_SQ)
        self.assertEqual(data["step_free_status"], NOT_STEP_FREE)
        self.assertIn("103 St", data["not_step_free"])
        for option in data["options"]:
            self.assertEqual(option["accessibility"]["stations"][accessibility.STATION_NOT_STEP_FREE], ["103 St"])

    def test_no_known_step_free_entrance_is_unverified(self):
        data = self.api([], start=HARLEM_148, goal=TIMES_SQ)
        self.assertEqual(data["step_free_status"], UNVERIFIED)
        option = data["options"][0]
        self.assertEqual(option["accessibility"]["reasons"], [accessibility.ENTRANCE_UNVERIFIED])
        self.assertIn("Harlem-148 St", option["accessibility"]["stations"][accessibility.ENTRANCE_UNVERIFIED])

    def test_no_option_at_all_says_none(self):
        with mock.patch("myapp.transit.plan_trip", return_value={"options": []}):
            data = self.api([])
        self.assertEqual(data["step_free_status"], accessibility.NO_ROUTE)
