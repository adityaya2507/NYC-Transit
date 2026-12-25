"""Bundled MTA station catalog. Treat the shared catalog and its rows as read-only."""
import json
from functools import cached_property, lru_cache
from pathlib import Path

from django.http import HttpResponse, JsonResponse
from django.views.decorators.http import require_GET

CATALOG_PATH = Path(__file__).with_name("data") / "stations.json"


class _Snapshot:
    def __init__(self):
        self.data = json.loads(CATALOG_PATH.read_text())

    @cached_property
    def payload(self):
        # Cache bytes only. Headers and cookies belong to individual responses.
        return JsonResponse(self.data).content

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


@lru_cache(maxsize=1)
def _snapshot():
    return _Snapshot()


def catalog():
    return _snapshot().data


# import_stations calls this after replacing the file. Discard all derived data together.
catalog.cache_clear = _snapshot.cache_clear


def station_by_id(station_id):
    return _snapshot().by_id.get(station_id) if isinstance(station_id, str) else None


def resolve_name(name):
    return _snapshot().unique_names.get(name.casefold())


@require_GET
def stations_api(request):
    return HttpResponse(_snapshot().payload, content_type="application/json")
