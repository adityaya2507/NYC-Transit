"""CL-50 (BUG-74): a step-free trip by NYC Ferry is kept when every landing it uses is step-free in the feed,
and still dropped when one isn't. Planned like test_nycferry_planner: Pier 11 → Greenpoint, 2017 subway timetable, NYC Ferry fixture."""
from unittest.mock import patch

from myapp import accessibility, nycferry, planner
from myapp.test_nycferry_planner import _install_fixture, _Planner, ferry_legs

PIER_11_LANDING = "NF87"
GREENPOINT_LANDING = "NF17"


def _with_landing_access(landing_id, accessible):
    """The installed network with one landing's step-free flag changed."""
    stations = {sid: dict(s) for sid, s in nycferry.network()["stations"].items()}
    stations[landing_id]["accessible"] = accessible
    return {**nycferry.network(), "stations": stations}


class UsableLandingTests(_Planner):
    def test_step_free_landing_is_usable(self):
        _install_fixture()
        self.assertTrue(accessibility.usable(PIER_11_LANDING, set()))

    def test_landing_the_feed_does_not_mark_step_free_is_not(self):
        _install_fixture()
        with patch.object(nycferry, "network", return_value=_with_landing_access(GREENPOINT_LANDING, False)):
            self.assertFalse(accessibility.usable(GREENPOINT_LANDING, set()))

    def test_blocked_landing_is_not_usable(self):
        _install_fixture()
        self.assertFalse(accessibility.usable(PIER_11_LANDING, {PIER_11_LANDING}))

    def test_unknown_landing_id_is_not_usable(self):
        _install_fixture()
        self.assertFalse(accessibility.usable("NF999999", set()))


class StepFreeFerryTripTests(_Planner):
    def test_step_free_ferry_trip_is_offered(self):
        _install_fixture()
        with self.assertNoLogs("myapp.accessibility", level="ERROR"):
            result = self.plan(modes={"subway", "nycferry"}, step_free=True)
        ferry = [o for o in result["options"] if ferry_legs(o)]
        self.assertTrue(ferry, [o["routes"] for o in result["options"]])
        self.assertNotEqual(ferry[0]["accessibility"]["status"], accessibility.NOT_STEP_FREE)

    def test_trip_to_a_landing_without_step_free_access_is_never_offered(self):
        _install_fixture()
        changed = _with_landing_access(GREENPOINT_LANDING, False)
        with patch.object(nycferry, "network", return_value=changed):
            result = self.plan(modes={"subway", "nycferry"}, step_free=True)
        used = [leg["to"]["name"] for o in result["options"] for leg in ferry_legs(o)]
        self.assertNotIn("Greenpoint", used)



class BlockedLandingFirstPassTests(_Planner):
    """CL-54 (BUG-79): the search itself keeps off a landing that's blocked today, so the last check has nothing
    to drop and the trip it would have dropped is replaced by one the rider can use."""

    def plan_blocked(self, landing):
        with patch("myapp.planner._blocked_stations", return_value=({landing}, True)):
            return self.plan(modes={"subway", "nycferry"}, step_free=True)

    def test_blocked_landing_is_never_boarded_by_the_search(self):
        _install_fixture()
        for landing, name in ((PIER_11_LANDING, "Pier 11"), (GREENPOINT_LANDING, "Greenpoint")):
            with self.subTest(landing=landing):
                with self.assertNoLogs("myapp.accessibility", level="ERROR"):
                    result = self.plan_blocked(landing)
                used = {leg[end]["name"] for o in result["options"] for leg in ferry_legs(o) for end in ("from", "to")}
                self.assertFalse(any(name in u for u in used), used)

    def test_first_pass_uses_the_last_check_rule(self):
        _install_fixture()
        found = {}
        real = planner.router.raptor

        def spy(*args, **kw):
            found["boardable"] = args[-1].boardable
            return real(*args, **kw)

        with patch.object(planner.router, "raptor", side_effect=spy):
            self.plan_blocked(PIER_11_LANDING)
        boardable = found["boardable"]
        self.assertFalse(boardable(PIER_11_LANDING))
        self.assertTrue(boardable(GREENPOINT_LANDING))
