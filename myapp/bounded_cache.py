"""Small in-memory caches bounded by entries, retained bytes and age (CX-16).

The app keeps a few per-process caches outside the alert history: line service patterns and diagrams, the
planned-work calendar's answers, the day's active timetable services and Bus Time stop answers. Each used to be a
plain dict that was emptied all at once when it passed a fixed number of keys, and whose entries never expired. So a
stream of new keys (other dates, other query strings, other bus stops) dropped every useful entry at once, an entry
for yesterday stayed until the cliff, and nothing bounded how many bytes the kept answers held.

`BoundedCache` keeps the newest-used entries and evicts, oldest-used first, whatever is past its age or would take the
cache past its entry or byte budget. An answer bigger than the whole byte budget is not kept at all. Sizes are an
estimate (`approx_size`), computed once when an entry is stored, never on a read.
"""
import sys
import threading
import time
from collections import OrderedDict

_CONTAINERS = (dict, list, tuple, set, frozenset)


def approx_size(value):
    """Rough retained bytes of `value`: `sys.getsizeof` summed over dicts, lists, tuples and sets, each object once."""
    seen = set()
    total = 0
    stack = [value]
    while stack:
        item = stack.pop()
        if id(item) in seen:
            continue
        seen.add(id(item))
        total += sys.getsizeof(item)
        if isinstance(item, dict):
            stack.extend(item.keys())
            stack.extend(item.values())
        elif isinstance(item, _CONTAINERS):
            stack.extend(item)
    return total


class BoundedCache:
    """A thread-safe LRU map with an entry limit, a byte budget and a maximum age.

    Reads (`get`, `in`, `[]`) never return an entry older than `max_age_seconds`. Writes evict expired entries, then
    the least recently used ones until both budgets hold.
    """

    def __init__(self, max_entries, max_bytes, max_age_seconds, size=approx_size, clock=time.monotonic):
        self.max_entries = max_entries
        self.max_bytes = max_bytes
        self.max_age_seconds = max_age_seconds
        self._size = size
        self._clock = clock
        self._lock = threading.Lock()
        self._items = OrderedDict()  # key -> (stored at, bytes, value), least recently used first
        self._bytes = 0
        self.evicted = 0  # dropped for age or budget
        self.refused = 0  # too big to keep at all

    def get(self, key, default=None):
        with self._lock:
            hit = self._items.get(key)
            if hit is None:
                return default
            if self._clock() - hit[0] > self.max_age_seconds:
                self._drop(key)
                return default
            self._items.move_to_end(key)
            return hit[2]

    def __contains__(self, key):
        return self.get(key, _MISSING) is not _MISSING

    def __getitem__(self, key):
        value = self.get(key, _MISSING)
        if value is _MISSING:
            raise KeyError(key)
        return value

    def __setitem__(self, key, value):
        size = self._size(value)
        with self._lock:
            if key in self._items:
                self._drop(key, counted=False)
            if size > self.max_bytes:
                self.refused += 1
                return
            now = self._clock()
            self._items[key] = (now, size, value)
            self._bytes += size
            self._evict(now)

    def pop(self, key, default=None):
        with self._lock:
            hit = self._items.get(key)
            if hit is None:
                return default
            self._drop(key, counted=False)
            return hit[2]

    def clear(self):
        with self._lock:
            self._items.clear()
            self._bytes = 0

    def __len__(self):
        with self._lock:
            return len(self._items)

    def retained_bytes(self):
        with self._lock:
            return self._bytes

    def stats(self):
        with self._lock:
            return {"entries": len(self._items), "bytes": self._bytes, "max_entries": self.max_entries,
                    "max_bytes": self.max_bytes, "max_age_seconds": self.max_age_seconds,
                    "evicted": self.evicted, "refused": self.refused}

    def _drop(self, key, counted=True):
        _, size, _ = self._items.pop(key)
        self._bytes -= size
        if counted:
            self.evicted += 1

    def _evict(self, now):
        oldest_allowed = now - self.max_age_seconds
        for key in [k for k, (at, _, _) in self._items.items() if at < oldest_allowed]:
            self._drop(key)
        while self._items and (len(self._items) > self.max_entries or self._bytes > self.max_bytes):
            self._drop(next(iter(self._items)))


_MISSING = object()
