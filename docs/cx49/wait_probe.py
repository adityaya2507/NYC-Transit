"""Real elapsed waits on a deliberately stalled local loader. No schedule or network I/O."""
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event
from unittest.mock import patch

from myapp import buses, planner, typical_buses


def trial(limit):
    release = Event()
    gate = Barrier(4)
    state = dict(buses=None, loading=False, error=None)

    def blocked():
        if not release.wait(40):
            raise TimeoutError("fixture was not released")
        return object()

    def request(i):
        gate.wait(5)
        start = time.perf_counter()
        if i % 2:
            result = planner._bus_extras(None, (40.733, -73.7165), None, True)
        else:
            result = typical_buses.network([(40.733, -73.7165)], None, 0)
        assert result is None
        return round(time.perf_counter() - start, 3)

    with patch.object(buses, "_state", state), patch.object(buses, "load", side_effect=blocked) as load, \
            patch.object(planner, "BUS_LOAD_WAIT_SECONDS", limit), \
            patch.object(typical_buses, "BUS_LOAD_WAIT_SECONDS", limit):
        try:
            with ThreadPoolExecutor(4) as pool:
                elapsed = list(pool.map(request, range(4)))
            assert load.call_count == 1
        finally:
            release.set()
            if state.get("loader"):
                state["loader"].join(5)
        assert buses.current() is not None
        print(limit, elapsed, flush=True)


assert planner.BUS_LOAD_WAIT_SECONDS == typical_buses.BUS_LOAD_WAIT_SECONDS
trial(planner.BUS_LOAD_WAIT_SECONDS)
trial(1)
