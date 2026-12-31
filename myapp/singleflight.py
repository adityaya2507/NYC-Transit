"""One computation per key at a time (CX-14).

When several requests miss the same cache entry together (the Lines page after a timetable reload, the planned-work
calendar after new alerts, every page after the alert cache expires), each used to do the same slow work: the same
SELECT, the same line diagram, the same calendar. A `Flights` object lets the first caller do it while the others
with the same key wait and get its answer. If the work fails, every waiter gets the same exception straight away,
so nobody is left waiting, and the next call starts afresh: a failure is never remembered.

Only calls that overlap are joined. Nothing is cached here; each caller keeps its own cache as before.
"""
import threading


class _Call:
    __slots__ = ("done", "value", "error", "waiters")

    def __init__(self):
        self.done = threading.Event()
        self.value = None
        self.error = None
        self.waiters = 0


class Flights:
    """`do(key, work)`: run `work()` once for every overlapping call with the same (hashable) key."""

    def __init__(self):
        self._lock = threading.Lock()
        self._calls = {}

    def do(self, key, work):
        with self._lock:
            call = self._calls.get(key)
            leader = call is None
            if leader:
                call = self._calls[key] = _Call()
            else:
                call.waiters += 1
        if not leader:
            call.done.wait()
            if call.error is not None:
                raise call.error
            return call.value
        try:
            call.value = work()
        except BaseException as exc:
            call.error = exc
            raise
        finally:
            with self._lock:
                self._calls.pop(key, None)  # the next call after this one runs the work again
            call.done.set()  # set last: a waiter woken now always sees the value or the error
        return call.value

    def waiting(self, key):
        """How many callers are waiting on the call running for `key` (0 if none): for tests and diagnostics."""
        with self._lock:
            call = self._calls.get(key)
            return call.waiters if call is not None else 0

    def running(self):
        """How many keys have a call running now."""
        with self._lock:
            return len(self._calls)
