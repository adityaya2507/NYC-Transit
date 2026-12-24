"""Rules every planned trip must obey, and a repeatable set of 600 New York journeys to check them on (CL-17).

    python manage.py check_journeys            # all of them (about 5 minutes)
    python manage.py check_journeys --every 8  # a quick sample (the normal test suite runs this one)

The journeys use the 2017 test timetable, so they don't depend on the network or on today's service.
They're picked at random with a fixed seed: the same set every time, across all five boroughs. This
checks that answers make sense, not that they match what the MTA or another app would suggest.
"""
import random
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

from . import planner, timetable
from . import transit as tr

TIMETABLE = Path(__file__).with_name("testdata") / "timetable_2017.json.gz"
SEED = 20261223
WEDNESDAY, SATURDAY, SUNDAY = 12, 15, 16  # July 2017
MIN_CHANGE_SECONDS = 60
MAX_WAIT_SECONDS = 45 * 60  # between two trains, except overnight
MAX_EARLY_SECONDS = 60 * 60  # an arrive-by trip shouldn't get there more than an hour early, except overnight
ROUNDING_MINUTES = 1.5
SUSPENDABLE = ["1", "2", "4", "6", "7", "A", "C", "E", "F", "N", "Q", "R", "L", "D"]
COUNTS = {"depart": 120, "overnight": 80, "arrive_by": 120, "step_free": 80, "disrupted": 60, "weekend": 40,
          "address": 40, "railroad": 20, "planned_work": 40}
PLANNED_WORK_STATIONS = (3, 7)  # a weekend suspension closes this many stations in a row (from, to)


@dataclass
class Case:
    kind: str
    ask: dict  # keyword arguments for planner.plan_timed
    blocked: frozenset = frozenset()  # stations whose elevator is out

    def __str__(self):
        shown = {k: (v.strftime("%a %H:%M") if isinstance(v, datetime) else v) for k, v in self.ask.items()}
        return f"{self.kind} {shown}"


def load_timetable():
    return timetable.Timetable(timetable._read(TIMETABLE))


