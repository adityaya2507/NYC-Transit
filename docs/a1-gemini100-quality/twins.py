"""Gemini's 100 audit journeys (8178111024), offline on the 2017 test timetable: find options that leave and arrive
together with the same number of rides, where one pays more fare than the other (a dominated dearer twin)."""
import json, os, socket, sys
from datetime import datetime
from zoneinfo import ZoneInfo
from unittest.mock import patch
NY = ZoneInfo("America/New_York")
ep = lambda *a: int(datetime(*a, tzinfo=NY).timestamp())
LATE_NIGHT, RUSH_AM, SUNDAY_NOON = ep(2017, 7, 11, 2, 30), ep(2017, 7, 11, 8, 30), ep(2017, 7, 9, 11, 30)
DEFAULT = ep(2017, 7, 10, 10, 0)
exec(open(os.path.join(os.path.dirname(__file__), "journeys.py")).read())
def norm(raw):
    p = {{"from_lat": "lat", "from_lon": "lon", "depart_at": "depart", "max_walk_m": "max_walk"}.get(k, k): v for k, v in raw.items()}
    p.setdefault("modes", "subway,lirr,nycferry")
    if "depart" not in p and "arrive_by" not in p:
        p["depart"] = str(DEFAULT)
    return p
def offline(*a, **k): raise AssertionError("net")
os.environ.update(DJANGO_SETTINGS_MODULE="nyctransit.settings", TIMETABLE_DOWNLOAD="0")
sys.path.insert(0, os.getcwd())
with patch.object(socket.socket, "connect", offline), patch.object(socket, "getaddrinfo", offline):
    import django; django.setup()
    from django.test import Client
    from myapp import buses, timetable, journey_checks as jc
    table = jc.load_timetable(); buses.current(wait_seconds=60)
    c = Client(); total = twins = 0
    with patch.object(timetable, "current", lambda: table):
        for i, (jid, cat, label, raw) in enumerate(JOURNEYS):
            d = json.loads(c.get("/api/trip/", norm(raw), HTTP_HOST="127.0.0.1:8000", REMOTE_ADDR=f"10.0.{i // 200}.{i % 200 + 1}").content)
            opts = d.get("options") or []
            total += len(opts)
            for a in opts:
                for b in opts:
                    fa, fb = (a.get("fare") or {}).get("total"), (b.get("fare") or {}).get("total")
                    if a is not b and fa is not None and fb is not None and fa < fb and a.get("leave_at") == b.get("leave_at") \
                            and a.get("arrive_at") == b.get("arrive_at") and a.get("transfers") == b.get("transfers"):
                        twins += 1
                        print(f"{jid} {label}: ${fa} walk {a.get('walk_m')} m vs ${fb} walk {b.get('walk_m')} m, {a.get('minutes')} min, x{a.get('transfers')}")
    print(f"options {total}, dearer twins {twins}")
