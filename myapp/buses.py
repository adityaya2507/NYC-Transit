"""MTA buses for the trip planner: every route in the five boroughs, from the MTA's free static
GTFS feeds (no key). Live bus positions (MTA Bus Time) need a key and aren't used yet, so bus
legs are always "scheduled".

Building (GitHub Actions, see .github/workflows/bus-data.yml -> `manage.py build_bus_data`):
the feeds are ~100 MB of zips, far too much for Render's 0.1 CPU, so they're compiled once into
data/bus.json.gz. Bus schedules give every trip its own running times, so trips on the same
stops are grouped by the hour they start, each group gets its typical (median) running time,
and neighbouring hours with nearly the same times share one group. Times are then within a
minute or two of the printed schedule, which is about how exactly buses keep to it anyway.

Using it: loaded on the first trip that needs it (not at start-up), then the planner asks for
just the bus lines that stop near the trip's start or end, so each search stays small.
"""
import base64
import csv
import gzip
import sys
from array import array
import io
import json
import logging
import math
import os
import tempfile
import threading
import time
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from . import timetable

log = logging.getLogger(__name__)

BUNDLED_PATH = Path(__file__).with_name("data") / "bus.json.gz"
FEEDS = {  # borough feeds + MTA Bus Company; first URL that works wins
    "bx": ["https://rrgtfsfeeds.s3.amazonaws.com/gtfs_bx.zip", "http://web.mta.info/developers/data/nyct/bus/google_transit_bronx.zip"],
    "b": ["https://rrgtfsfeeds.s3.amazonaws.com/gtfs_b.zip", "http://web.mta.info/developers/data/nyct/bus/google_transit_brooklyn.zip"],
    "m": ["https://rrgtfsfeeds.s3.amazonaws.com/gtfs_m.zip", "http://web.mta.info/developers/data/nyct/bus/google_transit_manhattan.zip"],
    "q": ["https://rrgtfsfeeds.s3.amazonaws.com/gtfs_q.zip", "http://web.mta.info/developers/data/nyct/bus/google_transit_queens.zip"],
    "si": ["https://rrgtfsfeeds.s3.amazonaws.com/gtfs_si.zip", "http://web.mta.info/developers/data/nyct/bus/google_transit_staten_island.zip"],
    "busco": ["https://rrgtfsfeeds.s3.amazonaws.com/gtfs_busco.zip", "http://web.mta.info/developers/data/busco/google_transit.zip"],
}
ROUND_SECONDS = 30
# GTFS pickup_type / drop_off_type: 1 = none at this stop (express buses pick up only in the outer
# boroughs, drop off only in Manhattan, and pass highway timing points such as the NJ Turnpike with neither;
# 2 and 3, by arrangement, still count as a stop). Review of #50.
NO_SERVICE_FLAG = "1"
MERGE_SECONDS = 90  # neighbouring hours whose running times differ by less than this share a group
NODE_PREFIX = "bus:"
BUS_BLUE = "#0039A6"

# Planning
NEAR_END_METRES = 650  # bus stops this close to a trip's start or end are worth a look
NEAR_END_STOPS = 12
TO_SUBWAY_METRES = 400  # a bus stop this close to a subway station is a transfer
BUS_TO_BUS_METRES = 200  # and to another bus stop
WALK_M_PER_MIN = 80
GRID = 0.005  # ~500 m cells for finding stops near a point

# Keeping the schedule current (CL-02)
NEW_YORK = ZoneInfo("America/New_York")
STAND_IN_WEEKS = 4  # outside the schedule, look at this many same weekdays it covers and take the usual one
FULL_DAY_SHARE = 0.5  # a stand-in day runs at least this share of the busiest candidate's trips
USUAL_DAY_SHARE = 0.95  # ... and, if any ordinary day does, this share of the busiest ordinary one (A2-02)
EXPIRY_WARNING_DAYS = 21  # health says "expiring" this many days before the last day the schedule covers


# ---------- building (GitHub Actions) ----------

def _seconds(clock):
    h, m, s = (int(x) for x in clock.split(":"))
    return h * 3600 + m * 60 + s


def _csv(zf, name):
    return csv.DictReader(io.TextIOWrapper(zf.open(name), encoding="utf-8-sig", newline=""))


