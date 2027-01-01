"""Repeat existing deterministic Django resilience fixtures on isolated SQLite."""
import json
import os
import resource
import socket
import time
import unittest
from unittest.mock import patch

import django
from django.test.runner import DiscoverRunner

GROUPS = {
    "test_history_cache.HistoryCacheTests": (
        "cold_then_warm_and_external_writer_expiry",
        "bounds_evict_oldest_without_truncating_oversize_results",
        "overlapping_reads",
        "timed_out_waiter_reads_without_publishing",
        "distinct_failed_windows_release_every_entry",
    ),
    "test_alert_cache.AlertReadBoundaries": ("cold_fill_racing_commit", "rollback_cannot_publish"),
    "test_health_feeds.HealthFeedSnapshotTests": (
        "a_thread_that_cannot_start_gives_the_reservation_back",
        "a_stale_copy_is_refreshed_by_one_download_in_the_background",
        "concurrent_calls_start_one_download_even_before_the_thread_runs",
    ),
    "test_bus_warm_start.ThreadStartFailsTests": (
        "a_thread_that_cannot_start_is_recorded_then_retried_after_the_cooldown",
    ),
    "test_timetable_timeout.ChildTimeoutTests": ("loading_ends_after_a_timeout",),
}
LABELS = [f"myapp.{group}.test_{name}" for group, names in GROUPS.items() for name in names]
CYCLES = 20


class Measurements(unittest.TextTestResult):
    def startTest(self, test):
        super().startTest(test)
        self.wall = time.perf_counter()
        self.cpu = time.process_time()

    def stopTest(self, test):
        print(json.dumps(dict(test=test.id(), ms=(time.perf_counter() - self.wall)*1000,
                              cpu_ms=(time.process_time() - self.cpu)*1000,
                              peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)))
        super().stopTest(test)


class Repeat(DiscoverRunner):
    def build_suite(self, *args, **kwargs):
        build = super().build_suite
        return unittest.TestSuite(build(*args, **kwargs) for _ in range(CYCLES))

    def get_resultclass(self):
        return Measurements

    def run_suite(self, suite, **kwargs):
        result = super().run_suite(suite, **kwargs)
        if result.testsRun != len(LABELS) * CYCLES or result.skipped:
            raise AssertionError("Missing resilience coverage")
        return result


def reject(*args, **kwargs):
    raise AssertionError("Offline only")


if __name__ == "__main__":
    if os.environ.get("DATABASE_URL") or os.environ.get("OLD_DATABASE_URL"):
        raise RuntimeError("Use the clean environment in the README")
    os.environ.update(DJANGO_SETTINGS_MODULE="nyctransit.settings", TIMETABLE_DOWNLOAD="0")
    with patch.object(socket.socket, "connect", reject), patch.object(socket, "getaddrinfo", reject):
        django.setup()
        from django.db import connection
        if connection.vendor != "sqlite":
            raise RuntimeError("Expected local SQLite")
        raise SystemExit(bool(Repeat(verbosity=0, interactive=False).run_tests(LABELS)))
