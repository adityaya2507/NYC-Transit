"""The MTA's own monthly performance figures per line, from New York State's open data portal.

Two public datasets (no key needed), refreshed by the MTA every month:
- Customer Journey-Focused Metrics (r7qk-6tcy): Customer Journey Time Performance (share of
  trips finished within 5 minutes of schedule), Additional Platform Time (extra minutes spent
  waiting beyond the schedule) and Additional Train Time, peak and off-peak.
- Wait Assessment (s666-h6b7): share of scheduled gaps between trains that weren't much longer
  than planned, weekday / weekend, peak and off-peak.

They're downloaded at most every REFRESH_SECONDS, in a background thread (a request never waits
for data.ny.gov), kept in memory and in a file so a restart doesn't start from nothing.
"""
from .httpfetch import read_capped
import json
import logging
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

log = logging.getLogger(__name__)

BASE = "https://data.ny.gov/resource/{id}.json"
JOURNEY_ID = "r7qk-6tcy"
WAIT_ID = "s666-h6b7"
SOURCE_URLS = {"journey": "https://data.ny.gov/d/r7qk-6tcy", "wait": "https://data.ny.gov/d/s666-h6b7"}
MONTHS_KEPT = 25
ROW_LIMIT = 50000
TIMEOUT_SECONDS = 30
REFRESH_SECONDS = 12 * 3600
RETRY_SECONDS = 15 * 60
CACHE_PATH = Path(tempfile.gettempdir()) / "nyc-transit-official.json"
# Our route ids -> the names each dataset uses. Lines missing here use the same name;
# lines the MTA doesn't report (the Staten Island Railway) aren't in the data at all.
JOURNEY_NAMES = {"J": "JZ", "Z": "JZ", "GS": "S 42nd", "H": "S Rock", "FS": "S Fkln"}
WAIT_NAMES = {"Z": "J"}
WEEKDAY, WEEKEND = "1", "2"

_state = {"data": None, "loaded_at": 0.0, "loading": False, "error": None, "failed_at": 0.0}
_lock = threading.Lock()


def _since(today=None):
    today = today or date.today()
    month = today.month - MONTHS_KEPT
    year = today.year + (month - 1) // 12
    month = (month - 1) % 12 + 1
    return f"{year:04d}-{month:02d}-01T00:00:00"


def _get(dataset, where):
    query = urllib.parse.urlencode({"$where": where, "$limit": ROW_LIMIT, "$order": "month"})
    request = urllib.request.Request(f"{BASE.format(id=dataset)}?{query}", headers={"User-Agent": "nyc-transit-class-project"})
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        return json.loads(read_capped(response))


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def parse(journey_rows, wait_rows):
    """Raw dataset rows -> {"journey": {line: [...]}, "wait": {line: [...]}, "months": [...]}."""
    journey, wait, months = {}, {}, set()
    for r in journey_rows:
        month = (r.get("month") or "")[:7]
        line = r.get("line")
        if not month or not line:
            continue
        months.add(month)
        journey.setdefault(line, []).append({
            "month": month, "period": r.get("period"),
            "cjtp": _num(r.get("customer_journey_time")),
            "apt": _num(r.get("additional_platform_time")),
            "att": _num(r.get("additional_train_time")),
            "over5": _num(r.get("over_five_mins_perc")),
            "passengers": _num(r.get("num_passengers")),
        })
    for r in wait_rows:
        month = (r.get("month") or "")[:7]
        line = r.get("line")
        if not month or not line:
            continue
        months.add(month)
        wait.setdefault(line, []).append({
            "month": month, "day_type": "weekday" if r.get("day_type") == WEEKDAY else "weekend",
            "period": r.get("period"), "wa": _num(r.get("wait_assessment")),
            "passing": _num(r.get("num_timepoints_passing_wait_assessment")),
            "scheduled": _num(r.get("num_sched_timepoints")),
        })
    return {"journey": journey, "wait": wait, "months": sorted(months)}


def _download():
    where = f"month >= '{_since()}'"
    return parse(_get(JOURNEY_ID, where), _get(WAIT_ID, where))


def _load_file():
    try:
        saved = json.loads(CACHE_PATH.read_text())
        return saved["data"], saved["loaded_at"]
    except (OSError, ValueError, KeyError):
        return None, 0.0