def _title(name):
    words = []
    for w in name.replace("/", " / ").split():
        if w == "/":
            words.append("/")
        elif w.isupper() and len(w) > 2 and not w[:1].isdigit():
            words.append(w.capitalize())
        elif w.isupper() and w in ("AV", "ST", "RD", "PL", "LN", "DR", "BL", "PK", "SQ", "CT"):
            words.append(w.capitalize())
        else:
            words.append(w.lower() if w[:1].isdigit() else w)
    return " ".join(words).replace(" / ", "/")


def _median(values):
    values = sorted(values)
    return values[len(values) // 2]


def compile_feeds(feeds):
    """feeds: {key: ZipFile} -> the compact bus table (dict)."""
    stops, routes, services = {}, {}, {}
    groups = defaultdict(list)  # (route, dir, stops) -> [(service, start, offsets)]
    signs = defaultdict(Counter)
    for key, zf in feeds.items():
        route_names = {}
        for row in _csv(zf, "routes.txt"):
            name = (row.get("route_short_name") or row["route_id"]).strip()
            route_names[row["route_id"]] = name
            color = row.get("route_color") or ""
            routes.setdefault(name, {"color": f"#{color}" if color else BUS_BLUE, "name": row.get("route_long_name", "")})
        trips = {}
        for row in _csv(zf, "trips.txt"):
            trips[row["trip_id"]] = (route_names.get(row["route_id"], row["route_id"]), row.get("direction_id", "0"),
                                     f"{key}:{row['service_id']}", row.get("trip_headsign", ""))
        for row in _csv(zf, "stops.txt"):
            stops.setdefault(row["stop_id"], [_title(row["stop_name"]), round(float(row["stop_lat"]), 6), round(float(row["stop_lon"]), 6)])
        names = zf.namelist()
        if "calendar.txt" in names:
            for row in _csv(zf, "calendar.txt"):
                days = "".join(row[d] for d in ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"))
                services[f"{key}:{row['service_id']}"] = {"days": days, "start": row["start_date"], "end": row["end_date"], "add": [], "remove": []}
        if "calendar_dates.txt" in names:
            for row in _csv(zf, "calendar_dates.txt"):
                entry = services.setdefault(f"{key}:{row['service_id']}", {"days": "0000000", "start": "", "end": "", "add": [], "remove": []})
                entry["add" if row["exception_type"] == "1" else "remove"].append(row["date"])

        def finish(trip_id, rows):
            info = trips.get(trip_id)
            if info is None or len(rows) < 2:
                return
            route, direction, service, sign = info
            rows.sort()
            seq = [stop for _, _, stop, _, _ in rows]
            no_pickup = tuple(i for i, row in enumerate(rows) if row[3] == NO_SERVICE_FLAG)
            no_dropoff = tuple(i for i, row in enumerate(rows) if row[4] == NO_SERVICE_FLAG)
            start = rows[0][1]
            offsets = [round((t - start) / ROUND_SECONDS) * ROUND_SECONDS for _, t, _, _, _ in rows]
            for i in range(1, len(offsets)):  # never earlier than the stop before
                offsets[i] = max(offsets[i], offsets[i - 1])
            gkey = (route, direction, tuple(seq), no_pickup, no_dropoff)
            groups[gkey].append((service, start, offsets))
            signs[gkey][sign] += 1

        current, rows, done, leftovers = None, [], set(), defaultdict(list)
        for row in _csv(zf, "stop_times.txt"):
            trip_id = row["trip_id"]
            if trip_id != current:
                if current is not None:
                    if current in done:
                        leftovers[current].extend(rows)
                    else:
                        finish(current, rows)
                        done.add(current)
                current, rows = trip_id, []
            clock = row.get("departure_time") or row.get("arrival_time")
            if clock and trip_id in trips:
                rows.append((int(row["stop_sequence"]), _seconds(clock), row["stop_id"],
                             (row.get("pickup_type") or "0").strip(), (row.get("drop_off_type") or "0").strip()))
        if current is not None:
            finish(current, rows)
        if leftovers:
            log.warning("bus %s: %d trips weren't contiguous in stop_times", key, len(leftovers))
        log.info("bus %s: %d trips, %d groups so far", key, len(trips), len(groups))

    patterns = []
    for gkey, trips in groups.items():
        route, direction, seq, no_pickup, no_dropoff = gkey
        trips.sort(key=lambda x: x[1])
        by_hour = defaultdict(list)
        for trip in trips:
            by_hour[trip[1] // 3600].append(trip)
        runs = []  # [(profile, [trips])]
        for hour in sorted(by_hour):
            bucket = by_hour[hour]
            profile = [_median([t[2][i] for t in bucket]) for i in range(len(seq))]
            if runs and max(abs(a - b) for a, b in zip(runs[-1][0], profile)) <= MERGE_SECONDS:
                runs[-1][1].extend(bucket)
                merged = runs[-1][1]
                runs[-1] = ([_median([t[2][i] for t in merged]) for i in range(len(seq))], merged)
            else:
                runs.append((profile, list(bucket)))
        # the most common headsign; a tie goes to the first alphabetically, so the same feed always builds the
        # same file whatever order its rows come in (A2-08, batch B A2-4)
        headsign = min(signs[gkey].items(), key=lambda kv: (-kv[1], kv[0]))[0]
        for profile, members in runs:
            for i in range(1, len(profile)):
                profile[i] = max(profile[i], profile[i - 1])
            starts = defaultdict(list)
            for service, start, _ in members:
                starts[service].append(start)
            patterns.append({"route": route, "dir": direction, "stops": list(seq), "offsets": profile, "headsign": headsign,
                             "trips": {s: sorted(v) for s, v in starts.items()},
                             "no_pickup": list(no_pickup), "no_dropoff": list(no_dropoff)})
    used = sorted({sid for p in patterns for sid in p["stops"]})
    index = {sid: i for i, sid in enumerate(used)}
    return {
        "built": datetime.now().isoformat(timespec="seconds"),
        "format": 2,  # numbers packed as base64 int32 arrays: ~8x less memory once loaded
        "sources": sorted(feeds),
        "services": services,
        "stop_ids": used,
        "stops": {sid: stops[sid] for sid in used},
        "routes": routes,
        "patterns": [{"route": p["route"], "dir": p["dir"], "headsign": p["headsign"],
                      "stops": _pack([index[x] for x in p["stops"]]), "offsets": _pack(p["offsets"]),
                      "trips": {svc: _pack(v) for svc, v in p["trips"].items()},
                      # positions in "stops" where the bus doesn't pick up / let off (left out when none)
                      **({"no_pickup": _pack(p["no_pickup"])} if p["no_pickup"] else {}),
                      **({"no_dropoff": _pack(p["no_dropoff"])} if p["no_dropoff"] else {})} for p in patterns],
    }


def _pack(numbers):
    return base64.b64encode(array("i", numbers).tobytes()).decode("ascii")


def _unpack(text):
    out = array("i")
    out.frombytes(base64.b64decode(text))
    return out


def save(table, path=BUNDLED_PATH):
    """Write the table to a temporary file beside `path` and swap it in only once it's complete, so a failed
    write (disk full, an error mid-dump) leaves the last good schedule as it was (Codex on #224)."""
    path = Path(path)
    # A temporary file of this call's own (two writers at once never share one, Codex on #224), in the same
    # folder so the final replace is atomic; closed before it replaces the target.
    fd, name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    tmp = Path(name)
    try:
        with os.fdopen(fd, "wb") as raw, gzip.open(raw, "wt", encoding="utf-8", compresslevel=9) as f:
            json.dump(table, f, separators=(",", ":"))
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


# ---------- using it ----------

import re  # noqa: E402

EXPRESS = re.compile(r"^(BM|BxM|BXM|QM|SIM|X)\d", re.I)  # premium-fare express buses


def is_express(route):
    """Express buses (BM, BxM, QM, SIM, X): a premium fare ($7.25, or a step-up after a local ride; fares.py)."""
    return bool(EXPRESS.match(route or ""))


def node(stop_id):
    return f"{NODE_PREFIX}{stop_id}"


def is_node(sid):
    return isinstance(sid, str) and sid.startswith(NODE_PREFIX)


def _metres(a, b):
    k = math.pi / 180
    return 6371000 * math.hypot((b[0] - a[0]) * k, (b[1] - a[1]) * k * math.cos(a[0] * k))


def _feed(service_id):
    """The feed a service id comes from: "si" for "si:YU_..." ("" when it has no prefix)."""
    return service_id.split(":", 1)[0] if ":" in service_id else ""


def _active(services, day):
    stamp = day.strftime("%Y%m%d")
    weekday = day.weekday()
    out = set()
    for sid, s in services.items():
        if stamp in s["remove"]:
            continue
        if stamp in s["add"] or (s["days"][weekday] == "1" and (not s["start"] or s["start"] <= stamp <= s["end"])):
            out.add(sid)
    return out


class Pattern:
    """One bus stop pattern; numbers in compact arrays (there are ~9,000 of these)."""
    __slots__ = ("route", "dir", "headsign", "stop_index", "offsets", "trips", "stops", "no_pickup", "no_dropoff")

    def __init__(self, raw, stop_ids):
        intern = sys.intern
        self.route, self.dir, self.headsign = intern(raw["route"]), intern(raw["dir"]), intern(raw["headsign"])
        if isinstance(raw["offsets"], str):  # format 2: packed
            self.stop_index = _unpack(raw["stops"])
            self.offsets = _unpack(raw["offsets"])
            self.trips = {intern(svc): _unpack(v) for svc, v in raw["trips"].items()}
        else:  # format 1: plain lists of stop ids
            lookup = {sid: i for i, sid in enumerate(stop_ids)}
            self.stop_index = array("i", [lookup[x] for x in raw["stops"]])
            self.offsets = array("i", raw["offsets"])
            self.trips = {intern(svc): array("i", v) for svc, v in raw["trips"].items()}
        self.stops = _StopIds(self.stop_index, stop_ids)
        # Positions where the bus doesn't pick up / let off (GTFS pickup_type / drop_off_type 1); older files
        # have neither key, and then every stop counts as both, as before.
        self.no_pickup = frozenset(_unpack(raw["no_pickup"])) if raw.get("no_pickup") else frozenset()
        self.no_dropoff = frozenset(_unpack(raw["no_dropoff"])) if raw.get("no_dropoff") else frozenset()

    def __getitem__(self, key):  # p["route"], p["stops"]... like the plain dicts used to be
        return getattr(self, key)


class _StopIds:
    """p.stops as stop ids, without keeping a list of strings per pattern."""
    __slots__ = ("index", "ids")

    def __init__(self, index, ids):
        self.index, self.ids = index, ids

    def __len__(self):
        return len(self.index)

    def __getitem__(self, i):
        if isinstance(i, slice):
            return [self.ids[x] for x in self.index[i]]
        return self.ids[self.index[i]]

    def __iter__(self):
        return (self.ids[x] for x in self.index)


class Buses:
    def __init__(self, table):
        self.built = table.get("built")
        self.services = table["services"]
        self.stops = {sys.intern(k): tuple(v) for k, v in table["stops"].items()}  # id -> (name, lat, lon)
        self.stop_ids = [sys.intern(x) for x in (table.get("stop_ids") or sorted({x for p in table["patterns"] for x in p["stops"]}))]
        self.routes = table["routes"]
        self.patterns = [Pattern(raw, self.stop_ids) for raw in table["patterns"]]
        table["patterns"] = None  # let the raw JSON go
        at_stop = defaultdict(list)  # stop -> [pattern index]
        self.grid = defaultdict(list)
        for i, p in enumerate(self.patterns):
            for x in set(p.stop_index):
                at_stop[self.stop_ids[x]].append(i)
        self.at_stop = {sid: array("i", v) for sid, v in at_stop.items()}
        for sid, (_, lat, lon) in self.stops.items():
            self.grid[(int(lat / GRID), int(lon / GRID))].append(sid)
        starts = [s["start"] for s in self.services.values() if s["start"]]
        ends = [s["end"] for s in self.services.values() if s["end"]]
        self.first = min(starts) if starts else None
        self.last = max(ends) if ends else None
        self._days = {}
        self._stand_ins = {}  # (feed or None for the whole schedule, nearest covered weekday, step) -> the stand-in day to use

    # where
    def near(self, point, metres, limit=None):
        lat, lon = point
        cells = int(metres / 500) + 1
        ci, cj = int(lat / GRID), int(lon / GRID)
        found = []
        for di in range(-cells, cells + 1):
            for dj in range(-cells, cells + 1):
                for sid in self.grid.get((ci + di, cj + dj), ()):
                    s = self.stops[sid]
                    d = _metres(point, (s[1], s[2]))
                    if d <= metres:
                        found.append((d, sid))
        found.sort()
        return found[:limit] if limit else found

    def place(self, stop_id):
        name, lat, lon = self.stops[stop_id]
        return {"id": None, "name": name, "lat": lat, "lon": lon, "bus_stop": stop_id}

    # when
    def _feeds(self):
        """{feed: (its services, first YYYYMMDD, last YYYYMMDD)}. Service ids are "<feed>:<id>" (one MTA
        feed per borough, plus MTA Bus Co.); the feeds don't start and end on the same day."""
        feeds = getattr(self, "_feed_cache", None)
        if feeds is None:
            grouped = defaultdict(dict)
            for sid, s in self.services.items():
                grouped[_feed(sid)][sid] = s
            feeds = {}
            for name, services in grouped.items():
                starts = [s["start"] for s in services.values() if s["start"]]
                ends = [s["end"] for s in services.values() if s["end"]]
                feeds[name] = (services, min(starts) if starts else None, max(ends) if ends else None)
            self._feed_cache = feeds
        return feeds

    def _trips_on(self, services, day):
        """How many trips the given services run on `day` (each service counts once without patterns)."""
        counts = getattr(self, "_service_trips", None)
        if counts is None:
            counts = defaultdict(int)
            for p in getattr(self, "patterns", None) or ():
                for sid, starts in p.trips.items():
                    counts[sid] += len(starts)
            self._service_trips = counts
        active = _active(services, day)
        return sum(counts.get(sid, 0) for sid in active) if counts else len(active)

    def _feed_day(self, name, day):
        """(the day whose service feed `name` uses for `day`, whether that's `day` itself)."""
        services, first, last = self._feeds()[name]
        if not first:
            return day, True
        first, last = (datetime.strptime(x, "%Y%m%d").date() for x in (first, last))
        if _active(services, day):
            if day == first and self._stub_first_day(name, services, first, last):
                # A2-24: a first day carrying a handful of trips (the old feed ran the rest) isn't covered
                return self._usual_weekday(first + timedelta(weeks=1), timedelta(weeks=1), first, last, name), False
            return day, True
        if day < first:
            nearest, step = first + timedelta(days=(day.weekday() - first.weekday()) % 7), timedelta(weeks=1)
        elif day > last:
            nearest, step = last - timedelta(days=(last.weekday() - day.weekday()) % 7), timedelta(weeks=-1)
        else:
            return day, False  # inside the dates but nothing runs (a gap in the feed): keep the day
        return self._usual_weekday(nearest, step, first, last, name), False

    def _stub_first_day(self, name, services, first, last):
        """Whether feed `name`'s first day runs under FULL_DAY_SHARE of the trips of the same weekday a
        week later (A2-24: the MTA's feed to 27 Mar 2027 has 14 trips on its first day, 2 Jan)."""
        key = (name, "stub", first)
        if key not in self._stand_ins:
            week_on = first + timedelta(weeks=1)
            self._stand_ins[key] = week_on <= last and \
                self._trips_on(services, first) < FULL_DAY_SHARE * self._trips_on(services, week_on)
        return self._stand_ins[key]

    def reference_day(self, day):
        """The day whose service to use, and whether it is `day` itself for every feed. When a feed
        doesn't reach `day`, its nearest usual day of the same weekday stands in (see services_on); the
        day returned is the whole schedule's stand-in, for display."""
        exact = all(self._feed_day(name, day)[1] for name in self._feeds())
        if exact or not self.first:
            return day, exact
        first, last = (datetime.strptime(x, "%Y%m%d").date() for x in (self.first, self.last))
        if day < first:
            return self._usual_weekday(first + timedelta(days=(day.weekday() - first.weekday()) % 7), timedelta(weeks=1), first, last), False
        if day > last:
            return self._usual_weekday(last - timedelta(days=(last.weekday() - day.weekday()) % 7), timedelta(weeks=-1), first, last), False
        return day, False  # inside the dates, but a feed doesn't reach this day (or has a gap)

    def services_on(self, day):
        """The service ids to run on `day`: each feed's own, or its stand-in day's when it doesn't reach `day`
        (BUG-58: Staten Island's feed starts four days after the others)."""
        out = set()
        for name, (services, _, _) in self._feeds().items():
            out |= _active(services, self._feed_day(name, day)[0])
        return out

    def _usual_weekday(self, nearest, step, first, last, feed=None):
        """The nearest of the next STAND_IN_WEEKS same weekdays (from `nearest`, going by `step`) that is
        an ordinary, full day. Ordinary: the feed adds no special service to it. The MTA marks holidays and
        recess weeks by adding services in calendar_dates (New Year's Day runs a Sunday schedule), so they
        never stand in for an ordinary Friday. Full: at least FULL_DAY_SHARE of the busiest candidate's
        trips (a feed's first day can carry a handful, the old feed having run the rest). Usual: at least
        USUAL_DAY_SHARE of the busiest ordinary candidate, because a feed can also mark a recess week only by
        giving it its own reduced service in calendar.txt, with nothing added in calendar_dates (A2-02: the
        MTA's 28-30 Dec 2026 run ~12% fewer trips and mustn't stand in for the Mondays to Wednesdays after
        2 Jan). If no candidate is ordinary and full, the nearest full one; failing that, the nearest."""
        services = self.services if feed is None else self._feeds()[feed][0]
        key = (feed, nearest, step)
        if key not in self._stand_ins:
            candidates, day = [], nearest
            for _ in range(STAND_IN_WEEKS):
                if not first <= day <= last:
                    break
                stamp = day.strftime("%Y%m%d")
                candidates.append((day, not any(stamp in s["add"] for s in services.values()), self._trips_on(services, day)))
                day += step
            busiest = max((n for _, _, n in candidates), default=0)
            full = [c for c in candidates if c[2] >= FULL_DAY_SHARE * busiest]
            usual = max((n for _, ordinary, n in full if ordinary), default=0)
            chosen = next((d for d, ordinary, n in full if ordinary and n >= USUAL_DAY_SHARE * usual),
                          full[0][0] if full else nearest)
            self._stand_ins[key] = chosen
        return self._stand_ins[key]

    def starts(self, pattern_index, day):
        """Sorted trip starts for one pattern on a service day, with last night's late trips and the next
        day's first NEXT_DAY_SECONDS (as times past 24:00), like Timetable.starts_for."""
        key = day.isoformat()
        if key not in self._days:
            if len(self._days) > 3:
                self._days.clear()
            self._days[key] = (self.services_on(day), self.services_on(day - timedelta(days=1)),
                               self.services_on(day + timedelta(days=1)), {})
        today, yesterday, tomorrow, cache = self._days[key]
        if pattern_index not in cache:
            p = self.patterns[pattern_index]
            run = p.offsets[-1]
            out = [s for sid in today for s in p.trips.get(sid, ())]
            back, ahead = timetable.day_length_before(day), timetable.day_length_before(day + timedelta(days=1))
            out += [s - back for sid in yesterday for s in p.trips.get(sid, ()) if s + run >= back]
            out += [s + ahead for sid in tomorrow for s in p.trips.get(sid, ()) if s < timetable.NEXT_DAY_SECONDS]
            out.sort()
            cache[pattern_index] = out
        return cache[pattern_index]

    def side(self, pattern, i):
        """Which way the bus is heading at stop i: 'north', 'east', ... (US buses stop at the right curb,
        so that's the side of the street you wait on: the northbound side, and so on)."""
        stops = pattern["stops"]
        a = self.stops[stops[i]]
        b = self.stops[stops[min(i + 1, len(stops) - 1)]] if i + 1 < len(stops) else self.stops[stops[i]]
        if a is b and i > 0:
            a, b = self.stops[stops[i - 1]], a
        dlat, dlon = b[1] - a[1], (b[2] - a[2]) * math.cos(math.radians(a[1]))
        if abs(dlat) < 1e-9 and abs(dlon) < 1e-9:
            return ""
        angle = (math.degrees(math.atan2(dlon, dlat)) + 360) % 360
        return ["north", "east", "south", "west"][int(((angle + 45) % 360) // 90)]


_state = {"buses": None, "loading": False, "error": None, "loader": None, "pid": None, "failed_at": None,
          "loading_since": None, "stuck_restarts": 0}
LOAD_RETRY_SECONDS = 60  # after a failed load (a read error, say), try again on the next use this much later
LOAD_STUCK_SECONDS = 600  # a load still running after this long counts as failed (production sat at loading for 38 min)
START_FAILED_ERROR = "could not start loading"  # public health text when the load thread can't start
STUCK_RESTART_LIMIT = 2  # fresh loads started over stuck ones; after that, report an error instead of adding a third load
_lock = threading.Lock()


def _retry_due(state, now=None):
    """True when the last load failed at least LOAD_RETRY_SECONDS ago (and nothing is loaded or loading)."""
    failed = state.get("failed_at")
    return (state.get("error") is not None and state.get("buses") is None and not state.get("loading")
            and failed is not None and (now or time.time()) - failed >= LOAD_RETRY_SECONDS)


def _stuck(state, now=None):
    """A load whose own thread has run for over LOAD_STUCK_SECONDS (#235: production 9bc05aa sat at `loading:
    true` for 38 min with no preload). It counts as failed, so the usual retry starts a fresh load."""
    since = state.get("loading_since")
    return bool(state.get("loading") and since and (now or time.time()) - since > LOAD_STUCK_SECONDS)


def _log_stuck(state):
    """The stuck loader's stack, to the log (Render's logs, not the public health answer), so the cause can be read."""
    import traceback
    loader = state.get("loader")
    frame = sys._current_frames().get(getattr(loader, "ident", None))
    log.error("buses: the load has run for %d s; its thread is %s:\n%s", time.time() - state["loading_since"],
              "alive" if loader is not None and loader.is_alive() else "gone",
              "".join(traceback.format_stack(frame)) if frame is not None else "(no stack)")


def _orphaned(state):
    """True when `state` says a load is under way but no thread of this process is doing it (the load started in
    gunicorn's parent before the worker was forked, so the worker has the flag but not the thread; or the thread
    died). Production 9bc05aa sat on buses `loading: true` with no error for 17 min (Account 3 on #3)."""
    loader = state.get("loader")
    return bool(state.get("loading")) and (state.get("pid") != os.getpid() or loader is None or not loader.is_alive())


def load(path=BUNDLED_PATH):
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return Buses(json.load(f))


def current(wait_seconds=0.0):
    """The loaded bus schedule, or None. Starts loading in the background on first use; waits up
    to `wait_seconds` for it (the first trip after a restart that needs a bus waits once)."""
    with _lock:
        if _orphaned(_state):
            log.warning("buses: a load was marked under way with no thread doing it; starting it again")
            _state["loading"] = False
        elif _stuck(_state):
            _log_stuck(_state)
            _state["stuck_restarts"] = _state.get("stuck_restarts", 0) + 1
            if _state["stuck_restarts"] > STUCK_RESTART_LIMIT:
                # A stuck thread can't be stopped, and each fresh load holds another full copy: if memory is the
                # cause, more loads make it worse. Say so and stop (until the process restarts), per Account 3.
                _state.update(loading=False, failed_at=None,
                              error=f"load stuck over {LOAD_STUCK_SECONDS} s {_state['stuck_restarts']} times; not retrying")
            else:
                _state.update(loading=False, error=f"load took over {LOAD_STUCK_SECONDS} s",
                              failed_at=time.time() - LOAD_RETRY_SECONDS)
        if _retry_due(_state):  # a failed load isn't final: a passing read error mustn't hide buses for good (#235)
            _state["error"] = None
        if _state["buses"] is None and not _state["loading"] and _state["error"] is None and not BUNDLED_PATH.exists():
            if not _state.get("missing_logged"):
                _state["missing_logged"] = True
                log.error("buses: no bus schedule at %s; bus trips are off", BUNDLED_PATH)
        if _state["buses"] is None and not _state["loading"] and _state["error"] is None and BUNDLED_PATH.exists():
            _state["loading"] = True

            def work():
                me = threading.current_thread()
                try:
                    result, failure = load(), None
                except Exception as error:  # noqa: BLE001
                    result, failure = None, error
                    log.warning("buses: could not load %s: %s", BUNDLED_PATH, error)
                with _lock:
                    # Only the current loader may publish: a load given up on as stuck that finishes later must
                    # not overwrite (or fail over) the fresh load that replaced it (Copilot G2 on #235).
                    if _state.get("loader") is not me:
                        return
                    if failure is None:
                        _state["buses"] = result
                    else:
                        _state["error"] = str(failure)
                        _state["failed_at"] = time.time()
                    _state["loading"] = False

            _state["loading_since"] = time.time()
            _state["loader"] = threading.Thread(target=work, name="buses", daemon=True)
            _state["pid"] = os.getpid()
            try:
                _state["loader"].start()
            except Exception:  # noqa: BLE001 - e.g. "can't start new thread": health and trips must still answer
                log.exception("buses: could not start the load thread")  # detail to the log only (Codex on #242)
                _state.update(loading=False, loader=None, error=START_FAILED_ERROR, failed_at=time.time())
    deadline = time.time() + wait_seconds
    while _state["buses"] is None and _state["loading"] and time.time() < deadline:
        time.sleep(0.1)
    return _state["buses"]


WARM_START_MAX_WAIT_SECONDS = 180  # how long start-up waits for the timetable's own load to finish first
WARM_START_POLL_SECONDS = 1.0


def warm_start(busy=lambda: False):
    """Start loading the bus schedule at start-up, in the background (IN-17). Without this it loaded only
    when the first trip asked for a bus, so after every wake from sleep health said "not ready" and the first
    nearby trip had no bus options at all. `busy()`: true while something heavier is loading (the subway
    timetable), so the two don't peak in memory together on the small server; waits for it at most
    WARM_START_MAX_WAIT_SECONDS."""
    def work():
        deadline = time.time() + WARM_START_MAX_WAIT_SECONDS
        while time.time() < deadline:
            try:
                if not busy():
                    break
            except Exception:  # noqa: BLE001 - a broken check mustn't stop the schedule loading
                break
            time.sleep(WARM_START_POLL_SECONDS)
        current()

    _state["warm_start_at"] = time.time()
    thread = threading.Thread(target=work, name="buses-warm-start", daemon=True)
    thread.start()
    return thread


def _never_started(state, now=None):
    """Nothing loaded, loading or failed, and the start-up wait is over: production 9bc05aa sat at `ready: false,
    loading: false`, no error, 298 s after a boot (Account 3 on #3, 8128885085), so the warm start's load never
    began. Health then starts it, as a trip that needs a bus would. Inside the start-up window it waits, so the
    bus load still doesn't peak in memory with the timetable's."""
    if state.get("buses") is not None or state.get("loading") or state.get("error") is not None:
        return False
    since = state.get("warm_start_at")
    return since is None or (now or time.time()) - since > WARM_START_MAX_WAIT_SECONDS


def coverage(last, today=None, warning_days=EXPIRY_WARNING_DAYS):
    """How long the schedule still lasts: {"days_left", "expiring", "expired"}. `last` is the
    schedule's final service day as YYYYMMDD (None: unknown). After it, bus times come from a
    stand-in week (Buses.reference_day), so they're only roughly right; this makes that visible."""
    if not last:
        return {"days_left": None, "expiring": False, "expired": False}
    today = today or datetime.now(NEW_YORK).date()
    left = (datetime.strptime(last, "%Y%m%d").date() - today).days
    return {"days_left": left, "expiring": 0 <= left <= warning_days, "expired": left < 0}


def status(today=None):
    b = _state["buses"]
    if _orphaned(_state) or _retry_due(_state) or _stuck(_state) or _never_started(_state):
        current()  # start (again): a stuck flag, an old failure or a load that never began mustn't hide buses for good
    since = _state.get("loading_since") if _state["loading"] else None
    loader = _state.get("loader")
    return {"ready": b is not None, "loading": _state["loading"], "error": _state["error"],
            "loading_for_s": round(time.time() - since) if since else None,
            "loader_alive": bool(loader is not None and loader.is_alive()) if _state["loading"] else None,
            "built": b.built if b else None, "patterns": len(b.patterns) if b else 0,
            "covers": [b.first, b.last] if b else None,
            **coverage(b.last if b else None, today)}
