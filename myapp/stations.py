"""Bundled MTA station catalog. Treat the shared catalog and its rows as read-only."""
import hashlib
import json
from functools import cached_property
from pathlib import Path
from threading import Lock

from django.http import HttpResponse, JsonResponse
from django.http.response import ResponseHeaders
from django.utils.cache import get_conditional_response
from django.views.decorators.http import require_GET

CATALOG_PATH = Path(__file__).with_name("data") / "stations.json"


class _Snapshot:
    def __init__(self):
        self.data = json.loads(CATALOG_PATH.read_text())
        self._representation = None

    @property
    def representation(self):
        # Publish the bytes and weak tag together. Concurrent first requests
        # must not serialize or hash the same revision more than once.
        if self._representation is None:
            with _load_lock:
                if self._representation is None:
                    body = JsonResponse(self.data).content
                    self._representation = body, f'W/"{hashlib.sha256(body).hexdigest()}"'
        return self._representation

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
# Non-reentrant. Protects snapshot publication and the first body/tag pair.
# Do not call _snapshot() while holding it.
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


class _NotModifiedHeaders(ResponseHeaders):
    """Omit Content-Length only on catalog 304s (RFC 9110 section 8.6)."""

    def __setitem__(self, key, value):
        # CommonMiddleware measures the empty 304 body. The corresponding 200
        # can have variable gzip padding, so we cannot supply its length.
        if key.lower() != "content-length":
            super().__setitem__(key, value)


@require_GET
def stations_api(request):
    body, etag = _snapshot().representation
    response = HttpResponse(body, content_type="application/json")
    response["ETag"] = etag
    response["Cache-Control"] = "no-cache"
    # GZipMiddleware skips short responses, including a bodyless 304.
    response["Vary"] = "Accept-Encoding"
    response = get_conditional_response(request, etag=etag, response=response)
    if response.status_code == 304:
        response.headers = _NotModifiedHeaders(response.headers)
    return response
