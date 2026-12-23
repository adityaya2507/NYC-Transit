"""IN-11: the current map (/map/, Leaflet + raster tiles) against the MapLibre + OpenFreeMap prototype.

    python e2e/bench_map.py --base http://127.0.0.1:8000 --runs 3

For each page and run (fresh browser context, Chromium, desktop and phone, no cache): time until the
page says it's ready (<body data-ready>), bytes and requests transferred, tile bytes, JS heap, and
console errors. Writes a Markdown table to stdout and the GitHub job summary. Measures; decides nothing.
"""
import argparse
import os
import statistics

from playwright.sync_api import sync_playwright

PAGES = {"leaflet (/map/)": "/map/", "maplibre prototype": "/prototype/maplibre/"}
VIEWPORTS = {"desktop": {"width": 1366, "height": 860}, "phone": {"width": 390, "height": 844}}
TILE_HOSTS = ("tile.openstreetmap.org", "tiles.openfreemap.org")


def one(browser, url, viewport):
    context = browser.new_context(viewport=viewport)
    page = context.new_page()
    sizes, errors = {"all": 0, "tiles": 0, "requests": 0}, []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)

    def finished(request):
        try:
            size = request.sizes()["responseBodySize"]
        except Exception:  # noqa: BLE001
            size = 0
        sizes["all"] += size
        sizes["requests"] += 1
        if any(h in request.url for h in TILE_HOSTS):
            sizes["tiles"] += size
    page.on("requestfinished", finished)
    page.goto(url, wait_until="domcontentloaded")
    try:
        page.wait_for_selector("body[data-ready]", timeout=30000)
        ready = page.evaluate("performance.now()")
    except Exception:  # noqa: BLE001
        ready = None
    page.wait_for_timeout(1500)  # let late tiles land, so bytes are comparable
    heap = page.evaluate("performance.memory ? performance.memory.usedJSHeapSize : null")
    context.close()
    return {"ready_ms": ready, "kb": sizes["all"] / 1024, "tile_kb": sizes["tiles"] / 1024, "requests": sizes["requests"],
            "heap_mb": heap / 1048576 if heap else None, "errors": len(errors)}


def med(values):
    values = [v for v in values if v is not None]
    return statistics.median(values) if values else None


def fmt(v, digits=0):
    return "—" if v is None else f"{v:,.{digits}f}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8000")
    ap.add_argument("--runs", type=int, default=3)
    args = ap.parse_args()
    rows = ["| Page | Viewport | Ready (ms, median) | Transferred (KB) | Tiles (KB) | Requests | JS heap (MB) | Console errors |",
            "|---|---|---|---|---|---|---|---|"]
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for label, path in PAGES.items():
            for vp_name, vp in VIEWPORTS.items():
                runs = [one(browser, args.base + path, vp) for _ in range(args.runs)]
                rows.append(f"| {label} | {vp_name} | {fmt(med([r['ready_ms'] for r in runs]))} | {fmt(med([r['kb'] for r in runs]))} | "
                            f"{fmt(med([r['tile_kb'] for r in runs]))} | {fmt(med([r['requests'] for r in runs]))} | "
                            f"{fmt(med([r['heap_mb'] for r in runs]), 1)} | {max(r['errors'] for r in runs)} |")
        browser.close()
    text = f"### Map benchmark ({args.runs} runs each, Chromium, cold cache)\n\n" + "\n".join(rows) + "\n"
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(text)


if __name__ == "__main__":
    main()
