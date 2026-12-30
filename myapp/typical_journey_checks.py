"""The journey matrix for the typical-times planner (CL-60).

`transit.plan_trip` answers every trip in the first minutes after a Render wake (before the timetable
loads), and whenever the timed search finds nothing. It has no clock times, so the timed rules about
deadlines, waits and departures don't apply. This runs the same 2,150 journeys as journey_checks
through it, with the rules that do:

- every trip gets an answer (step-free refusals and two places in one spot are reported, not wrong);
- every option rides something, and every ride moves (takes time and passes at least two stations);
- rides join: each starts where the last ended, in the same complex, or after a walk between them;
- it starts and ends where the rider asked, keeps off lines the rider excluded, and counts its changes;
- an option's minutes are its legs' minutes;
- nothing is called step-free through a station that isn't, or whose elevator is out;
- no two options are the same trip;
- it keeps off a suspended line, and off planned work (CL-33), when another way exists, and rides a
  replacement shuttle bus only where the alert says one runs, across the closed stretch (CL-38b);
- it never rides through a station twice, unless that station can't be used to change there (a
  one-way stop, or on a step-free trip one that isn't step-free or whose elevator is out).

    python manage.py check_journeys               # the timed matrix, then this one
    python manage.py check_journeys --typical     # this one only (about 45 s)
"""
import inspect
from collections import defaultdict

from . import journey_checks
from . import transit as tr

MINUTES_SLACK = 2.0  # legs are rounded to 0.1 min and the option to whole minutes


def _ask(case):
    """plan_trip's arguments for a journey_checks case (its ask is written for planner.plan_timed)."""
    params = inspect.signature(tr.plan_trip).parameters
    ask = {k: v for k, v in case.ask.items() if k in params}
    return {**ask, "when": case.ask.get("depart") or case.ask.get("arrive_by"), "blocked": case.blocked,
            "buses": True}


def _joined(a, b):
    return bool(a and b and (a == b or tr.same_complex(a, b)))


def _segments(case):
    return (case.ask.get("suspensions") or {}).get("segments") or {}


def _through_closed(option, segments):
    """Rides a line where planned work closes it (a replacement shuttle bus runs where the line doesn't)."""
    for leg in option["legs"]:
        shut = segments.get(leg.get("route")) if leg["kind"] == "ride" and leg.get("mode") != "shuttle" else None
        if shut and ({leg["from"].get("id"), leg["to"].get("id")} | {s.get("id") for s in leg.get("stops", [])}) & shut:
            return True
    return False


_ONE_WAY = {"stations": frozenset()}  # set by run(): stations trains stop at in one direction only (Aqueduct Racetrack)


def one_way_stations(table):
    """Stations the timetable's trains stop at in one direction only: reaching one can mean riding one stop
    past and coming back, which isn't backtracking (as in journey_checks)."""
    directions = defaultdict(set)
    for p in table.patterns:
        for sid in p["stops"]:
            directions[sid].add(p["dir"])
    return frozenset(sid for sid, d in directions.items() if len(d) == 1)


def _twice(case, rides):
    """Stations the trip rides through twice that it could have changed at instead."""
    visited = [s["id"] for leg in rides for s in leg.get("stops", [])[:-1] if s.get("id")]
    repeated = {sid for sid in visited if visited.count(sid) > 1}
    if {rides[0]["from"].get("id"), rides[-1]["to"].get("id")} & _ONE_WAY["stations"]:
        return set()
    if case.ask.get("step_free"):  # a wheelchair user can't change where there's no working elevator
        repeated = {sid for sid in repeated if tr.is_step_free(sid) and sid not in case.blocked}
    return repeated


def _planned_work_avoidable(case, answer):
    """Every option rides through the closed stretch: right only if there's no way at all without that line."""
    segments = _segments(case)
    if not segments or not answer["options"] or not all(_through_closed(o, segments) for o in answer["options"]):
        return []
    ask = _ask(case)
    without = tr.plan_trip(**{**ask, "exclude": [*ask.get("exclude", ()), *segments]})
    return ["rides through planned work though another way exists"] if without and without["options"] else []


