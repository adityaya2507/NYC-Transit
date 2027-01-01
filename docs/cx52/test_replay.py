"""Fast checks of sampling and pairing. No Django setup or timetable needed."""
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace

from probe import search_phase
from replay import KINDS, arrival_errors, assess, select
from report import check


class ArrivalTests(unittest.TestCase):
    case = SimpleNamespace(kind="step_free_arrive_by", ask={"arrive_by": datetime.fromtimestamp(1000, timezone.utc)})

    def test_earliest_can_be_a_later_card_or_an_improved_route(self):
        for index, bound in ((730, 940), (735, 850)):
            for at in (bound, bound - 1):
                self.assertEqual(arrival_errors(index, self.case, [{"arrive_at": 1000}, {"arrive_at": at}]), [])

    def test_just_meeting_deadline_or_refusing_is_a_regression(self):
        for index in (730, 735):
            for options in ([], [{"arrive_at": 1000}]):
                self.assertTrue(arrival_errors(index, self.case, options))

    def test_other_station_closures_can_still_refuse(self):
        self.assertEqual(arrival_errors(336, self.case, []), [])

    def test_changed_fixture_kind_is_rejected(self):
        with self.assertRaises(ValueError):
            arrival_errors(730, SimpleNamespace(kind="depart"), [])


class RefusalTests(unittest.TestCase):
    def test_no_walkable_station_only_excuses_an_empty_option_list(self):
        case = SimpleNamespace(kind="short_walk")
        checks = SimpleNamespace(no_station_on_foot=lambda c: True, _no_trip_expected=lambda c, table: False,
                                 problems_with=lambda c, a: ["invalid trip"])
        self.assertEqual(assess(checks, case, None, {"options": []}), (True, []))
        self.assertEqual(assess(checks, case, None, None), (True, ["unexpected refusal"]))
        self.assertEqual(assess(checks, case, None, {"options": [{}]}), (False, ["invalid trip"]))

    def test_empty_answer_with_access_is_still_an_error(self):
        checks = SimpleNamespace(no_station_on_foot=lambda c: False, problems_with=lambda c, a: ["no options"])
        self.assertEqual(assess(checks, None, None, {"options": []}), (False, ["no options"]))


class PhaseTests(unittest.TestCase):
    def phase(self, *frames):
        frame = None
        for name in reversed(frames):
            code = SimpleNamespace(co_qualname=name, co_name=name.split(".")[-1])
            frame = SimpleNamespace(f_code=code, f_back=frame)
        return search_phase(frame)

    def test_historical_and_wrapped_calls_keep_their_phase(self):
        for caller in ("_latest_departure", "plan_timed", "search"):
            for helpers in ((), ("run_all", "_shuttle_rides")):
                self.assertEqual(self.phase(*helpers, "plan_timed.<locals>.run", caller), caller)

    def test_earlier_fewer_rides_search_is_attributed_to_its_caller(self):
        self.assertEqual(self.phase("plan_timed.<locals>.run", "<lambda>", "_fewer_rides_earlier"),
                         "_fewer_rides_earlier")

    def test_missing_boundary_fails_instead_of_reporting_a_wrapper(self):
        for frames in [(), ("run_all", "plan_timed", "plan_timed.<locals>.run", "search"), ("unittest.run",)]:
            with self.assertRaises(RuntimeError):
                self.phase(*frames)


class PairedSampleTests(unittest.TestCase):
    def setUp(self):
        self.pool = [SimpleNamespace(kind=k) for k in KINDS for _ in range(30)]
        self.sample = select(self.pool)
        self.rows = [dict(position=p, index=i, repeat=r, kind=c.kind, errors=[])
                     for r in range(3) for p, (i, c) in enumerate(self.sample)]

    def test_seed_repeats_and_all_strata_are_present(self):
        self.assertEqual(select(self.pool), self.sample)
        check(self.rows)

    def test_incomplete_run(self):
        with self.assertRaises(ValueError):
            check(self.rows[:-1])

    def test_duplicate_row(self):
        self.rows[-1] = self.rows[0]
        with self.assertRaises(ValueError):
            check(self.rows)

    def test_reordered_fixture(self):
        self.rows[300]["index"] += 1
        with self.assertRaises(ValueError):
            check(self.rows)

    def test_failed_oracle(self):
        self.rows[-1]["errors"] = ["arrival mismatch"]
        with self.assertRaises(ValueError):
            check(self.rows)

    def test_missing_kind(self):
        with self.assertRaises(ValueError):
            select(self.pool[10:])


if __name__ == "__main__":
    unittest.main()
