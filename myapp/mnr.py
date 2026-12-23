"""Metro-North: the network and timetable from the MTA's free Metro-North GTFS (no key).

Stage 1 of CL-09: the data only. The planner, fares and map don't use it yet, so riders see no
change. data/mnr.json.gz is built by `python manage.py build_mnr_data` (on the mnr-data workflow:
the machine that edits this repo can't download MTA feeds, and Render is too small to compile one).
It holds both halves, so the subway's transit.json doesn't need rebuilding:

    {"built", "source", "services", "patterns"}  the timetable, in the subway timetable's format
    {"network": {"stations", "lines", "names"}}  stations and stopping patterns, like transit.json's LIRR part

Ids never clash with the subway or the LIRR: routes are "MNR-<route_id>", stations "MN<stop_id>".
"""
import io
import logging
import shutil
import tempfile
import threading
import urllib.request
import zipfile
from pathlib import Path

from . import lirr, timetable

log = logging.getLogger(__name__)

SOURCE = "https://rrgtfsfeeds.s3.amazonaws.com/gtfsmnr.zip"
BUNDLED_PATH = Path(__file__).with_name("data") / "mnr.json.gz"
ROUTE_PREFIX = "MNR-"
STATION_PREFIX = "MN"
GRAND_CENTRAL = (40.752998, -73.977056)  # the city end of every line; patterns are stored running away from it
USER_AGENT = "nyc-transit-class-project"
MAX_DOWNLOAD_BYTES = 50 * 1024 * 1024  # the real feed is a few MB; refuse anything far bigger
MAX_EXTRACT_BYTES = 400 * 1024 * 1024  # unzipped total, so a malformed or hostile zip can't fill the disk


def compile_feed(gtfs_dir, label=""):
    """An unzipped Metro-North GTFS folder -> the mnr.json.gz dict (timetable + network)."""
    from .management.commands.build_transit_data import build_rail

    network = build_rail(gtfs_dir, ROUTE_PREFIX, STATION_PREFIX, city_end=GRAND_CENTRAL)
    table = lirr.compile_feed(gtfs_dir, label=label, route_prefix=ROUTE_PREFIX, station_prefix=STATION_PREFIX)
    table["network"] = network
    return table


def download_and_compile(path=BUNDLED_PATH):
    request = urllib.request.Request(SOURCE, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timetable.DOWNLOAD_TIMEOUT_SECONDS) as response:
        raw = response.read(MAX_DOWNLOAD_BYTES + 1)
    if len(raw) > MAX_DOWNLOAD_BYTES:
        raise ValueError(f"the Metro-North feed is over {MAX_DOWNLOAD_BYTES} bytes")
    folder = tempfile.mkdtemp(prefix="mnr-gtfs-")
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            if sum(info.file_size for info in zf.infolist()) > MAX_EXTRACT_BYTES:
                raise ValueError(f"the Metro-North feed unzips to over {MAX_EXTRACT_BYTES} bytes")
            zf.extractall(folder)
        table = compile_feed(folder, label=SOURCE)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    if not table["patterns"]:
        raise ValueError("the Metro-North feed had no trips")
    timetable.save(table, path)
    return table


_state = {"table": None, "network": None, "error": None, "failed": None}  # failed = (path, mtime) of a bad file
_lock = threading.Lock()


def _install(raw):
    network = raw.get("network") or {}
    stations, routes = set(network.get("stations", {})), set(network.get("names", {}))
    raw["patterns"] = [p for p in raw["patterns"] if p["route"] in routes and all(s in stations for s in p["stops"])]
    _state["table"], _state["network"] = timetable.Timetable(raw), network


def current(path=None):
    """The Metro-North Timetable, or None when data/mnr.json.gz hasn't been built yet."""
    with _lock:
        if _state["table"] is None:
            source = Path(path or BUNDLED_PATH)
            stamp = (str(source), source.stat().st_mtime) if source.exists() else None
            # A bad file is read (and logged) once, not on every request; a new file is tried again.
            if stamp and stamp != _state["failed"]:
                try:
                    _install(timetable._read(source))
                    _state["error"] = _state["failed"] = None
                except Exception as error:  # noqa: BLE001 - a bad file means no Metro-North, not a crash
                    _state["error"], _state["failed"] = str(error), stamp
                    log.warning("mnr: could not read %s: %s", source, error)
        return _state["table"]


def network():
    """{"stations", "lines", "names"} (empty until the data is built)."""
    current()
    return _state["network"] or {"stations": {}, "lines": {}, "names": {}}


def reset():
    """Forget the loaded data (tests)."""
    with _lock:
        _state.update(table=None, network=None, error=None, failed=None)


def status():
    """For /api/health/ (stage 2). Loads the data first, so it's never "not ready" just because nothing asked yet."""
    t = current()
    return {"ready": t is not None, "error": _state["error"], "built": t.built if t else None,
            "patterns": len(t.patterns) if t else 0, "stations": len((_state["network"] or {}).get("stations", {}))}
