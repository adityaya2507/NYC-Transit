"""NYC Ferry: the network, timetable and published fares from NYC Ferry's official GTFS (IN-06, stage 1).

Data: NYC Ferry's static GTFS (ferry.nyc/developer-tools; a revocable, non-exclusive right to use it to support
our product, subject to the ferry.nyc terms; see docs/licensing.md). No key.

Stage 1 is the data only: the planner and map don't use it yet. data/nycferry.json.gz is built by
`python manage.py build_nycferry_data` on the nycferry-data workflow (this machine can't download feeds).
It holds, like Metro-North's file:

    {"built", "source", "services", "patterns"}   timetable, in the subway timetable's format
    {"network": {"stations", "lines", "names"}}   landings and route patterns
    {"fares": [{"id", "price", "currency"}]}      only what fare_attributes.txt says; [] if the feed has none

Ids never clash: routes "NYCF-<route_id>", landings "NF<stop_id>". NYC Ferry is its own ticket: its fare is
never added to the OMNY total (stage 2 shows it beside it, like the LIRR).
"""
import csv
import io
import logging
import shutil
import tempfile
import threading
import urllib.request
import zipfile
from pathlib import Path

from . import lirr, timetable
from .httpfetch import MAX_ZIP_BYTES, read_capped

log = logging.getLogger(__name__)

SOURCE = "http://nycferry.connexionz.net/rtt/public/resource/gtfs.zip"
BUNDLED_PATH = Path(__file__).with_name("data") / "nycferry.json.gz"
ROUTE_PREFIX = "NYCF-"
STATION_PREFIX = "NF"
WALL_ST_PIER_11 = (40.703278, -74.006278)  # Manhattan hub; patterns are stored running away from it
USER_AGENT = "nyc-transit-class-project"


FERRY_ROUTE_TYPE = "4"


def is_route(route):
    """An NYC Ferry route id ("NYCF-ER")."""
    return str(route).startswith(ROUTE_PREFIX)


def _rows(gtfs_dir, name):
    path = Path(gtfs_dir) / name
    if not path.exists():
        return []
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def read_fares(gtfs_dir):
    """[{"id", "price", "currency"}] from fare_attributes.txt, or [] when the feed publishes none."""
    path = Path(gtfs_dir) / "fare_attributes.txt"
    if not path.exists():
        return []
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    fares = []
    for row in rows:
        try:
            price = round(float(row["price"]), 2)
        except (KeyError, TypeError, ValueError):
            continue  # a fare we can't read is left out, never guessed
        fares.append({"id": row.get("fare_id", ""), "price": price, "currency": row.get("currency_type", "")})
    return fares


def compile_feed(gtfs_dir, label=""):
    """An unzipped NYC Ferry GTFS folder -> the nycferry.json.gz dict (timetable + network + fares)."""
    from .management.commands.build_transit_data import build_rail

    # Only boats (GTFS route_type 4). The feed also lists NYC Ferry's free shuttle buses (the Rockaway
    # East/West routes, on street corners): they are not ferries and are left out, by name in "skipped".
    shuttles = {r["route_id"]: r.get("route_long_name") or r["route_id"] for r in _rows(gtfs_dir, "routes.txt")
                if (r.get("route_type") or "").strip() != FERRY_ROUTE_TYPE}
    network = build_rail(gtfs_dir, ROUTE_PREFIX, STATION_PREFIX, skip_routes=set(shuttles), city_end=WALL_ST_PIER_11)
    table = lirr.compile_feed(gtfs_dir, label=label, route_prefix=ROUTE_PREFIX, station_prefix=STATION_PREFIX)
    boats = set(network["names"])
    table["patterns"] = [p for p in table["patterns"] if p["route"] in boats]
    table["network"] = network
    table["skipped"] = sorted(shuttles.values())
    table["fares"] = read_fares(gtfs_dir)
    return table


def download_and_compile(path=BUNDLED_PATH):
    request = urllib.request.Request(SOURCE, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timetable.DOWNLOAD_TIMEOUT_SECONDS) as response:
        raw = read_capped(response, MAX_ZIP_BYTES)  # MU-10: every provider read is bounded
    folder = tempfile.mkdtemp(prefix="nycferry-gtfs-")
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            zf.extractall(folder)
        table = compile_feed(folder, label=SOURCE)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    if not table["patterns"]:
        raise ValueError("the NYC Ferry feed had no trips")
    timetable.save(table, path)
    return table


