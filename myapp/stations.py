"""Bundled MTA station catalog. Treat the shared catalog and its rows as read-only."""
import hashlib
import json
from functools import cached_property
from pathlib import Path
from threading import Lock

from django.http import HttpResponse, JsonResponse
from django.utils.cache import get_conditional_response
from django.views.decorators.http import require_GET

CATALOG_PATH = Path(__file__).with_name("data") / "stations.json"


class _Snapshot:
    def __init__(self):
        self.data = json.loads(CATALOG_PATH.read_text())
        self._payload = None

    @property
    def payload(self):
        # Cache bytes only. Headers and cookies belong to individual responses.
        # cached_property permits duplicate first evaluations on Python 3.12+.
        if self._payload is None:
            with _load_lock:
                if self._payload is None:
                    self._payload = JsonResponse(self.data).content
        return self._payload

    @cached_property
    def etag(self):
        # Compression changes bytes (including random padding), not catalog semantics.
        return f'W/"{hashlib.sha256(self.payload).hexdigest()}"'

    @cached_property
    def by_id(self):
        index = {}
        for station in self.data["stations"]:
            index.setdefault(station["id"], station)
        return index

    @cached_property
    def unique_names(self):
        index = {}
        for station in self.data["stations"]:
            key = station["name"].casefold()
            index[key] = None if key in index else station
        return index


_current = None
_load_lock = Lock()


def _snapshot():
    global _current
    # Keep warm station lookups off the lock. Publish only a fully parsed catalog.
    snapshot = _current
    if snapshot is not None:
        return snapshot
    with _load_lock:
        if _current is None:
            _current = _Snapshot()
        return _current


def _clear_catalog():
    global _current
    # A read that started before import must not repopulate the cache after invalidation.
    with _load_lock:
        _current = None


def catalog():
    return _snapshot().data


# import_stations calls this after replacing the file. Discard all derived data together.
catalog.cache_clear = _clear_catalog


def station_by_id(station_id):
    return _snapshot().by_id.get(station_id) if isinstance(station_id, str) else None


def resolve_name(name):
    return _snapshot().unique_names.get(name.casefold())


@require_GET
def stations_api(request):
    snapshot = _snapshot()
    response = HttpResponse(snapshot.payload, content_type="application/json")
    response["ETag"] = snapshot.etag
    response["Cache-Control"] = "no-cache"
    # GZipMiddleware skips short responses, including a bodyless 304.
    response["Vary"] = "Accept-Encoding"
    return get_conditional_response(request, etag=snapshot.etag, response=response)