def problems_with(case, answer):
    """What's wrong with a typical-times answer: a sorted list of short descriptions, [] when it's fine."""
    if answer is None:
        return ["no answer"]
    if not answer["options"]:
        return [] if answer.get("same_place") else ["no options"]
    ask, found = case.ask, set()
    excluded = set(ask.get("exclude") or ())
    segments = _segments(case)
    shuttles = (ask.get("suspensions") or {}).get("shuttles") or {}
    suspended = {r for r, s in (ask.get("problems") or {}).items() if s in tr.CLOSED_STATUSES}
    uses_suspended = lambda o: any(leg.get("route") in suspended for leg in o["legs"] if leg["kind"] == "ride")
    for o in answer["options"]:
        legs = o["legs"]
        rides = [leg for leg in legs if leg["kind"] == "ride"]
        if not rides:
            found.add("no ride")
            continue
        if uses_suspended(o) and not all(uses_suspended(x) for x in answer["options"]):
            found.add("uses a suspended line though another way exists")
        if _through_closed(o, segments) and not all(_through_closed(x, segments) for x in answer["options"]):
            found.add("rides through planned work though another way exists")
        for leg in rides:
            if leg.get("mode") == "shuttle":
                if leg["route"] not in shuttles:
                    found.add("a shuttle bus where none runs")
                elif not ({s.get("id") for s in leg.get("stops", [])} & shuttles[leg["route"]]):
                    found.add("a shuttle bus away from the closed stretch")
        if _twice(case, rides):
            found.add("rides through a station twice")
        for leg in rides:
            if not leg.get("minutes", 0) > 0:
                found.add("a ride takes no time")
            ids = [s.get("id") for s in leg.get("stops", [])]
            if leg.get("stops") is not None and leg.get("mode") not in ("bus", "ferry") and len(ids) < 2:
                found.add("a ride that doesn't move")
            if (leg.get("from") or {}).get("id") and leg["from"].get("id") == (leg.get("to") or {}).get("id"):
                found.add("a ride that doesn't move")
            mins = [s["min"] for s in leg.get("stops", []) if "min" in s]
            if mins != sorted(mins):
                found.add("stops out of order")
        for before, after in zip(rides, rides[1:]):
            here, there = before["to"].get("id"), after["from"].get("id")
            if _joined(here, there):
                continue
            walks = [leg for leg in legs[legs.index(before) + 1:legs.index(after)] if leg["kind"] == "walk"]
            # A bus stop has no id (typical_buses.place): a walk to or from it is all that can be checked.
            ends_ok = lambda walk_end, ride_end: not (walk_end and ride_end) or _joined(walk_end, ride_end)
            if not walks or not ends_ok(walks[0]["from"].get("id"), here) or not ends_ok(walks[-1]["to"].get("id"), there):
                found.add("rides don't join")
        moving = [leg for leg in legs if leg["kind"] in ("ride", "walk")]
        for end, leg, side in (("start", moving[0], "from"), ("goal", moving[-1], "to")):
            sid = (leg.get(side) or {}).get("id")
            if end in ask and not _joined(sid, ask[end]):
                found.add(f"doesn't {'start' if end == 'start' else 'end'} where the rider asked")
        if excluded & {leg.get("route") for leg in rides}:
            found.add("uses a line the rider excluded")
        if o["transfers"] != len(rides) - 1:
            found.add("wrong number of changes")
        if abs(sum(leg.get("minutes", 0) for leg in legs) - o["minutes"]) > MINUTES_SLACK:
            found.add("minutes don't add up")
        if ask.get("step_free"):
            touched = {leg[side]["id"] for leg in rides for side in ("from", "to")
                       if leg[side].get("id") in tr._stations()}
            bad = {s for s in touched if not tr.is_step_free(s) or s in case.blocked}
            if bad and ((o.get("accessibility") or {}).get("status") == "verified" or "step_free" in o["labels"]):
                found.add("called step-free through a station that isn't")
    same = [tuple((leg["route"], leg["from"].get("id"), leg["to"].get("id")) for leg in o["legs"] if leg["kind"] == "ride")
            for o in answer["options"]]
    if len(set(same)) != len(same):
        found.add("the same trip twice")
    return sorted(found)


def run(every=1, table=None, progress=None):
    """Plan every `every`th journey with typical times. Returns (number checked, [(case, problems)], [refused]).

    Refused = no option for a step-free trip (right when the elevator that's out is on the only way), or for
    an end that can't walk to any station without crossing open water (journey_checks.no_station_on_foot)."""
    table = table or journey_checks.load_timetable()  # only to draw the same journeys
    chosen = journey_checks.cases(table)[::every]
    _ONE_WAY["stations"] = one_way_stations(table)
    wrong, refused = [], []
    for n, case in enumerate(chosen, 1):
        answer = tr.plan_trip(**_ask(case))
        if answer is not None and not answer["options"] and (case.ask.get("step_free") or journey_checks.no_station_on_foot(case)):
            refused.append(case)
        elif found := problems_with(case, answer) or _planned_work_avoidable(case, answer):
            wrong.append((case, found))
        if progress:
            progress(n, len(chosen))
    return len(chosen), wrong, refused
