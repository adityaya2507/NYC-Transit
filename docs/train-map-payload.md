# CX-32 · How much does the train map save by sending its bounds?

Keep the existing padded viewport query and `Cache-Control: no-store`. On the synthetic
fixture below, bounding the view reduced compressed bytes by 63% but saved much less
server CPU. `trains.all_trains` estimates every train before applying the box. A cache
keyed only by viewport would miss movement, time-dependent age and stale transitions.
Changing zoom also changes path detail. No new caching, map or API behavior is proposed.

## Results on fa361a4

| Local measurement | All trains | Sample viewport |
|---|---:|---:|
| Trains | 600 | 242 |
| JSON bytes | 456,335 | 189,454 |
| gzip bytes, level 6 | 39,941 | 14,805 |
| Median Django view thread CPU, ms | 19.862 | 15.315 |
| Median Django view elapsed, ms | 19.870 | 15.332 |
| Median Node 24.22.3 parse, ms | 3.89 | 1.69 |
| Estimated retained JS heap per parsed response, KiB | 642 | 267 |

One warmup per view then ten full / bounded / bounded / full blocks. Compression is
measured separately. JavaScript uses 10 warmups, then seven batches of 12 parses,
with heap deltas across explicit collections divided by 12. Heap figures are noisy.
The test run shared CPU with a Django suite. These are local observations only.

The script compares the whole bounded JSON to the full result filtered by path points,
including feed freshness flags. This checks today's contract for one box. It does
not guarantee visibility for segments with both endpoints outside the box, validate
panning or accessible navigation, or model the actual distribution of active trains.
The synthetic stop lists end after six stops. No timing threshold belongs in CI here.

## Reproduce offline

Run from the repository root with the Django dependencies and Node installed.
This exercises the view directly with fixed feed snapshots. No network, database,
browser, middleware or provider parsing is measured. Set the same zero tolerance
for both views (the detail level used at zoom 15+) to isolate filtering. The test
box is an example of the already padded coordinates sent by the client.

```sh
export CX32_DIR="$(mktemp -d)"
TIMETABLE_DOWNLOAD=0 DATABASE_URL='' OLD_DATABASE_URL='' python manage.py shell <<'PY'
import gzip, json, os, random, statistics
from pathlib import Path
from time import thread_time_ns, perf_counter_ns
from types import SimpleNamespace
from unittest.mock import patch
from django.test import RequestFactory
from myapp import arrivals, trains, transit

now = 1800000000
data = {f: dict(timestamp=now, trips=[], vehicles={})
        for f in arrivals.FEEDS if f not in arrivals.RAIL_FEEDS}
candidates = []
for route, patterns in transit.lines().items():
    if arrivals.FEED_FOR_ROUTE.get(route) not in data:
        continue
    for pattern in patterns:
        ids = pattern["stops"]
        for direction, stops in [(transit.NORTH, ids), (transit.SOUTH, ids[::-1])]:
            for i in range(1, len(stops)):
                candidates.append((route, direction, stops[i:i+6]))

for i, (route, direction, ids) in enumerate(random.Random(31).choices(candidates, k=600)):
    feed = data[arrivals.FEED_FOR_ROUTE[route]]
    stops = [(transit.station(s)["gtfs_stop_ids"][0], now+60+j*120, now+50+j*120)
             for j, s in enumerate(ids)]
    feed["trips"].append(dict(id=str(i), route=route, dir=direction,
                              stops=stops, last=stops[-1][0]))
    feed["vehicles"][str(i)] = {"at": now}

box = (40.70, -74.04, 40.81, -73.92)
queries = [{}, {"bbox": ",".join(map(str, box))}]
requests = [RequestFactory().get("/api/trains/", q) for q in queries]
samples = [[], []]
bodies = [None, None]
with patch.object(trains, "time", SimpleNamespace(time=lambda: now)), \
     patch.object(arrivals, "feed_data", new=data.__getitem__):
    for i in [0, 1] + [0, 1, 1, 0] * 10:
        start, cpu = perf_counter_ns(), thread_time_ns()
        response = trains.trains_api(requests[i])
        samples[i].append(((thread_time_ns()-cpu)/1e6, (perf_counter_ns()-start)/1e6))
        assert response.status_code == 200 and response["Cache-Control"] == "no-store"
        if bodies[i] is None:
            bodies[i] = response.content
        assert bodies[i] == response.content

full, bounded = map(json.loads, bodies)
assert len(full["trains"]) == 600
south, west, north, east = box
def visible(train):
    return any(south <= y <= north and west <= x <= east for y, x in train["path"])
assert {**full, "trains": list(filter(visible, full["trains"]))} == bounded
for i, raw in enumerate(bodies):
    (Path(os.environ["CX32_DIR"]) / str(i)).write_bytes(raw)
    print(i, len(json.loads(raw)["trains"]), len(raw), len(gzip.compress(raw, compresslevel=6)),
          [round(statistics.median(col), 3) for col in zip(*samples[i][1:])])
PY
node --expose-gc <<'JS'
const median = a => a.sort((a,b) => a-b)[Math.floor(a.length/2)];
for (const i of [0,1]) {
  const s = require("fs").readFileSync(process.env.CX32_DIR + "/" + i, "utf8");
  for (let n = 0; n < 10; n++) JSON.parse(s);
  const times = [], memory = [];
  for (let k = 0; k < 7; k++) {
    global.gc();
    const before = process.memoryUsage().heapUsed;
    let keep = [];
    for (let n = 0; n < 12; n++) {
      const start = performance.now();
      keep.push(JSON.parse(s));
      times.push(performance.now() - start);
    }
    global.gc();
    memory.push((process.memoryUsage().heapUsed - before) / keep.length);
    if (!keep[0].trains.length) throw Error("empty fixture");
    keep = null;
  }
  console.log(i, process.version, median(times), median(memory));
}
JS
```
