"""The subway timetable: every scheduled train, squeezed small enough to keep in memory.

Trains that stop at the same stations with the same gaps between stops share a "pattern";
a pattern stores its stops, how many seconds after its first stop it reaches each one,
and the start times of all its trains per service (Weekday, Saturday, Sunday, holiday...).
The whole MTA subway timetable fits in a few MB this way.

Where it comes from: the MTA's official static GTFS (no key needed). `compile_gtfs` turns
the zip into data/timetable.json.gz. On Render that happens in the background shortly after
start-up (see `ensure_loaded`), so the timetable is never more than a restart old. Until it
is ready, the trip planner falls back to typical travel times and says so.
"""
import csv
import gzip
import io
import json
import logging
import os
import tempfile
import threading
import time
import urllib.request
import zipfile
from bisect import bisect_left
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from .mta import SUBWAY_ROUTES
from .httpfetch import MAX_ZIP_BYTES, read_capped
from .stations import catalog

log = logging.getLogger(__name__)

NEW_YORK = ZoneInfo("America/New_York")
SOURCES = [  # the supplemented feed includes the next week's planned service changes
    "https://rrgtfsfeeds.s3.amazonaws.com/gtfs_supplemented.zip",
    "https://rrgtfsfeeds.s3.amazonaws.com/gtfs_subway.zip",
]
BUNDLED_PATH = Path(__file__).with_name("data") / "timetable.json.gz"
RUNTIME_PATH = Path(os.environ.get("TIMETABLE_PATH", Path(tempfile.gettempdir()) / "nyc-transit-timetable.json.gz"))
DOWNLOAD_TIMEOUT_SECONDS = 60
MAX_AGE_SECONDS = 2 * 24 * 3600  # older than this: fetch a fresh copy in the background
OFFSET_ROUND_SECONDS = 30  # round stop times to 30 s so near-identical trains share a pattern
DAY_SECONDS = 24 * 3600
# GTFS stop times count from "noon minus 12 h" of the service day, not from midnight. The two
# are the same except on daylight-saving days, when noon minus 12 h is 23:00 the night before
# (March) or 01:00 (November). Counting from midnight put every time an hour out on those days.
GTFS_NOON_HOUR = 12
# A late-evening trip goes on into the next service day: most trains after midnight belong to it
# (BUG-39). A day's list therefore also has the next day's trains starting within this long.
NEXT_DAY_SECONDS = 6 * 3600
HALF_DAY_SECONDS = 12 * 3600
# Express variants run as their own route ids in GTFS; riders see the same bullet.
ROUTE_NAMES = {"6X": "6", "7X": "7", "FX": "F", "5X": "5", "SS": "SI", "S": "GS"}


# ---------- building it ----------


def _seconds(clock):
    h, m, s = (int(x) for x in clock.split(":"))
    return h * 3600 + m * 60 + s


def _csv(zf_or_dir, name):
    if isinstance(zf_or_dir, zipfile.ZipFile):
        return csv.DictReader(io.TextIOWrapper(zf_or_dir.open(name), encoding="utf-8-sig", newline=""))
    return csv.DictReader(open(Path(zf_or_dir) / name, newline="", encoding="utf-8-sig"))


def _has(zf_or_dir, name):
    if isinstance(zf_or_dir, zipfile.ZipFile):
        return name in zf_or_dir.namelist()
    return (Path(zf_or_dir) / name).exists()


