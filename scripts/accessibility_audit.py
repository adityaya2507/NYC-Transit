"""Accessibility data audit (CL-35): run from the repo root with `python scripts/accessibility_audit.py`.

Read-only: it prints what the station, entrance and elevator data say about every subway station the MTA
lists as fully accessible. No network.
"""
import os, sys, json, collections, django
sys.path.insert(0, os.getcwd()); os.environ.setdefault("DJANGO_SETTINGS_MODULE", "nyctransit.settings"); django.setup()
from myapp import transit as tr, accessibility as acc
cat = tr.catalog()["stations"]
elev = tr.load_elevators()
by_station = collections.defaultdict(list)
for eid, e in elev.items():
    for s in e["stations"]:
        by_station[s].append((eid, e))
subway = [s for s in cat if not tr.is_rail(s["lines"][0] if s["lines"] else "") and s["lines"]]
acc_st = [s for s in subway if tr.is_step_free(s["id"])]
print("subway stations", len(subway), "fully accessible", len(acc_st))
no_entrance = [s for s in acc_st if not acc.entrance_known(s["id"])]
print("\n1) accessible, no known step-free entrance:", len(no_entrance))
for s in no_entrance[:40]: print("   ", s["id"], s["name"], s["lines"], s["borough"])
print("\n2) accessible, some lines' platforms not reached by any listed elevator:")
gaps = []
for s in acc_st:
    es = by_station.get(s["id"], [])
    if not es:
        continue
    covered = set()
    for eid, e in es:
        # No line data: only a single-line station can say which platform it reaches; elsewhere it covers nothing.
        covered |= set(e["lines"] or (s["lines"] if len(s["lines"]) == 1 else ()))
    missing = set(s["lines"]) - covered
    if missing:
        gaps.append((s, sorted(missing), sorted(covered & set(s["lines"]))))
print("  ", len(gaps))
for s, m, c in gaps[:40]: print("   ", s["id"], s["name"], "lines", s["lines"], "no elevator for", m, "elevators for", c)
print("\n3) accessible, no elevator in the MTA list at all (outages can only match by name):", end=" ")
no_elev = [s for s in acc_st if s["id"] not in by_station]
print(len(no_elev))
for s in no_elev[:40]: print("   ", s["id"], s["name"], s["lines"])
print("\n4) outage name collisions (one outage name -> several stations with overlapping lines):")
names = acc._name_index(); coll = 0
for n, sts in names.items():
    if len(sts) > 1:
        lines = [set(x["lines"]) for x in sts]
        overlap = any(a & b for i, a in enumerate(lines) for b in lines[i+1:])
        if overlap:
            coll += 1; print("   ", n, [(x["id"], x["lines"]) for x in sts])
print("   total", coll)
print("\n5) stations not marked accessible but with a street elevator listed:")
cand = [s for s in subway if not tr.is_step_free(s["id"]) and tr.street_elevators(s["id"])]
print("  ", len(cand))
for s in cand[:30]: print("   ", s["id"], s["name"], s["lines"], s.get("accessibility"))