_state = {"table": None, "network": None, "fares": None, "error": None}
_lock = threading.Lock()


def _install(raw):
    network = raw.get("network") or {}
    stations, routes = set(network.get("stations", {})), set(network.get("names", {}))
    raw["patterns"] = [p for p in raw["patterns"] if p["route"] in routes and all(s in stations for s in p["stops"])]
    _state["table"], _state["network"], _state["fares"] = timetable.Timetable(raw), network, raw.get("fares") or []


def current(path=None):
    """The NYC Ferry Timetable, or None when data/nycferry.json.gz hasn't been built yet."""
    with _lock:
        if _state["table"] is None:
            source = Path(path or BUNDLED_PATH)
            if source.exists():
                try:
                    _install(timetable._read(source))
                    _state["error"] = None
                except Exception as error:  # noqa: BLE001 - a bad file means no NYC Ferry, not a crash
                    _state["error"] = str(error)
                    log.warning("nycferry: could not read %s: %s", source, error)
        return _state["table"]


def network():
    current()
    return _state["network"] or {"stations": {}, "lines": {}, "names": {}}


def fares():
    """The fares the feed publishes ([] if none or not built). Never a made-up default."""
    current()
    return list(_state["fares"] or [])


def reset():
    with _lock:
        _state.update(table=None, network=None, fares=None, error=None)


def status():
    t = _state["table"]
    return {"ready": t is not None, "error": _state["error"], "built": t.built if t else None,
            "patterns": len(t.patterns) if t else 0, "landings": len((_state["network"] or {}).get("stations", {})),
            "fares": len(_state["fares"] or [])}


# ---------- the map: landings, routes and the next boats (IN-06 stage 3) ----------

from django.views.decorators.http import require_GET  # noqa: E402 - the map API lives with its data

NEXT_PER_LANDING = 3


def next_boats(now=None):
    """{landing id: [{"route", "toward", "at"}]}: the next scheduled departures today, or None when the
    timetable doesn't cover today (never shown from an out-of-date timetable)."""
    from datetime import datetime

    table = current()
    if table is None:
        return None
    moment = now or datetime.now(timetable.NEW_YORK)
    day, seconds = timetable.service_day(moment)
    if not table.covers(day):
        return None
    midnight = timetable.midnight_epoch(day)
    names = network()["stations"]
    found = {}
    for pattern, starts in zip(table.patterns, table.starts_for(day)):
        toward = names.get(pattern["stops"][-1], {}).get("name", "")
        for i, sid in enumerate(pattern["stops"][:-1]):  # no departures from the last stop
            offset = pattern["offsets"][i]
            for start in starts:
                at = start + offset
                if at >= seconds:
                    found.setdefault(sid, []).append((at, pattern["route"], toward))
    return {sid: [{"route": r, "toward": w, "at": int(midnight + at)} for at, r, w in sorted(set(v))[:NEXT_PER_LANDING]]
            for sid, v in found.items()}


@require_GET
def map_api(request):
    """GET /api/nycferry/ -> landings, route lines and each landing's next scheduled boats."""
    from django.http import JsonResponse

    net = network()
    if not net["stations"]:
        return JsonResponse({"ok": False, "reason": "not_built"}, status=503)
    upcoming = next_boats()
    table = current()
    ends = max((s["end"] for s in table.services.values() if s.get("end")), default=None) if table else None
    landings = [{"id": sid, "name": s["name"], "lat": s["lat"], "lon": s["lon"], "accessible": bool(s.get("accessible")),
                 "routes": s.get("lines", []), "next": (upcoming or {}).get(sid, [])} for sid, s in net["stations"].items()]
    lines = {route: [p["shape"] for p in patterns] for route, patterns in net["lines"].items()}
    response = JsonResponse({
        "ok": True, "routes": net["names"], "lines": lines, "landings": landings,
        "scheduled": True, "covers_today": upcoming is not None, "timetable_ends": ends,
        "source": "NYC Ferry GTFS (published timetable, not live)",
    })
    response["Cache-Control"] = "public, max-age=60"
    return response