def cases(table):
    rnd = random.Random(SEED)
    served = {s for p in table.patterns for s in p["stops"]}
    boroughs = defaultdict(list)
    for s in tr.catalog()["stations"]:
        if s["id"] in served and "lat" in s:
            boroughs[s["borough"]].append(s["id"])
    names = sorted(boroughs)

    def pair(accessible=False):
        while True:
            a, b = (rnd.choice([x for x in boroughs[rnd.choice(names)] if not accessible or tr.is_step_free(x)] or [None]) for _ in "ab")
            if a and b and not tr.same_complex(a, b):
                return {"start": a, "goal": b}

    def at(day, hours):
        return datetime(2017, 7, day, rnd.choice(hours), rnd.randrange(60), tzinfo=timetable.NEW_YORK)

    def point(sid):  # somewhere within a few blocks of a station
        s = tr.station(sid)
        return (round(s["lat"] + rnd.uniform(-.004, .004), 5), round(s["lon"] + rnd.uniform(-.005, .005), 5))

    out = []
    for _ in range(COUNTS["depart"]):
        out.append(Case("depart", {**pair(), "depart": at(WEDNESDAY, [6, 8, 11, 14, 17, 20])}))
    for _ in range(COUNTS["overnight"]):
        late = at(rnd.choice([WEDNESDAY, SATURDAY - 1, SATURDAY]), [23]) + timedelta(minutes=rnd.randrange(300))
        out.append(Case("overnight", {**pair(), "depart": late}))
    for _ in range(COUNTS["arrive_by"]):
        out.append(Case("arrive_by", {**pair(), "arrive_by": at(WEDNESDAY, [1, 7, 9, 13, 18, 22])}))
    accessible = sorted(s for v in boroughs.values() for s in v if tr.is_step_free(s))
    for _ in range(COUNTS["step_free"]):
        ask = pair(accessible=True)
        out_of_order = frozenset(rnd.sample(accessible, 10)) - set(ask.values())
        out.append(Case("step_free", {**ask, "step_free": True, "depart": at(WEDNESDAY, [9, 17])}, out_of_order))
    for _ in range(COUNTS["disrupted"]):
        a, b, late = rnd.sample(SUSPENDABLE, 3)
        problems = {a: "Suspended", b: "Suspended", late: "Delays"}
        out.append(Case("disrupted", {**pair(), "depart": at(WEDNESDAY, [9, 17]), "problems": problems}))
    for _ in range(COUNTS["weekend"]):
        out.append(Case("weekend", {**pair(), "depart": at(rnd.choice([SATURDAY, SUNDAY]), [8, 13, 21])}))
    for _ in range(COUNTS["address"]):
        ends = pair()
        out.append(Case("address", {"location": point(ends["start"]), "goal_point": point(ends["goal"]),
                                    "depart": at(WEDNESDAY, [8, 12, 18])}))
    for _ in range(COUNTS["railroad"]):
        out.append(Case("railroad", {**pair(), "modes": ["subway", tr.LIRR], "depart": at(WEDNESDAY, [8, 12, 18])}))
    # CL-28: weekend work closes a stretch of one line (no trains between two stations). Last, so the
    # random draws above (and the journeys they pick) stay the same.
    patterns = defaultdict(list)
    for p in table.patterns:
        if p["route"] in SUSPENDABLE and len(p["stops"]) > PLANNED_WORK_STATIONS[1]:
            patterns[p["route"]].append(p["stops"])
    for _ in range(COUNTS["planned_work"]):
        line = rnd.choice(sorted(patterns))
        stops = rnd.choice(patterns[line])
        size = rnd.randint(*PLANNED_WORK_STATIONS)
        first = rnd.randrange(1, len(stops) - size)  # at least one open station on each side
        closed = frozenset(stops[first:first + size])
        # From one side of the closed stretch to the other, on that line: the trip the work gets in the way of.
        ends = {"start": rnd.choice(stops[:first]), "goal": rnd.choice(stops[first + size:])}
        if ends["start"] in closed or ends["goal"] in closed or tr.same_complex(ends["start"], ends["goal"]):
            ends = pair()  # a pattern that passes a station twice: any trip instead
        out.append(Case("planned_work", {**ends, "depart": at(rnd.choice([SATURDAY, SUNDAY]), [9, 14, 20]),
                                         "suspensions": {"segments": {line: closed}}}))
    return out


