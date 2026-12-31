"""CX-14: overlapping identical reads run once, and a failure releases every waiter."""
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import patch

from django.test import RequestFactory, SimpleTestCase, TransactionTestCase

from myapp import lines, mta, planned, timetable, views
from myapp.models import ServiceAlert
from myapp.singleflight import Flights

CALLERS = 8
SETTLE_SECONDS = 5.0  # the longest a test waits for its threads to line up


class Gate:
    """A slow piece of work: counts its runs and holds each one until released."""

    def __init__(self, result=None, error=None, results=None):
        self.calls = 0
        self.result, self.error, self.results = result, error, results
        self.release = threading.Event()
        self._lock = threading.Lock()

    def __call__(self, *args, **kwargs):
        with self._lock:
            self.calls += 1
            mine = self.calls
        self.release.wait(SETTLE_SECONDS)
        if self.error is not None:
            raise self.error
        return self.results[mine - 1] if self.results else self.result


def line_up(gate, flights, callers=CALLERS):
    """Wait until every caller is in: all running the work (no coalescing) or one running, the rest waiting."""
    end = time.monotonic() + SETTLE_SECONDS
    while time.monotonic() < end:
        waiting = sum(flights._calls[k].waiters for k in list(flights._calls)) if flights is not None else 0
        if gate.calls >= callers or (gate.calls >= 1 and gate.calls + waiting >= callers):
            return
        time.sleep(0.005)


def run_together(fn, gate, flights, callers=CALLERS):
    with ThreadPoolExecutor(callers) as pool:
        futures = [pool.submit(fn) for _ in range(callers)]
        line_up(gate, flights, callers)
        gate.release.set()
        return [f.exception() or f.result() for f in futures]


class FlightsTests(SimpleTestCase):
    def test_overlapping_calls_run_once_and_share_the_answer(self):
        flights, gate = Flights(), Gate(result=["answer"])
        results = run_together(lambda: flights.do("k", gate), gate, flights)
        self.assertEqual(gate.calls, 1)
        self.assertTrue(all(r is results[0] for r in results))  # the very same object
        self.assertEqual(flights.running(), 0)

    def test_different_keys_do_not_wait_for_each_other(self):
        flights, gate = Flights(), Gate(result=1)
        with ThreadPoolExecutor(2) as pool:
            a = pool.submit(flights.do, "a", gate)
            b = pool.submit(flights.do, "b", gate)
            line_up(gate, flights, 2)
            self.assertEqual(gate.calls, 2)
            gate.release.set()
            self.assertEqual((a.result(), b.result()), (1, 1))

    def test_a_failure_releases_every_waiter_and_is_not_remembered(self):
        flights, gate = Flights(), Gate(error=RuntimeError("database went away"))
        results = run_together(lambda: flights.do("k", gate), gate, flights)
        self.assertEqual(gate.calls, 1)
        self.assertEqual(len(results), CALLERS)
        self.assertTrue(all(isinstance(r, RuntimeError) for r in results))
        self.assertEqual(flights.running(), 0)
        self.assertEqual(flights.do("k", lambda: "fresh"), "fresh")  # the next call runs the work again

    def test_sequential_calls_each_run(self):
        flights, runs = Flights(), []
        flights.do("k", lambda: runs.append(1))
        flights.do("k", lambda: runs.append(1))
        self.assertEqual(len(runs), 2)


