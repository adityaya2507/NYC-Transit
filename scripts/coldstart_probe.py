"""Temporary (bench-coldstart-*): start the app like Render (gunicorn, 1 worker, 8 threads), sample the memory
of the whole process tree (web worker + timetable child build), poll health, and send trips at start-up."""
import json, os, subprocess, sys, threading, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

BASE = "http://127.0.0.1:8000"
SECONDS = int(os.environ.get("PROBE_SECONDS", "420"))
TRIPS = {  # name: query
    "bus_only_throgs_neck": "lat=40.8197&lon=-73.8166&to_lat=40.8448&to_lon=-73.8435",
    "bus_only_si_interior": "lat=40.6080&lon=-74.1500&to_lat=40.6260&to_lon=-74.1180",
    "multimodal_fresh_meadows_midtown": "lat=40.7347&lon=-73.7820&to_lat=40.7536&to_lon=-73.9810",
    "multimodal_coop_city_midtown": "lat=40.8740&lon=-73.8290&to_lat=40.7536&to_lon=-73.9810",
    "subway_timesq_grandcentral": "from=317&to=402",
}


def tree_rss_mb(root):
    pids, total = [root], 0
    out = subprocess.run(["ps", "-eo", "pid,ppid,rss"], capture_output=True, text=True).stdout.split("\n")[1:]
    rows = [tuple(map(int, r.split())) for r in out if r.strip()]
    i = 0
    while i < len(pids):
        pids += [p for p, pp, _ in rows if pp == pids[i]]
        i += 1
    return sum(rss for p, _, rss in rows if p in pids) / 1024, len(pids)


def get(path, timeout=120):
    t = time.perf_counter()
    try:
        with urllib.request.urlopen(BASE + path, timeout=timeout) as r:
            body = json.loads(r.read())
            return r.status, body, (time.perf_counter() - t) * 1000
    except Exception as e:  # noqa: BLE001
        return str(e)[:60], None, (time.perf_counter() - t) * 1000


def trip(name, q):
    status, body, ms = get("/api/trip/?" + q)
    opts = (body or {}).get("options") or []
    modes = sorted({leg.get("mode") or "subway" for o in opts for leg in o.get("legs", []) if leg.get("kind") == "ride"})
    return {"trip": name, "status": status, "ms": round(ms), "options": len(opts), "modes": modes,
            "first": (opts[0].get("routes") if opts else None)}


def main(label):
    env = dict(os.environ, DJANGO_DEBUG="0", DJANGO_SECRET_KEY="probe", DJANGO_ALLOWED_HOSTS="127.0.0.1,localhost")
    start = time.time()
    proc = subprocess.Popen(["gunicorn", "nyctransit.wsgi:application", "--workers", "1", "--threads", "8", "--timeout", "120",
                             "-b", "127.0.0.1:8000"], env=env, stdout=open(f"server-{label}.log", "w"), stderr=subprocess.STDOUT)
    samples, health, results = [], [], {}
    stop = threading.Event()

    def sampler():
        while not stop.is_set():
            mb, n = tree_rss_mb(proc.pid)
            samples.append((round(time.time() - start, 1), round(mb), n))
            time.sleep(0.5)
    threading.Thread(target=sampler, daemon=True).start()
    while get("/api/push/key/", timeout=2)[0] != 200 and time.time() - start < 120:
        time.sleep(0.2)
    results["listening_s"] = round(time.time() - start, 1)
    # At start-up: every trip once, and 16 at the same time
    with ThreadPoolExecutor(16) as pool:
        first = list(pool.map(lambda kv: trip(*kv), list(TRIPS.items()) + [("concurrent_" + str(i), TRIPS["multimodal_fresh_meadows_midtown"]) for i in range(11)]))
    results["at_startup"] = first
    bus_ready_at = None
    while time.time() - start < SECONDS:
        status, body, ms = get("/api/health/")
        if body:
            b, t = body.get("buses", {}), body.get("timetable", {})
            health.append((round(time.time() - start), b.get("ready"), b.get("loading"), t.get("ready"), t.get("loading"), round(ms)))
            if b.get("ready") and bus_ready_at is None:
                bus_ready_at = round(time.time() - start, 1)
        time.sleep(5)
    results["bus_ready_s"] = bus_ready_at
    results["later"] = [trip(*kv) for kv in TRIPS.items()]
    stop.set()
    proc.terminate(); proc.wait(timeout=30)
    peak = max(samples, key=lambda s: s[1])
    results["rss_peak_mb"], results["rss_peak_at_s"], results["procs_at_peak"] = peak[1], peak[0], peak[2]
    results["rss_end_mb"] = samples[-1][1]
    results["rss_timeline"] = samples[::20]
    results["health_timeline"] = health[::3]
    print(f"=== {label}")
    print(json.dumps(results, indent=1))
    json.dump(results, open(f"coldstart-{label}.json", "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1])
