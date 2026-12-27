"""Local bundled catalog and pinned journey response-size checks."""
import gzip
import json
import os
import socket
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
JOURNEYS = (("371", "169", 14, 23), ("174", "317", 8, 0), ("327", "298", 14, 13))


def check(condition, reason):
    if not condition:
        raise AssertionError(reason)


def sizes(response):
    return len(response.content), len(gzip.compress(response.content, compresslevel=6, mtime=0))


def run():
    import django
    from django.conf import settings
    settings.DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
    django.setup()
    from django.test import RequestFactory
    from django.urls import resolve
    from myapp import mta, planned, planner, timetable, transit
    from myapp.journey_checks import load_timetable

    factory = RequestFactory()

    def get(path, params=None, status=200):
        match = resolve(path)
        response = match.func(factory.get(path, data=params), **match.kwargs)
        check(response.status_code == status, f"Unexpected status for {path}")
        return response

    for path in ("/api/map/", "/api/stations/"):
        response = get(path)
        items = json.loads(response.content)["stations"]
        check(items and response.content == get(path, {"unused": "fixture"}).content, "Static variant")
        print(path, len(items), sizes(response))

    check(transit.MAX_EXITS == 16 and transit.MAX_OPTIONS == 4, "Recheck consumer limits")
    get("/api/exits/unknown/", status=404)
    records = []
    for station in transit.catalog()["stations"]:
        response = get(f"/api/exits/{station['id']}/")
        payload = json.loads(response.content)
        check(payload["station"] == station["id"], "Station mismatch")
        check(len(payload["exits"]) <= transit.MAX_EXITS, "Exit limit")
        records.append((len(response.content), station["id"], len(payload["exits"])))
    print("exit count", len(records), "largest raw bytes, station, exits", max(records))

    path = "/api/exits/174/"
    for count in (0, transit.MAX_EXITS, transit.MAX_EXITS + 1):
        exits = [dict(kind="stairs", lat=40.7 + i / 1000, lon=-74) for i in range(count)]
        expected = exits[:transit.MAX_EXITS]
        if count:
            exits.insert(0, dict(exits[0]))
        with patch.object(transit, "load_exits", return_value={"complexes": {}, "exits": {"174": exits}}):
            check(json.loads(get(path).content)["exits"] == expected, "Exit order or deduplication")

    get("/api/trip/", status=400)
    with patch.object(timetable, "current", return_value=load_timetable()), \
            patch.object(mta, "all_alerts", return_value=[]), \
            patch.object(planned, "all_alerts", return_value=[]), \
            patch.object(planner, "EXTRA_SEARCH_BUDGET_SECONDS", float("inf")):
        for start, goal, hour, minute in JOURNEYS:
            depart = datetime(2017, 7, 12, hour, minute, tzinfo=ZoneInfo("America/New_York"))
            params = {"from": start, "to": goal, "depart": int(depart.timestamp())}
            response = get("/api/trip/", params)
            data = json.loads(response.content)
            check(data["basis"] == "timetable" and data["options"], "Fallback or empty journey")
            check(len(data["options"]) <= transit.MAX_OPTIONS, "Journey limit")
            print(start, goal, len(data["options"]), sizes(response))
            if (start, goal) == ("371", "169"):
                check(len(data["options"]) == transit.MAX_OPTIONS, "Lost maximum-size fixture")
                with patch.object(transit, "MAX_OPTIONS", 1):
                    limited = json.loads(get("/api/trip/", params).content)
                check(limited["options"] == data["options"][:1], "Changed first alternative")


if __name__ == "__main__":
    env = dict(PATH=os.environ["PATH"], PYTHONPATH=str(ROOT), TIMETABLE_DOWNLOAD="0",
               DJANGO_SETTINGS_MODULE="nyctransit.settings")
    if sys.argv[1:] == ["--child"]:
        with patch.object(socket.socket, "connect", side_effect=AssertionError("network disabled")) as dial:
            run()
            dial.assert_not_called()
    else:
        subprocess.run([sys.executable, str(Path(__file__).resolve()), "--child"],
                       cwd=ROOT, env=env, check=True, timeout=120)
