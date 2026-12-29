import json, os, socket, sys
from datetime import datetime
from unittest.mock import patch
def offline(*a, **k): raise AssertionError("net")
os.environ.update(DJANGO_SETTINGS_MODULE="nyctransit.settings", TIMETABLE_DOWNLOAD="0")
sys.path.insert(0, os.getcwd())
CASES = {
 "C08": {"lat": 40.7242, "lon": -73.7155, "to": "232"},
 "C10": {"from": "319", "to_lat": 40.6413, "to_lon": -73.7781, "avoid": "rail"},
 "C15": {"lat": 40.7634, "lon": -73.7713, "to": "317", "max_walk": "400"},
 "E10": {"lat": 40.8220, "lon": -73.9537, "to_lat": 40.7591, "to_lon": -73.9532},
}
with patch.object(socket.socket, "connect", offline), patch.object(socket, "getaddrinfo", offline):
    import django; django.setup()
    from django.test import Client
    from myapp import buses, timetable, journey_checks as jc
    table = jc.load_timetable(); buses.current(wait_seconds=60)
    from zoneinfo import ZoneInfo
    dep = int(datetime(2017, 7, 10, 10, 0, tzinfo=ZoneInfo("America/New_York")).timestamp())
    c = Client()
    with patch.object(timetable, "current", lambda: table):
        for i, (k, p) in enumerate(CASES.items()):
            p = dict(p, modes="subway,lirr,nycferry", depart=str(dep))
            r = c.get("/api/trip/", p, HTTP_HOST="127.0.0.1:8000", REMOTE_ADDR=f"10.0.0.{i+1}")
            d = json.loads(r.content)
            print("==", k, r.status_code, "timed", d.get("timed"), "n", len(d.get("options") or []))
            for o in d.get("options") or []:
                legs = " | ".join(f"{l.get('kind')}:{l.get('mode') or ''}:{l.get('route') or ''}:{(l.get('from') or {}).get('name','')}->{(l.get('to') or {}).get('name','')}:{l.get('minutes')}m" for l in o.get("legs", []))
                print(f"  [{o.get('label')}] {o.get('minutes')}m x{o.get('transfers')} walk {o.get('walk_m')} fare {o.get('fare')} leave {o.get('leave_at')} arr {o.get('arrive_at')} :: {legs}")