def _refresh():
    try:
        data = _download()
        with _lock:
            _state.update(data=data, loaded_at=time.time(), error=None)
        try:
            CACHE_PATH.write_text(json.dumps({"data": data, "loaded_at": _state["loaded_at"]}))
        except OSError:
            pass
    except Exception as exc:  # network, portal down, format change: keep what we have
        log.warning("official metrics download failed: %s", exc)
        with _lock:
            _state.update(error=str(exc), failed_at=time.time())
    finally:
        with _lock:
            _state["loading"] = False


def current(start=True):
    """The data we have (maybe None), starting a background download if it's missing or old."""
    from .timetable import downloads_allowed

    with _lock:
        if _state["data"] is None:
            data, loaded = _load_file()
            if data:
                _state.update(data=data, loaded_at=loaded)
        stale = time.time() - _state["loaded_at"] > REFRESH_SECONDS
        recently_failed = time.time() - _state["failed_at"] < RETRY_SECONDS
        go = start and stale and not _state["loading"] and not recently_failed and downloads_allowed()
        if go:
            _state["loading"] = True
    if go:
        threading.Thread(target=_refresh, daemon=True).start()
    return _state["data"]


def _network(rows_by_line, kind):
    """Monthly system-wide figures: passenger-weighted (journey) or timepoint-weighted (wait)."""
    sums = {}
    for rows in rows_by_line.values():
        for r in rows:
            if kind == "journey":
                if r["cjtp"] is None or not r["passengers"]:
                    continue
                key = (r["month"], r["period"])
                s = sums.setdefault(key, [0.0, 0.0, 0.0])
                s[0] += r["cjtp"] * r["passengers"]
                s[1] += (r["apt"] or 0) * r["passengers"]
                s[2] += r["passengers"]
            else:
                if not r["scheduled"] or r["passing"] is None:
                    continue
                key = (r["month"], r["day_type"], r["period"])
                s = sums.setdefault(key, [0.0, 0.0])
                s[0] += r["passing"]
                s[1] += r["scheduled"]
    if kind == "journey":
        return [{"month": m, "period": p, "cjtp": round(a / n, 4), "apt": round(b / n, 2)} for (m, p), (a, b, n) in sorted(sums.items())]
    return [{"month": m, "day_type": d, "period": p, "wa": round(a / n, 4)} for (m, d, p), (a, n) in sorted(sums.items())]


def for_route(route, data=None):
    """The line's official monthly figures with network averages, or a status if we have none."""
    data = data if data is not None else current()
    if not data:
        return {"available": False, "loading": _state["loading"], "error": _state["error"], "sources": SOURCE_URLS}
    jname, wname = JOURNEY_NAMES.get(route, route), WAIT_NAMES.get(route, route)
    journey = [{k: r[k] for k in ("month", "period", "cjtp", "apt", "att", "over5")} for r in data["journey"].get(jname, [])]
    wait = [{k: r[k] for k in ("month", "day_type", "period", "wa")} for r in data["wait"].get(wname, [])]
    return {
        "available": bool(journey or wait),
        "line_label": {"journey": jname, "wait": wname},
        "shared_with": sorted(r for r, n in JOURNEY_NAMES.items() if n == jname and r != route),
        "months": data["months"],
        "journey": journey,
        "wait": wait,
        "network": {"journey": _network(data["journey"], "journey"), "wait": _network(data["wait"], "wait")},
        "sources": SOURCE_URLS,
        "updated": _state["loaded_at"] or None,
    }


def latest(route, data=None, months=12):
    """Averages over the last `months` months for comparisons: cjtp, apt, wa (all periods)."""
    data = data if data is not None else current(start=False)
    if not data:
        return None
    recent = set(data["months"][-months:])
    jrows = [r for r in data["journey"].get(JOURNEY_NAMES.get(route, route), []) if r["month"] in recent and r["passengers"]]
    wrows = [r for r in data["wait"].get(WAIT_NAMES.get(route, route), []) if r["month"] in recent and r["scheduled"]]
    if not jrows and not wrows:
        return None
    n = sum(r["passengers"] for r in jrows)
    sched = sum(r["scheduled"] for r in wrows)
    return {
        "months": len({r["month"] for r in jrows} | {r["month"] for r in wrows}),
        "cjtp": round(sum(r["cjtp"] * r["passengers"] for r in jrows if r["cjtp"] is not None) / n, 4) if n else None,
        "apt": round(sum((r["apt"] or 0) * r["passengers"] for r in jrows) / n, 2) if n else None,
        "wa": round(sum(r["passing"] for r in wrows if r["passing"] is not None) / sched, 4) if sched else None,
    }