class LineDiagramTests(SimpleTestCase):
    def setUp(self):
        lines._diagram_cache.clear()
        lines._pattern_cache.clear()
        self.addCleanup(lines._diagram_cache.clear)
        self.addCleanup(lines._pattern_cache.clear)

    def test_overlapping_diagram_misses_build_once(self):
        gate = Gate(result=None)  # no layout: diagram() returns None, after the expensive part
        with patch.object(lines, "_layout", gate):
            results = run_together(lambda: lines.diagram("A"), gate, getattr(lines, "_flights", None))
        self.assertEqual(gate.calls, 1)
        self.assertEqual(results, [None] * CALLERS)

    def test_overlapping_service_pattern_misses_compute_once(self):
        table = SimpleNamespace(built="2026-12-31T00:00:00")
        gate = Gate(result={"patterns": []})
        with patch.object(timetable, "current", return_value=table), patch.object(lines, "_service_patterns", gate):
            results = run_together(lambda: lines.service_patterns("A"), gate, getattr(lines, "_flights", None))
            self.assertEqual(gate.calls, 1)
            self.assertTrue(all(r is results[0] for r in results))
            lines.service_patterns("A")  # cached now
            self.assertEqual(gate.calls, 1)

    def test_a_failed_diagram_build_releases_the_others(self):
        gate = Gate(error=ValueError("bad layout"))
        with patch.object(lines, "_layout", gate):
            results = run_together(lambda: lines.diagram("A"), gate, getattr(lines, "_flights", None))
        self.assertEqual(gate.calls, 1)
        self.assertTrue(all(isinstance(r, ValueError) for r in results))


class AlertReadTests(TransactionTestCase):
    def setUp(self):
        self.enterContext(patch.object(sys, "argv", ["manage.py", "shell"]))  # normal cache behaviour
        mta.forget_alerts()
        self.addCleanup(mta.forget_alerts)

    def test_overlapping_cold_reads_run_one_select(self):
        rows = [ServiceAlert(alert_id="x")]
        gate = Gate(result=rows)
        with patch.object(ServiceAlert.objects, "all", gate):
            results = run_together(mta.all_alerts, gate, getattr(mta, "_alert_reads", None))
        self.assertEqual(gate.calls, 1)
        self.assertTrue(all([a.alert_id for a in r] == ["x"] for r in results))

    def test_a_reader_after_a_save_does_not_join_the_older_read(self):
        old, new = [ServiceAlert(alert_id="old")], [ServiceAlert(alert_id="new")]
        gate = Gate(results=[old, new])
        with patch.object(ServiceAlert.objects, "all", gate), ThreadPoolExecutor(2) as pool:
            first = pool.submit(mta.all_alerts)
            line_up(gate, getattr(mta, "_alert_reads", None), 1)
            mta.forget_alerts()  # what save_alerts does after its commit
            second = pool.submit(mta.all_alerts)
            end = time.monotonic() + SETTLE_SECONDS
            while gate.calls < 2 and time.monotonic() < end:
                time.sleep(0.005)
            self.assertEqual(gate.calls, 2)  # its own SELECT, which sees the commit
            gate.release.set()
            self.assertEqual([a.alert_id for a in first.result()], ["old"])  # it overlapped the save
            self.assertEqual([a.alert_id for a in second.result()], ["new"])
        # and only the read that began after the save may fill the cache
        cached = mta._alerts_cache["alerts"]
        self.assertIn(None if cached is None else [a.alert_id for a in cached], (None, ["new"]))

    def test_a_failed_read_releases_the_others_and_caches_nothing(self):
        gate = Gate(error=RuntimeError("connection reset"))
        with patch.object(ServiceAlert.objects, "all", gate):
            results = run_together(mta.all_alerts, gate, getattr(mta, "_alert_reads", None))
        self.assertEqual(gate.calls, 1)
        self.assertTrue(all(isinstance(r, RuntimeError) for r in results))
        self.assertIsNone(mta._alerts_cache["alerts"])


def snapshot(serial):
    rows = mta.AlertSnapshot()
    rows.serial = serial
    return rows


class PlannedCalendarTests(SimpleTestCase):
    def setUp(self):
        planned._answers.clear()
        self.addCleanup(planned._answers.clear)

    def test_overlapping_identical_calendar_requests_build_once(self):
        gate = Gate(result='{"days": []}')
        factory = RequestFactory()
        with patch.object(views, "refresh_if_stale", return_value=None), \
                patch.object(planned, "all_alerts", return_value=snapshot(1)), \
                patch.object(planned, "_planned_body", gate):
            results = run_together(lambda: planned.planned_api(factory.get("/api/planned/?borough=Queens")),
                                   gate, getattr(planned, "_flights", None))
        self.assertEqual(gate.calls, 1)
        self.assertTrue(all(r.status_code == 200 and r.content == b'{"days": []}' for r in results))