def compile_gtfs(source, label=""):
    """GTFS (a ZipFile or an unzipped folder) -> the compact timetable dict."""
    stations = catalog()["stations"]
    by_gtfs = {g: s["id"] for s in stations for g in s["gtfs_stop_ids"]}
    known = set(SUBWAY_ROUTES)
    trips = {}
    for row in _csv(source, "trips.txt"):
        route = ROUTE_NAMES.get(row["route_id"], row["route_id"])
        if route in known:
            trips[row["trip_id"]] = (route, row["service_id"], row.get("trip_headsign", ""))

    services = {}
    if _has(source, "calendar.txt"):
        for row in _csv(source, "calendar.txt"):
            days = "".join(row[d] for d in ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"))
            services[row["service_id"]] = {"days": days, "start": row["start_date"], "end": row["end_date"], "add": [], "remove": []}
    if _has(source, "calendar_dates.txt"):
        for row in _csv(source, "calendar_dates.txt"):
            entry = services.setdefault(row["service_id"], {"days": "0000000", "start": "", "end": "", "add": [], "remove": []})
            entry["add" if row["exception_type"] == "1" else "remove"].append(row["date"])

    patterns = {}  # key -> {"route", "dir", "stops", "offsets", "headsign", "trips": {service: [starts]}}

    def finish(trip_id, rows):
        info = trips.get(trip_id)
        if info is None or len(rows) < 2:
            return
        route, service, sign = info
        rows.sort()
        stops, offsets = [], []
        start = rows[0][1]
        direction = rows[0][2][-1:] if rows[0][2][-1:] in ("N", "S") else ""
        for _, secs, stop_id in rows:
            sid = by_gtfs.get(stop_id.rstrip("NS"))
            if sid is None or (stops and stops[-1] == sid):
                continue
            stops.append(sid)
            offsets.append(round((secs - start) / OFFSET_ROUND_SECONDS) * OFFSET_ROUND_SECONDS)
        if len(stops) < 2:
            return
        start += offsets[0]
        offsets = [o - offsets[0] for o in offsets]
        key = (route, direction, tuple(stops), tuple(offsets))
        entry = patterns.get(key)
        if entry is None:
            entry = patterns[key] = {"route": route, "dir": direction, "stops": stops, "offsets": offsets,
                                     "headsign": sign, "trips": {}}
        entry["trips"].setdefault(service, []).append(start)

    current, rows = None, []
    for row in _csv(source, "stop_times.txt"):
        trip_id = row["trip_id"]
        if trip_id != current:
            if current is not None:
                finish(current, rows)
            current, rows = trip_id, []
        if trip_id in trips:
            clock = row["departure_time"] or row["arrival_time"]
            if clock:
                rows.append((int(row["stop_sequence"]), _seconds(clock), row["stop_id"]))
    if current is not None:
        finish(current, rows)

    for entry in patterns.values():
        for service in entry["trips"]:
            entry["trips"][service].sort()
    return {
        "built": datetime.now(NEW_YORK).isoformat(timespec="seconds"),
        "source": label,
        "services": services,
        "patterns": list(patterns.values()),
    }


def save(table, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Each call writes its own temporary file beside the target (two writers never share one: Codex on #224),
    # closes it, then swaps it in; a failed write leaves the old file and no half-written copy behind.
    fd, name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    tmp = Path(name)
    try:
        with os.fdopen(fd, "wb") as raw, gzip.open(raw, "wt", encoding="utf-8") as f:
            json.dump(table, f, separators=(",", ":"))
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def download_and_compile(path=RUNTIME_PATH):
    """Fetch the MTA's GTFS (first source that works), compile it and save it. Returns the table."""
    last_error = None
    for url in SOURCES:
        try:
            _set_phase(PHASE_DOWNLOADING)
            request = urllib.request.Request(url, headers={"User-Agent": "nyc-transit-class-project"})
            with urllib.request.urlopen(request, timeout=DOWNLOAD_TIMEOUT_SECONDS) as response:
                raw = read_capped(response, MAX_ZIP_BYTES)
            _set_phase(PHASE_COMPILING)
            with zipfile.ZipFile(io.BytesIO(raw)) as zf:
                table = compile_gtfs(zf, label=url)
            if table["patterns"]:
                _set_phase(PHASE_SAVING)
                save(table, path)
                return table
        except Exception as error:  # try the next source
            last_error = error
            log.warning("timetable: %s failed: %s", url, error)
    raise RuntimeError(f"No timetable source worked: {last_error}")


# ---------- using it ----------

_state = {"table": None, "loading": False, "error": None, "loaded_at": None, "loaded_path": None,
          "loaded_identity": None, "fresh_until": None, "unreadable": set(),
          "loading_since": None, "phase": None, "phase_since": None, "loader": None, "pid": None}
_lock = threading.Lock()


def _orphaned_load():
    """True when a background load is marked under way but no thread of this process is doing it (it began in
    gunicorn's parent before the fork, or the thread died): the cause of `loading: true` for good (BUG-53)."""
    loader = _state.get("loader")
    return bool(_state["loading"]) and loader is not None and (_state.get("pid") != os.getpid() or not loader.is_alive())

# CL-24 diagnostics: where a background build is, so health shows why `loading` stays true. In the child process
# these only change the child's own copy; the web process sees `child` until the child exits.
PHASE_WAITING_LOCK = "waiting_lock"  # another worker process holds the build lock
PHASE_CHILD = "child"  # the niced child process is downloading and compiling
PHASE_DOWNLOADING = "downloading"  # in-process build: fetching the GTFS zip
PHASE_COMPILING = "compiling"  # in-process build: compiling it
PHASE_SAVING = "saving"  # in-process build: writing the file
PHASE_READING = "reading"  # reading the finished file into memory


def _set_phase(phase):
    _state["phase"] = phase
    _state["phase_since"] = time.time() if phase else None


def _utc_iso(epoch):
    if epoch is None:
        return None
    return datetime.fromtimestamp(epoch, tz=timezone.utc).isoformat(timespec="seconds")


def _read(path):
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return json.load(f)


def _install(table):
    _state["table"] = Timetable(table)
    _state["loaded_at"] = time.time()


def _candidates():
    """[(path, identity)] of the timetable files on disk, best first: recent before old, newest first within each.

    Each file is sampled once here, so the order and the later checks talk about the same revision."""
    found = []
    for path in (Path(RUNTIME_PATH), Path(BUNDLED_PATH)):
        identity = _file_identity(path)
        if identity is not None:
            found.append((path, identity))
    return sorted(found, key=lambda item: (not _identity_recent(item[1]), -item[1][3]))


def _identity_recent(identity):
    """True if the revision with this `_file_identity` was written less than MAX_AGE_SECONDS ago."""
    return identity is not None and time.time() - identity[3] / 1e9 < MAX_AGE_SECONDS


def _recent(path):
    """Built less than MAX_AGE_SECONDS ago. The bundled file counts too: since D-009 it's compiled during
    each deploy (manage.py build_timetable), so after a wake it's as good as a fresh download."""
    return _identity_recent(_file_identity(Path(path)))


def _read_revision(path):
    """(table, identity) of the revision actually decoded.

    The file is sampled before and after reading. `save()` renames a new file over the old one, so a writer
    can swap the file at any moment; if the two samples differ (replaced or removed mid-read) we can't say
    which revision was decoded, and the read counts as failed."""
    before = _file_identity(path)
    if before is None:
        raise FileNotFoundError(path)
    table = _read(path)
    if _file_identity(path) != before:
        raise RuntimeError(f"{path} was replaced while it was read")
    return table, before


def _fresh_until_built(table):
    """When a just-built table stops being fresh, from its own `built` time (ISO, New York)."""
    try:
        built = datetime.fromisoformat(table["built"]).timestamp()
    except (KeyError, TypeError, ValueError):
        built = time.time()  # built by this process just now
    return built + MAX_AGE_SECONDS


def _load_from_disk(only_recent):
    """Install the best readable file that isn't the revision in use. True if one was installed.

    With a table already loaded (`only_recent`), only a recent revision can replace it, so a stale
    fallback stays in use rather than being decoded again on every request. A file that doesn't decode
    is remembered by identity and skipped until it changes; whatever table was in use stays in use."""
    unreadable = _state["unreadable"]
    for path, identity in _candidates():
        if identity == _state["loaded_identity"] or identity in unreadable:
            continue
        if only_recent and not _identity_recent(identity):
            continue
        try:
            table, identity = _read_revision(path)
            _install(table)  # a file that decodes but isn't a usable table (missing keys) fails here, not later
        except Exception as error:  # a half-written, corrupt, swapped or malformed file: try the next one
            log.warning("timetable: could not read %s: %s", path, error)
            if len(unreadable) > 16:
                unreadable.clear()
            unreadable.add(identity)
            continue
        _state["loaded_path"] = path
        _state["loaded_identity"] = identity
        _state["fresh_until"] = identity[3] / 1e9 + MAX_AGE_SECONDS
        return True
    return False


def _loaded_is_fresh():
    return _state["table"] is not None and time.time() < (_state["fresh_until"] or 0)


def ensure_loaded(background=True):
    """Load the timetable from disk if there is one; fetch a fresh one in the background if it's old or missing.

    Freshness belongs to the revision actually decoded (its file time when read, or its `built` time when
    built here), never to whatever file sits at that path now: another writer can replace it (review of #23).
    When the table in use goes stale, a newer recent file on disk is picked up before any download."""
    with _lock:
        if _orphaned_load():
            log.warning("timetable: a load was marked under way with no thread doing it; starting it again")
            _state["loading"] = False
            _state["loading_since"] = None
        if _state["table"] is None:
            _state["loaded_identity"] = None
            _state["fresh_until"] = None
            _load_from_disk(only_recent=False)
        elif not _loaded_is_fresh():
            _load_from_disk(only_recent=True)
        fresh = _loaded_is_fresh()
        if fresh or _state["loading"] or not downloads_allowed():
            return _state["table"]
        _state["loading"] = True
        _state["loading_since"] = time.time()
        _set_phase(None)

    def work():
        try:
            table = _with_file_lock(build_lowered)
            with _lock:
                _install(table)
                # Bound to this table's own build time, not to the runtime file's time now: a waiter may have
                # read an older file left by a builder that failed, and that must not count as fresh.
                _state["loaded_path"] = RUNTIME_PATH
                _state["loaded_identity"] = None
                _state["fresh_until"] = _fresh_until_built(table)
            _state["error"] = None
        except Exception as error:
            _state["error"] = str(error)
        finally:
            _state["loading"] = False
            _state["loading_since"] = None
            _set_phase(None)

    if background:
        with _lock:
            _state["loader"] = threading.Thread(target=work, name="timetable", daemon=True)
            _state["pid"] = os.getpid()
        _state["loader"].start()
    else:
        work()
    return _state["table"]


CHILD_NICE = 10  # the build runs at lower CPU priority than the web server
CHILD_TIMEOUT_SECONDS = 15 * 60
_CHILD_CODE = (
    "import os, django; os.nice({nice}); os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'nyctransit.settings'); "
    "django.setup(); from myapp import timetable; timetable.download_and_compile()"
)


def _file_identity(path):
    """The file's inode, size and time in ns, or None when there's no file. A rename over it changes the inode."""
    try:
        info = path.stat()
    except OSError:
        return None
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)


def build_lowered():
    """Download and compile the timetable in a child process at lower CPU priority, then read its file.

    Render's free instance has a tenth of a CPU. Compiling in a thread of the web process competes
    with requests for that CPU and for Python's GIL, so the health check could time out and Render
    restarted the server mid-build. A niced child leaves the web process first in line, and its
    memory is given back when it exits. TIMETABLE_BUILD_PROCESS=0 builds in-process as before;
    so does any failure to start the child.
    """
    if os.environ.get("TIMETABLE_BUILD_PROCESS", "1") == "0":
        return download_and_compile()
    import subprocess
    import sys

    root = Path(__file__).resolve().parent.parent
    before = _file_identity(RUNTIME_PATH)
    _set_phase(PHASE_CHILD)
    try:
        done = subprocess.run([sys.executable, "-c", _CHILD_CODE.format(nice=CHILD_NICE)], cwd=root,
                              timeout=CHILD_TIMEOUT_SECONDS, capture_output=True, text=True)
    except subprocess.TimeoutExpired:
        # CL-24: never start the whole build again in the web process after a timeout. On Render's tenth of a CPU
        # the child can save the table right at the limit; production then rebuilt in-process for over an hour
        # with health saying `loading: true`. `save()` writes a new file and renames it over the old one, so a file
        # that isn't the one there before the child started is whole and is this build's. CL-24b: compare the
        # file itself, not its time with the clock: the kernel's coarse file time can trail time.time() (seen in CI),
        # and any slack for that would accept an older table saved just before the build.
        after = _file_identity(RUNTIME_PATH)
        if after is not None and after != before:
            log.warning("timetable: child build passed %s s after saving the table; using that table", CHILD_TIMEOUT_SECONDS)
            _set_phase(PHASE_READING)
            return _read(RUNTIME_PATH)
        raise RuntimeError(f"timetable build timed out after {CHILD_TIMEOUT_SECONDS} s") from None
    except (OSError, subprocess.SubprocessError) as error:
        log.warning("timetable: child build didn't run (%s); building in-process", error)
        return download_and_compile()
    if done.returncode != 0:
        raise RuntimeError(f"timetable build failed: {(done.stderr or '').strip().splitlines()[-1:] or done.returncode}")
    _set_phase(PHASE_READING)
    return _read(RUNTIME_PATH)


def downloads_allowed():
    """No downloads in tests or when TIMETABLE_DOWNLOAD=0."""
    import sys

    return os.environ.get("TIMETABLE_DOWNLOAD", "1") != "0" and "test" not in sys.argv[1:2]


def _with_file_lock(build):
    """Several worker processes share one download: whoever gets the lock builds, the rest read its file."""
    lock_path = Path(str(RUNTIME_PATH) + ".lock")
    try:
        fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        if time.time() - lock_path.stat().st_mtime > 10 * 60:  # a crashed builder
            lock_path.unlink(missing_ok=True)
            return _with_file_lock(build)
        _set_phase(PHASE_WAITING_LOCK)
        for _ in range(180):  # wait for the other process
            time.sleep(1)
            if not lock_path.exists() and RUNTIME_PATH.exists():
                _set_phase(PHASE_READING)
                return _read(RUNTIME_PATH)
        raise RuntimeError("timed out waiting for another process to build the timetable")
    try:
        os.close(fd)
        return build()
    finally:
        lock_path.unlink(missing_ok=True)


def current():
    """The loaded Timetable, or None (and start loading it)."""
    return ensure_loaded()


def status():
    table = _state["table"]
    return {
        "ready": table is not None,
        "built": table.built if table else None,
        "loading": _state["loading"],
        "loading_since": _utc_iso(_state["loading_since"]) if _state["loading"] else None,
        "phase": _state["phase"] if _state["loading"] else None,
        "phase_since": _utc_iso(_state["phase_since"]) if _state["loading"] else None,
        "error": _state["error"],
        "patterns": len(table.patterns) if table else 0,
    }


def _active_services(services, day):
    """Service ids running on `day` (a date)."""
    stamp = day.strftime("%Y%m%d")
    weekday = day.weekday()
    active = set()
    for sid, s in services.items():
        if stamp in s["remove"]:
            continue
        if stamp in s["add"] or (s["days"][weekday] == "1" and (not s["start"] or s["start"] <= stamp <= s["end"])):
            active.add(sid)
    return active


class Timetable:
    def __init__(self, table):
        self.built = table["built"]
        self.source = table.get("source", "")
        self.services = table["services"]
        self.patterns = table["patterns"]
        self.by_route = {}
        for i, p in enumerate(self.patterns):
            p["index"] = {sid: j for j, sid in enumerate(p["stops"])}
            self.by_route.setdefault((p["route"], p["dir"]), []).append(i)
        self._days = {}
        self._trip_starts = None

    def trip_starts(self):
        """{GTFS trip id: (pattern index, start seconds on its service day's clock, service id)}, for tables built
        with trip ids (railroads, lirr.compile_feed); {} for older files and the subway table."""
        if self._trip_starts is None:
            found = {}
            for i, p in enumerate(self.patterns):
                for service, ids in (p.get("ids") or {}).items():
                    for trip_id, start in zip(ids, p["trips"].get(service, ())):
                        found[trip_id] = (i, start, service)
            self._trip_starts = found
        return self._trip_starts

    def runs(self, service, day):
        """True if `service` runs on `day` (a date)."""
        return service in _active_services(self.services, day)

    def covers(self, day):
        """True if the timetable has any service on that date (it might be out of date otherwise)."""
        return bool(_active_services(self.services, day))

    def starts_for(self, day):
        """[sorted start seconds since `day`'s midnight, per pattern], counting trains still out from
        the night before and the first NEXT_DAY_SECONDS of the next day (as times past 24:00)."""
        key = day.isoformat()
        cached = self._days.get(key)
        if cached is not None:
            return cached
        today = _active_services(self.services, day)
        yesterday = _active_services(self.services, day - timedelta(days=1))
        tomorrow = _active_services(self.services, day + timedelta(days=1))
        ahead = day_length_before(day + timedelta(days=1))
        shift = day_length_before(day)  # 23 h or 25 h on a daylight-saving day
        result = []
        for p in self.patterns:
            starts = [s for sid in today for s in p["trips"].get(sid, ())]
            starts += [s - shift for sid in yesterday for s in p["trips"].get(sid, ()) if s + p["offsets"][-1] >= shift]
            starts += [s + ahead for sid in tomorrow for s in p["trips"].get(sid, ()) if s < NEXT_DAY_SECONDS]
            starts.sort()
            result.append(starts)
        if len(self._days) > 4:
            self._days.clear()
        self._days[key] = result
        return result


def service_day(moment):
    """(date, GTFS seconds into that service day) for a datetime, in New York time.

    The seconds count real time from `midnight_epoch(date)`, so `midnight_epoch(date) + seconds`
    is always `moment` again, daylight-saving days included. The early hours of a November
    change day (before 01:00, when the count starts) belong to the day before, as > 24 h times."""
    local = moment.astimezone(NEW_YORK)
    day = local.date()
    seconds = int(moment.timestamp()) - midnight_epoch(day)
    if seconds < 0:
        day -= timedelta(days=1)
        seconds = int(moment.timestamp()) - midnight_epoch(day)
    return day, seconds


def midnight_epoch(day):
    """Epoch of `day`'s GTFS time 00:00:00: noon minus 12 h, which is midnight except on the two
    daylight-saving days (23:00 the evening before in March, 01:00 in November)."""
    noon = datetime(day.year, day.month, day.day, GTFS_NOON_HOUR, tzinfo=NEW_YORK)
    return int(noon.timestamp()) - HALF_DAY_SECONDS


def day_length_before(day):
    """Seconds from the previous service day's 00:00:00 to `day`'s: 24 h, or 23 h / 25 h when the
    clocks change. Last night's trains are shifted by this to sit on `day`'s clock."""
    return midnight_epoch(day) - midnight_epoch(day - timedelta(days=1))


def next_departure(starts, offset, earliest):
    """Index of the first train in `starts` reaching a stop `offset` s in at or after `earliest`."""
    return bisect_left(starts, earliest - offset)