def problems_with(case, answer):
    """What's wrong with a planner answer: a sorted list of short descriptions, [] when it's fine."""
    if not answer["options"]:
        return ["no options"]
    ask, found = case.ask, set()
    deadline = ask["arrive_by"].timestamp() if "arrive_by" in ask else None
    leave_from = ask["depart"].timestamp() if "depart" in ask else None
    overnight = (ask.get("depart") or ask["arrive_by"]).hour < 6 or (ask.get("depart") or ask["arrive_by"]).hour == 23
    suspended = {r for r, s in ask.get("problems", {}).items() if s in tr.CLOSED_STATUSES}
    uses_suspended = lambda o: any(leg.get("route") in suspended for leg in o["legs"])
    segments = (ask.get("suspensions") or {}).get("segments") or {}

    def through_closed(o):  # rides a line where it isn't running (CL-28)
        for leg in o["legs"]:
            shut = segments.get(leg.get("route")) if leg["kind"] == "ride" else None
            if shut and ({leg["from"].get("id"), leg["to"].get("id")} | {s.get("id") for s in leg.get("stops", [])}) & shut:
                return True
        return False
    for o in answer["options"]:
        rides = [leg for leg in o["legs"] if leg["kind"] == "ride"]
        if not rides:
            found.add("no ride")
            continue
        if deadline and o["arrive_at"] > deadline:
            found.add("arrives after the deadline")
        if deadline and not overnight and deadline - o["arrive_at"] > MAX_EARLY_SECONDS:
            found.add("arrives over an hour early")
        if leave_from and o["leave_at"] < leave_from - 60:
            found.add("leaves before the rider can")
        visited = []
        for leg in rides:
            if leg["arrive"] <= leg["depart"]:
                found.add("a ride takes no time")
            times = [s["time"] for s in leg["stops"] if "time" in s]
            if times != sorted(times):
                found.add("stops out of order")
            visited += [s["id"] for s in leg["stops"][:-1] if s.get("id")]
        if len(visited) != len(set(visited)):
            found.add("rides through a station twice")
        for before, after in zip(rides, rides[1:]):
            gap = after["depart"] - before["arrive"]
            if gap < MIN_CHANGE_SECONDS:
                found.add("change under a minute")
            here = before["to"].get("id")
            if here and here == after["from"].get("id") and gap < tr.change_seconds(here, before["direction"] == after["direction"]):
                found.add("change faster than the MTA allows for")
            elif here and after["from"].get("id") and tr.same_complex(here, after["from"]["id"]) and \
                    gap < tr.passage_minutes(here, after["from"]["id"], 0) * 60:
                found.add("change faster than the MTA allows for")
            if gap > MAX_WAIT_SECONDS and not overnight:
                found.add("waits over 45 minutes for a change")
        if uses_suspended(o) and not (o["disrupted"] and all(uses_suspended(x) for x in answer["options"])):
            found.add("uses a suspended line though another way exists")
        if through_closed(o) and not all(through_closed(x) for x in answer["options"]):
            found.add("rides through planned work though another way exists")
        for end, leg, side in (("start", o["legs"][0], "from"), ("goal", o["legs"][-1], "to")):
            sid = (leg.get(side) or {}).get("id")
            if end in ask and not (sid and tr.same_complex(sid, ask[end])):
                found.add(f"doesn't {'start' if end == 'start' else 'end'} where the rider asked")
        if o["transfers"] != len(rides) - 1:
            found.add("wrong number of changes")
        if abs((o["arrive_at"] - o["leave_at"]) / 60 - o["minutes"]) > ROUNDING_MINUTES:
            found.add("minutes don't add up")
        if ask.get("step_free"):
            touched = {leg[side]["id"] for leg in rides for side in ("from", "to") if leg[side].get("id")}
            bad = {s for s in touched if not tr.is_step_free(s) or s in case.blocked}
            if bad and (o["accessibility"]["status"] == "verified" or "step_free" in o["labels"]):
                found.add("called step-free through a station that isn't")
    same = [tuple((leg["route"], leg["from"].get("id"), leg["to"].get("id")) for leg in o["legs"] if leg["kind"] == "ride") for o in answer["options"]]
    if len(set(same)) != len(same):
        found.add("the same trip twice")
    return sorted(found)


def _planned_work_avoidable(case, answer):
    """Every option rides through the closed stretch: right only if there's no way at all without that line."""
    segments = (case.ask.get("suspensions") or {}).get("segments") or {}
    if not segments or not answer["options"]:
        return []
    shut = lambda leg: segments.get(leg.get("route")) or frozenset()
    touches = lambda leg: leg["kind"] == "ride" and bool(
        ({leg["from"].get("id"), leg["to"].get("id")} | {s.get("id") for s in leg.get("stops", [])}) & shut(leg))
    if not all(any(touches(leg) for leg in o["legs"]) for o in answer["options"]):
        return []  # problems_with judges the mixed case
    without = planner.plan_timed(live=False, **{**case.ask, "exclude": [*case.ask.get("exclude", ()), *segments]})
    return ["rides through planned work though another way exists"] if without and without["options"] else []


def run(every=1, table=None, progress=None):
    """Plan every `every`th journey. Returns (number checked, [(case, problems)], [refused cases]).

    Refused = no answer to a step-free trip. That's right when the elevator that's out is on the only
    way there (St George, say), so it's reported but isn't wrong. Any other trip must get an answer."""
    table = table or load_timetable()
    chosen = cases(table)[::every]
    wrong, refused = [], []
    with mock.patch("myapp.timetable.current", return_value=table):
        for n, case in enumerate(chosen, 1):
            with mock.patch("myapp.planner._blocked_stations", return_value=(set(case.blocked), True)):
                answer = planner.plan_timed(live=False, **case.ask)
            if answer is None and case.kind == "step_free":
                refused.append(case)
            elif answer is None:
                wrong.append((case, ["no answer"]))
            elif found := problems_with(case, answer) or _planned_work_avoidable(case, answer):
                wrong.append((case, found))
            if progress:
                progress(n, len(chosen))
    return len(chosen), wrong, refused
