"""Local readiness/recovery drill (A2 sprint item 5): 20 cycles of a gunicorn start like Render's
(1 worker, 8 threads, --timeout 60), alternating a working database (SQLite) and a Postgres that accepts the
connection and never answers (silent.py on 127.0.0.1:5433, BUG-94's failure; an unroutable address is refused at
once in some sandboxes and proves nothing). The URL below has no real credentials and points only at localhost. Measures time to first /api/health/ answer, health status and
latency, buses readiness, and whether 8 concurrent health calls during the DB outage all finish."""
import json, os, subprocess, sys, time, urllib.request, concurrent.futures as cf
MODE = sys.argv[3] if len(sys.argv) > 3 else "alt"
REPO = sys.argv[1]; PORT = 8790; CYCLES = int(sys.argv[2]) if len(sys.argv) > 2 else 20
def get(path, timeout=30):
    t = time.perf_counter()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}{path}", timeout=timeout) as r:
            return r.status, time.perf_counter() - t, r.read()
    except urllib.error.HTTPError as e:
        return e.code, time.perf_counter() - t, e.read()
    except Exception as e:
        return None, time.perf_counter() - t, str(e).encode()
rows = []
for n in range(CYCLES):
    db_down = n % 2 == 1 if MODE == "alt" else True
    env = {**os.environ, "DJANGO_SETTINGS_MODULE": "nyctransit.settings", "PYTHONHASHSEED": "0"}
    env.pop("DATABASE_URL", None)
    if db_down:
        env["DATABASE_URL"] = "postgres://u:p@127.0.0.1:5433/x"
    t0 = time.perf_counter()
    p = subprocess.Popen(["gunicorn", "nyctransit.wsgi:application", "--workers", "1", "--threads", "8", "--timeout", "60",
                          "-b", f"127.0.0.1:{PORT}"], cwd=REPO, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    first = None
    while time.perf_counter() - t0 < 60:
        s, dt, body = get("/api/health/", timeout=20)
        if s is not None:
            first = time.perf_counter() - t0; break
        time.sleep(0.2)
    s, dt, body = get("/api/health/", timeout=30)
    try: h = json.loads(body)
    except Exception: h = {}
    with cf.ThreadPoolExecutor(8) as ex:
        burst = list(ex.map(lambda _: get("/api/health/", timeout=40), range(8)))
    page = get("/plan/", timeout=30)
    # buses become ready in the background
    bt = None
    for _ in range(60):
        s2, _, b2 = get("/api/health/", timeout=30)
        try:
            if json.loads(b2).get("buses", {}).get("ready"): bt = time.perf_counter() - t0; break
        except Exception: pass
        time.sleep(0.5)
    rows.append({"cycle": n + 1, "db": "down" if db_down else "ok", "first_answer_s": round(first, 2) if first else None,
                 "health": s, "health_s": round(dt, 2), "db_ok": (h.get("database") or {}).get("ok"),
                 "burst_ok": sum(1 for b in burst if b[0] is not None), "burst_max_s": round(max(b[1] for b in burst), 2),
                 "plan_page": page[0], "buses_ready_s": round(bt, 1) if bt else None})
    print(json.dumps(rows[-1]), flush=True)
    p.terminate(); p.wait(timeout=30)
json.dump(rows, open(os.environ.get("DRILL_RESULTS", "drill-results.json"), "w"), indent=1)
