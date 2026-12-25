"""The LIRR timetable for the trip planner, from the MTA's free LIRR GTFS (no key).

The schedule comes from data/lirr.json.gz, built by the data-bus-* workflow (compiling the feed on
Render's 0.1 CPU starved the server, so it only refreshes itself when LIRR_DOWNLOAD=1). Route and station ids match data/transit.json's LIRR part
("LIRR-<route_id>", "L<stop_id>"), so the rest of the app already knows the stations and lines.

LIRR trains need their own ticket (not OMNY/MetroCard), so the planner only offers them by
default when they save real time, and always when the rider turns the LIRR on.
"""
import io
import logging
import os
import tempfile
import threading
import time
import urllib.request
import zipfile
from datetime import datetime
from pathlib import Path

from . import timetable
from .timetable import NEW_YORK, OFFSET_ROUND_SECONDS, _csv, _has, _seconds
from .httpfetch import MAX_ZIP_BYTES, read_capped

log = logging.getLogger(__name__)

SOURCE = "https://rrgtfsfeeds.s3.amazonaws.com/gtfslirr.zip"
BUNDLED_PATH = Path(__file__).with_name("data") / "lirr.json.gz"
RUNTIME_PATH = Path(os.environ.get("LIRR_PATH", Path(tempfile.gettempdir()) / "nyc-transit-lirr.json.gz"))
MAX_AGE_SECONDS = 24 * 3600
ROUTE_PREFIX = "LIRR-"
STATION_PREFIX = "L"


def compile_feed(source, label="", route_prefix=ROUTE_PREFIX, station_prefix=STATION_PREFIX):
    """LIRR GTFS (ZipFile or folder) -> a table in the subway timetable's format.

    The prefixes keep another railroad's ids apart (Metro-North uses this too, see mnr.py).
    """
    trips = {}
    for row in _csv(source, "trips.txt"):
        trips[row["trip_id"]] = (route_prefix + row["route_id"], row.get("direction_id", ""), row["service_id"], row.get("trip_headsign", ""))
    services = {}
    if _has(source, "calendar.txt"):
        for row in _csv(source, "calendar.txt"):
            days = "".join(row[d] for d in ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"))
            services[row["service_id"]] = {"days": days, "start": row["start_date"], "end": row["end_date"], "add": [], "remove": []}
    if _has(source, "calendar_dates.txt"):
        for row in _csv(source, "calendar_dates.txt"):
            entry = services.setdefault(row["service_id"], {"days": "0000000", "start": "", "end": "", "add": [], "remove": []})
            entry["add" if row["exception_type"] == "1" else "remove"].append(row["date"])
    rows_by_trip = {}
    for row in _csv(source, "stop_times.txt"):
        if row["trip_id"] in trips:
            clock = row.get("departure_time") or row.get("arrival_time")
            if clock:
                rows_by_trip.setdefault(row["trip_id"], []).append((int(row["stop_sequence"]), _seconds(clock), row["stop_id"]))
    patterns = {}
    for trip_id, rows in rows_by_trip.items():
        route, direction, service, sign = trips[trip_id]
        if len(rows) < 2:
            continue
        rows.sort()
        start = rows[0][1]
        stops = [station_prefix + stop for _, _, stop in rows]
        offsets = [round((t - start) / OFFSET_ROUND_SECONDS) * OFFSET_ROUND_SECONDS for _, t, _ in rows]
        key = (route, direction, tuple(stops), tuple(offsets))
        entry = patterns.get(key)
        if entry is None:
            entry = patterns[key] = {"route": route, "dir": direction, "stops": stops, "offsets": offsets, "headsign": sign, "trips": {}}
        entry["trips"].setdefault(service, []).append((start, trip_id))
    for entry in patterns.values():
        # "ids" runs beside "trips" (same order), so a train the live feed cancels can be found by its
        # GTFS trip id (BUG-41). Older files have no "ids"; they still load (timetable.Timetable.trip_starts).
        entry["ids"] = {}
        for service, pairs in entry["trips"].items():
            pairs.sort()
            entry["trips"][service] = [start for start, _ in pairs]
            entry["ids"][service] = [trip_id for _, trip_id in pairs]
    return {"built": datetime.now(NEW_YORK).isoformat(timespec="seconds"), "source": label, "services": services,
            "patterns": list(patterns.values())}


def download_and_compile(path=RUNTIME_PATH):
    request = urllib.request.Request(SOURCE, headers={"User-Agent": "nyc-transit-class-project"})
    with urllib.request.urlopen(request, timeout=timetable.DOWNLOAD_TIMEOUT_SECONDS) as response:
        raw = read_capped(response, MAX_ZIP_BYTES)
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        table = compile_feed(zf, label=SOURCE)
    if table["patterns"]:
        timetable.save(table, path)
    return table


_state = {"table": None, "loading": False, "error": None}
_lock = threading.Lock()


def _install(raw):
    known = _known()
    raw["patterns"] = [p for p in raw["patterns"] if p["route"] in known["routes"] and all(s in known["stations"] for s in p["stops"])]
    _state["table"] = timetable.Timetable(raw)


def _known():
    from . import transit
    data = transit.load_transit().get("lirr", {})
    return {"routes": set(data.get("names", {})), "stations": set(data.get("stations", {}))}


def current():
    """The LIRR Timetable, or None (and start loading/refreshing it in the background)."""
    with _lock:
        if _state["table"] is None:
            for path in (RUNTIME_PATH, BUNDLED_PATH):
                if Path(path).exists():
                    try:
                        _install(timetable._read(path))
                        break
                    except Exception as error:  # noqa: BLE001
                        log.warning("lirr: could not read %s: %s", path, error)
        fresh = RUNTIME_PATH.exists() and time.time() - RUNTIME_PATH.stat().st_mtime < MAX_AGE_SECONDS
        # Compiling the feed takes the whole CPU for a while: on Render's 0.1 CPU that starves the
        # health check and Render restarts the server. So the server only refreshes it when
        # LIRR_DOWNLOAD=1; otherwise the bundled file (rebuilt by the data-bus-* workflow) is used.
        if fresh or _state["loading"] or not timetable.downloads_allowed() or os.environ.get("LIRR_DOWNLOAD") != "1":
            return _state["table"]
        _state["loading"] = True

    def work():
        try:
            _install(download_and_compile())
            _state["error"] = None
        except Exception as error:  # noqa: BLE001
            _state["error"] = str(error)
            log.warning("lirr: refresh failed: %s", error)
        finally:
            _state["loading"] = False

    threading.Thread(target=work, name="lirr", daemon=True).start()
    return _state["table"]


def reference_day(table, day):
    """`day`, or (when the LIRR schedule doesn't reach it) the nearest same weekday it covers."""
    if table.covers(day):
        return day
    from datetime import datetime as _dt, timedelta
    # The LIRR feed lists its days in calendar_dates (no ranges), so look at both.
    dates = [x["start"] for x in table.services.values() if x["start"]] + [x["end"] for x in table.services.values() if x["end"]]
    dates += [d for x in table.services.values() for d in x["add"]]
    if not dates:
        return day
    first, last = _dt.strptime(min(dates), "%Y%m%d").date(), _dt.strptime(max(dates), "%Y%m%d").date()
    if day < first:
        return first + timedelta(days=(day.weekday() - first.weekday()) % 7)
    return last - timedelta(days=(last.weekday() - day.weekday()) % 7)


def status():
    t = _state["table"]
    return {"ready": t is not None, "loading": _state["loading"], "error": _state["error"],
            "built": t.built if t else None, "patterns": len(t.patterns) if t else 0}
