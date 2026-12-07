"""Print a Markdown table of Lighthouse results (tolerates failed runs)."""
import glob
import json
import os
import sys

folder = sys.argv[1]
print("\n### Lighthouse (mobile, simulated slow 4G)\n")
print("| page | perf | a11y | best practices | SEO | FCP | LCP | TBT | CLS |")
print("|---|---|---|---|---|---|---|---|---|")
for path in sorted(glob.glob(os.path.join(folder, "*.json"))):
    try:
        r = json.load(open(path))
    except Exception:  # noqa: BLE001
        continue
    cats, audits = r.get("categories", {}), r.get("audits", {})
    score = lambda k: "–" if (cats.get(k) or {}).get("score") is None else round(cats[k]["score"] * 100)
    value = lambda k: (audits.get(k) or {}).get("displayValue", "–")
    err = (r.get("runtimeError") or {}).get("code")
    print(f"| {os.path.basename(path)[:-5]} | {score('performance')} | {score('accessibility')} | {score('best-practices')} | "
          f"{score('seo')} | {value('first-contentful-paint')} | {value('largest-contentful-paint')} | "
          f"{value('total-blocking-time')} | {value('cumulative-layout-shift')} |" + (f" ({err})" if err else ""))

print("\nWhat moved (layout shifts) and the largest paint, per page:\n")
for path in sorted(glob.glob(os.path.join(folder, "*.json"))):
    try:
        audits = json.load(open(path)).get("audits", {})
    except Exception:  # noqa: BLE001
        continue
    name = os.path.basename(path)[:-5]
    for key in ("layout-shifts", "layout-shift-elements"):
        items = ((audits.get(key) or {}).get("details") or {}).get("items") or []
        for item in items[:4]:
            node = item.get("node") or {}
            print(f"- {name}: shift {round(item.get('score', 0), 3)} `{node.get('selector', '')}` {node.get('snippet', '')[:90]}")
        if items:
            break
    lcp = ((audits.get("largest-contentful-paint-element") or {}).get("details") or {}).get("items") or []
    for item in lcp[:1]:
        for sub in (item.get("items") or [item])[:1]:
            node = sub.get("node") or {}
            print(f"- {name}: LCP element `{node.get('selector', '')}` {node.get('snippet', '')[:90]}")
