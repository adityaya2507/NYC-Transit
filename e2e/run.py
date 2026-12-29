"""Real-browser checks, screenshots and timings for NYC Transit Hub.

Runs in CI (see .github/workflows/browser.yml) against a local server or the live site:

    python e2e/run.py --base https://nyc-transit-hub-bwtw.onrender.com --out e2e-out/live --label live
    python e2e/run.py --base http://127.0.0.1:8000 --out e2e-out/local --label local --strict

What it does, for every page in PAGES:
  * opens it in Chromium (desktop, tablet, phone; light and dark), WebKit and Firefox (phone),
  * waits until the page says it's ready (<body data-ready>) or 25 s pass,
  * records load timings, console errors, failed requests and whether a loading message
    was still showing at the end ("stuck"),
  * runs axe-core (WCAG 2.1 AA) on the desktop view,
  * saves a screenshot.
Then it runs scenarios (trip planning, step-free trip, station board, offline, slow 3G,
large text, reduced motion) and measures API latency. Everything goes into report.json and
summary.md. --strict makes the run fail on page errors, stuck loaders or serious axe issues.
"""
import argparse
import copy
import json
import os
import statistics
import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

PAGES = [
    ("home", "/"),
    ("plan", "/plan/"),
    ("status", "/lines/"),
    ("stations", "/stations/"),
    ("station", "/station/317/"),  # Times Sq-42 St (1 2 3)
    ("explore", "/map/"),
    ("stops", "/stops/"),
    ("profile", "/profile/"),
]
VIEWPORTS = {
    "desktop": {"viewport": {"width": 1440, "height": 900}},
    "tablet": {"viewport": {"width": 820, "height": 1180}, "has_touch": True},
    "phone": {"viewport": {"width": 390, "height": 844}, "is_mobile": True, "has_touch": True, "device_scale_factor": 2},
}
APIS = ["/api/health/", "/api/status/", "/api/map/", "/api/stations/", "/api/arrivals/?station=317",
        "/api/trains/", "/api/trip/?from=317&to=338", "/api/trip/?from=11&to=40&step_free=1"]
READY_TIMEOUT_MS = 25_000
BOARD_FIXTURE_MINUTES = (2, 7, 13)  # minutes until each fixture train on the station-board scenarios
LOADING_WORDS = ("Loading", "Checking the subway", "Finding")
# The site clips stray sideways overflow on phones as a safety net; measure without it.
UNCLIPPED_OVERFLOW = """() => {
  for (const n of [document.documentElement, document.body]) n.style.overflowX = 'visible';
  return document.documentElement.scrollWidth - window.innerWidth;
}"""
AXE_PATH = os.environ.get("AXE_PATH", "/tmp/axe/node_modules/axe-core/axe.min.js")


def api_timings(base):
    out = {}
    for path in APIS:
        times, sizes, codes = [], [], []
        for _ in range(3):
            t0 = time.perf_counter()
            try:
                with urllib.request.urlopen(base + path, timeout=60) as r:
                    body = r.read()
                    codes.append(r.status)
                    sizes.append(len(body))
            except Exception as err:  # noqa: BLE001 - recorded, not raised
                codes.append(str(err)[:80])
                sizes.append(0)
            times.append(round((time.perf_counter() - t0) * 1000))
        out[path] = {"ms": times, "median_ms": statistics.median(times), "bytes": max(sizes), "status": codes}
    return out


def wait_ready(page):
    t0 = time.perf_counter()
    try:
        page.wait_for_selector("body[data-ready]", timeout=READY_TIMEOUT_MS, state="attached")
        ready = True
    except Exception:  # older pages don't set data-ready: settle instead
        ready = False
    page.wait_for_timeout(800)
    return ready, round((time.perf_counter() - t0) * 1000)


def stuck_loading(page):
    """Visible loading messages left on screen after the page should be done."""
    return page.evaluate(
        """(words) => [...document.querySelectorAll('body *')].filter((n) => {
              if (n.children.length || !n.offsetParent) return false;
              const t = (n.textContent || '').trim();
              return t.length < 80 && words.some((w) => t.startsWith(w));
            }).map((n) => n.textContent.trim()).slice(0, 5)""",
        list(LOADING_WORDS),
    )


def nav_timing(page):
    return page.evaluate(
        """() => {
          const n = performance.getEntriesByType('navigation')[0] || {};
          const lcp = performance.getEntriesByType('largest-contentful-paint').pop();
          const res = performance.getEntriesByType('resource');
          return {ttfb: Math.round(n.responseStart || 0), dom: Math.round(n.domContentLoadedEventEnd || 0),
                  load: Math.round(n.loadEventEnd || 0), lcp: lcp ? Math.round(lcp.startTime) : null,
                  requests: res.length,
                  kb: Math.round(res.reduce((s, r) => s + (r.transferSize || 0), 0) / 1024)};
        }"""
    )


def run_axe(page):
    if not Path(AXE_PATH).exists():
        return None
    page.add_script_tag(path=AXE_PATH)
    result = page.evaluate(
        """async () => {
          const r = await axe.run(document, {runOnly: {type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21aa']}});
          return r.violations.map((v) => ({id: v.id, impact: v.impact, nodes: v.nodes.length,
                                           help: v.help, sample: v.nodes[0] && v.nodes[0].target.join(' ')}));
        }"""
    )
    return result


def visit(context, base, name, path, shot, label, axe=False):
    page = context.new_page()
    errors, failed = [], []
    page.on("console", lambda m: errors.append(m.text[:200]) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append("pageerror: " + str(e)[:200]))
    page.on("response", lambda r: failed.append(f"{r.status} {r.url[len(base):][:100]}")
            if r.status >= 400 and r.url.startswith(base) else None)
    t0 = time.perf_counter()
    status = None
    try:
        resp = page.goto(base + path, wait_until="load", timeout=90_000)
        status = resp.status if resp else None
    except Exception as err:  # noqa: BLE001
        errors.append(f"goto: {err}"[:200])
    load_ms = round((time.perf_counter() - t0) * 1000)
    ready, ready_ms = wait_ready(page)
    entry = {"page": name, "label": label, "status": status, "load_ms": load_ms, "ready": ready,
             "ready_ms": ready_ms, "timing": nav_timing(page), "stuck": stuck_loading(page),
             "console_errors": errors[:10], "failed_requests": failed[:10]}
    entry["h1"] = page.evaluate("() => (document.querySelector('h1')||{}).textContent || null")
    overflow = page.evaluate(UNCLIPPED_OVERFLOW)
    entry["horizontal_overflow_px"] = max(0, overflow)
    if overflow > 1:
        entry["overflow_by"] = page.evaluate("""() => [...document.querySelectorAll('body *')]
          .filter((e) => e.getBoundingClientRect().right > innerWidth + 1 && e.getBoundingClientRect().width > 0)
          .slice(-4).map((e) => `${e.tagName.toLowerCase()}.${String(e.className).split(' ')[0]} ${Math.round(e.getBoundingClientRect().right)}`)""")
    if axe:
        entry["axe"] = run_axe(page)
    page.screenshot(path=shot, full_page=name not in ("explore", "plan"))
    page.close()
    return entry


def scenarios(browser, base, out):
    """User journeys with assertions. Each returns {"name", "ok", "detail"}."""
    results = []

    def scenario(name, fn, **ctx):
        context = browser.new_context(**{**VIEWPORTS["phone"], **ctx})
        page = context.new_page()
        t0 = time.perf_counter()
        try:
            detail = fn(page)
            ok = True
        except Exception as err:  # noqa: BLE001
            detail, ok = str(err)[:300], False
        try:
            page.screenshot(path=str(out / f"scenario-{name}.png"))
        except Exception:  # noqa: BLE001
            pass
        results.append({"name": name, "ok": ok, "ms": round((time.perf_counter() - t0) * 1000), "detail": detail})
        context.close()

    def trip(page):
        page.goto(base + "/plan/?from=317&to=338", wait_until="load")
        cards = page.locator("#trip-results .trip-option-open")
        cards.first.wait_for(timeout=30_000)
        assert not page.locator(".trip-steps, .route-summary").count()
        others = cards.count() - 1
        cards.first.click()
        page.wait_for_selector(".route-summary", timeout=30_000)
        first = page.locator(".route-summary").first.inner_text()
        assert "min" in first, first
        assert page.locator(".route-summary #trip-start").is_visible(), "Start navigation is not on the route summary"
        steps = page.locator(".trip-steps > .trip-step").count()
        assert steps >= 2, f"journey timeline has {steps} steps"
        page.locator("#trip-results > button").first.click()
        assert cards.count() == others + 1
        assert not page.locator(".trip-steps").count()
        if others:
            cards.nth(1).click()
            assert page.locator(".route-summary #trip-start").is_visible()
        return f"chosen + {others} other ways; {steps} steps; summary: {' '.join(first.split())[:120]}"

    def trip_typical(page):
        # P0 (Account 3, #3 8126209493): with typical times (timed: false, before the timetable loads after a
        # wake) and 2+ options, /plan/ threw in tradeoffText and hung on "Finding the best way...". The real
        # answer is turned into a typical-times one: no clock times, a list of minutes until the next trains.
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))

        def typical(route):
            data = route.fetch().json()
            options = data.get("options") or []
            if len(options) == 1:  # late at night the real answer can have one way only: give the page a second
                second = copy.deepcopy(options[0])  # (the scenario tests the comparison path, not the planner)
                second["minutes"] = (second.get("minutes") or 0) + 7
                options.append(second)
                data["options"] = options
            for option in options:
                option.pop("leave_at", None)
                option.pop("arrive_at", None)
                option["departures"] = [2, 9, 16]
            data["timed"] = False
            route.fulfill(json=data)
        page.route("**/api/trip/**", typical)
        page.goto(base + "/plan/?from=317&to=338", wait_until="load")
        # Compare first (#232): the options come as cards side by side; directions open when one is picked.
        cards = page.locator("#trip-results .trip-option-open")
        cards.first.wait_for(timeout=30_000)
        others = cards.count() - 1
        assert others >= 1, "only one option, so the comparison path wasn't exercised"
        page.wait_for_timeout(500)
        assert not errors, errors
        finding = page.locator("text=Finding the best way").count()
        assert finding == 0 or not page.locator("text=Finding the best way").first.is_visible(), "still finding"
        cards.nth(1).click()
        page.wait_for_selector(".route-summary", timeout=30_000)
        page.wait_for_timeout(300)
        assert not errors, errors
        return f"typical times: {others + 1} options compared, one opened, no page errors"

    def step_free(page):
        r = page.request.get(base + "/api/trip/?from=11&to=40&step_free=1")
        data = r.json()
        assert data.get("options"), data
        stations = json.load(open(Path(__file__).resolve().parents[1] / "myapp/data/stations.json"))
        stations = stations["stations"] if isinstance(stations, dict) else stations
        ada = {s["id"]: s["accessibility"] for s in stations}
        bad = []
        for option in data["options"]:
            for leg in option.get("legs", []):
                if leg.get("kind") == "ride":
                    for end in (leg.get("from"), leg.get("to")):
                        sid = end.get("id") if isinstance(end, dict) else end
                        if sid in ada and ada[sid] != "ADA accessible":
                            bad.append(sid)
        assert not bad, f"step-free trip uses non-accessible stations {bad}"
        return f"{len(data['options'])} step-free options, all boarding/alighting stations accessible"

    BIKE_TRIP = {  # a valid /api/bike-trip/ answer, so the scenario doesn't depend on Citi Bike's live feed
        "ok": True, "minutes": 17, "estimated": True,
        "legs": [{"kind": "walk", "minutes": 2}, {"kind": "ride", "minutes": 12, "estimated": True}, {"kind": "walk", "minutes": 3}],
        "start_dock": {"name": "W 42 St & 8 Ave", "bikes": 4, "ebikes": 1, "classic": 3, "age_seconds": 60},
        "end_dock": {"name": "W 23 St & 8 Ave", "docks": 7, "age_seconds": 120},
        "price": {"single_ride": 4.99, "includes_minutes": 30, "overage_per_min": 0.41, "over_minutes": 0,
                  "in_total": False, "ebike_only": False, "ebikes_here": True},
        "attribution": "Data: Citi Bike", "license_url": "https://ride.citibikenyc.com/data-sharing-policy",
    }

    def bike_step_free(page):
        # Account 3 on #45: a step-free search showed the Citi Bike card. Not on the first render, and not when
        # the bike answer arrives after step-free is switched on; an ordinary search still gets it.
        asked, held = [], []
        page.route("**/api/bike-trip/**", lambda route: (asked.append(route.request.url), held.append(route)) and None)
        cards = page.locator("#trip-results .trip-option-open")

        def release():
            while held:
                held.pop().fulfill(json=BIKE_TRIP)

        page.goto(base + "/plan/?from=317&to=338&step_free=1", wait_until="load")
        cards.first.wait_for(timeout=30_000)
        page.wait_for_timeout(1000)
        release()
        page.wait_for_timeout(1000)
        assert page.locator(".bike-option").count() == 0, "bike card on a step-free search"
        assert not asked, "a step-free search asked for a bike trip"
        page.goto(base + "/plan/?from=317&to=338&step_free=0", wait_until="load")
        cards.first.wait_for(timeout=30_000)
        page.wait_for_timeout(500)
        assert held, "an ordinary search didn't ask for a bike trip"
        release()
        page.locator(".bike-option").wait_for(timeout=5_000)
        page.goto(base + "/plan/?from=317&to=338&step_free=0", wait_until="load")
        cards.first.wait_for(timeout=30_000)
        page.wait_for_timeout(500)
        assert held, "no bike request to hold"
        late, held[:] = list(held), []  # every bike answer still on its way when step-free goes on
        before = len(asked)
        # the checkbox sits in the collapsed trip options on a phone: switch it as the page's change handler sees it
        page.evaluate("() => { const box = document.getElementById('trip-step-free'); box.checked = true;"
                      " box.dispatchEvent(new Event('change', { bubbles: true })); }")
        cards.first.wait_for(timeout=30_000)
        page.wait_for_timeout(500)
        for route in late:
            route.fulfill(json=BIKE_TRIP)
        page.wait_for_timeout(1500)
        assert page.locator(".bike-option").count() == 0, "bike card after step-free was switched on"
        assert len(asked) == before, "the step-free search asked for a bike trip"
        release()
        return "no card and no request on a step-free search; card on an ordinary one; none after step-free mid-request"

    def arrivals_fixture(available):
        """A fresh /api/arrivals/ answer for Times Sq-42 St, so the board scenarios don't depend on the MTA's
        live 1/2/3 feed (on 28 Dec it froze for over an hour and the honest "unavailable" card failed the run)."""
        now = int(time.time())
        trains = {
            "N": [{"route": "1", "toward": "Van Cortlandt Park-242 St", "minutes": m, "at": now + m * 60}
                  for m in BOARD_FIXTURE_MINUTES],
            "S": [{"route": "2", "toward": "Flatbush Av-Brooklyn College", "minutes": m, "at": now + m * 60}
                  for m in BOARD_FIXTURE_MINUTES],
        }
        return {"arrivals": trains if available else {"N": [], "S": []}, "updated": now,
                "complete": available, "available": available,
                "station": {"id": "317", "name": "Times Sq-42 St"}}

    def board(page):
        page.route("**/api/arrivals/**", lambda route: route.fulfill(json=arrivals_fixture(True)))
        page.goto(base + "/station/317/", wait_until="load")
        page.wait_for_selector("#arrivals .board-row", timeout=30_000)
        rows = page.locator("#arrivals .board-row").count()
        assert rows == 2 * len(BOARD_FIXTURE_MINUTES), f"{rows} board rows"
        assert page.locator("#arrivals .card-error").count() == 0, "unavailable card shown with live trains"
        return " ".join(page.locator("#arrivals .board-row").first.inner_text().split())[:120]

    def board_unavailable(page):
        # The live feed answered but is too old to use (available: false): the board says so and offers Retry,
        # and shows no trains rather than stale ones.
        page.route("**/api/arrivals/**", lambda route: route.fulfill(json=arrivals_fixture(False)))
        page.goto(base + "/station/317/", wait_until="load")
        page.wait_for_selector("#arrivals .card-error", timeout=30_000)
        assert page.locator("#arrivals .card-error button").count() == 1, "no Retry button on the unavailable card"
        assert page.locator("#arrivals .board-row").count() == 0, "board rows shown while arrivals are unavailable"
        return " ".join(page.locator("#arrivals .card-error").inner_text().split())[:120]

    def offline(page):
        page.goto(base + "/", wait_until="load")
        page.wait_for_timeout(2500)  # the service worker installs and saves the app
        page.context.set_offline(True)
        try:
            page.goto(base + "/lines/", wait_until="load", timeout=20_000)
        except Exception as err:  # noqa: BLE001
            if "WebKit" in str(err) or "internal error" in str(err):
                return "skipped: WebKit's test driver can't load pages while offline"
            raise
        page.wait_for_timeout(4000)
        text = page.inner_text("body")
        assert "offline" in text.lower() or "saved" in text.lower() or "cached" in text.lower(), text[:300]
        return "offline notice shown"

    def large_text(page):
        page.goto(base + "/", wait_until="load")
        page.evaluate("() => localStorage.setItem('nyc-transit-a11y', JSON.stringify({text: 'larger', contrast: true}))")
        page.reload(wait_until="load")
        page.wait_for_timeout(2500)
        overflow = page.evaluate(UNCLIPPED_OVERFLOW)
        if overflow > 1:
            culprits = page.evaluate("""() => [...document.querySelectorAll('body *')]
              .filter((e) => e.getBoundingClientRect().right > innerWidth + 1 && e.getBoundingClientRect().width > 0)
              .slice(-4).map((e) => `${e.tagName.toLowerCase()}.${String(e.className).split(' ')[0]} ${Math.round(e.getBoundingClientRect().right)}`)""")
            raise AssertionError(f"horizontal overflow {overflow}px at larger text: {culprits}")
        return "no horizontal overflow at larger text + high contrast"

    def slow(page):
        cdp = page.context.new_cdp_session(page)
        cdp.send("Network.enable")
        cdp.send("Network.emulateNetworkConditions", {"offline": False, "latency": 400,
                 "downloadThroughput": 400 * 1024 / 8, "uploadThroughput": 400 * 1024 / 8})
        t0 = time.perf_counter()
        page.goto(base + "/", wait_until="load", timeout=120_000)
        load = round((time.perf_counter() - t0) * 1000)
        ready, ready_ms = wait_ready(page)
        stuck = stuck_loading(page)
        assert not stuck, f"still loading after slow 3G: {stuck}"
        return f"slow 3G: load {load} ms, ready={ready} after {ready_ms} ms"

    def map_layers(page):
        page.goto(base + "/map/", wait_until="load")
        wait_ready(page)
        page.evaluate("() => document.getElementById('layer-ferry').click()")  # the panel may be folded away on a phone
        page.wait_for_selector(".ferry-pin", state="attached", timeout=10_000)
        pins = page.locator(".ferry-pin").count()
        assert pins == 2, f"{pins} ferry terminals"
        page.reload(wait_until="load")
        page.wait_for_selector(".ferry-pin", state="attached", timeout=15_000)  # the choice is remembered
        legend = page.evaluate("() => document.getElementById('map-legend').textContent")
        assert "Ferry" in legend and "Bus part" in legend, legend[:200]
        return f"ferry layer: {pins} terminals, kept after reload; legend has walk/bus/ferry/entrance rows"

    def update_notice(page):
        page.goto(base + "/", wait_until="load")
        page.wait_for_timeout(2500)  # the service worker installs
        page.reload(wait_until="load")  # now a worker controls the page
        page.wait_for_timeout(1000)
        if not page.evaluate("() => !!navigator.serviceWorker?.controller"):
            return "skipped: no service worker control in this browser"
        assert page.locator("#update-banner").count() == 0, "update notice shown without an update"
        page.evaluate("() => navigator.serviceWorker.dispatchEvent(new Event('controllerchange'))")
        page.wait_for_selector("#update-banner", timeout=5000)
        text = page.locator("#update-banner").inner_text()
        page.locator("#update-banner .text-btn").click()
        assert page.locator("#update-banner").count() == 0, "Later didn't dismiss"
        return " ".join(text.split())

    scenario("trip", trip)
    scenario("trip-typical", trip_typical)
    scenario("update-notice", update_notice)
    scenario("map-layers", map_layers)
    scenario("step-free", step_free)
    scenario("bike-step-free", bike_step_free)
    scenario("station-board", board)
    scenario("station-board-unavailable", board_unavailable)
    scenario("offline", offline)
    scenario("large-text", large_text)
    if browser.browser_type.name == "chromium":
        scenario("slow-3g", slow)
    scenario("reduced-motion-dark", lambda p: (p.goto(base + "/map/", wait_until="load"), p.wait_for_timeout(3000), "ok")[2],
             reduced_motion="reduce", color_scheme="dark")
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--label", default="run")
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--quick", action="store_true", help="chromium desktop + phone only")
    args = ap.parse_args()
    base = args.base.rstrip("/")
    out = Path(args.out)
    (out / "shots").mkdir(parents=True, exist_ok=True)

    # Wake the server (Render's free plan sleeps) and time it.
    t0 = time.perf_counter()
    try:
        urllib.request.urlopen(base + "/api/health/", timeout=120).read()
    except Exception as err:  # noqa: BLE001
        print("health failed:", err)
    report = {"base": base, "label": args.label, "first_request_ms": round((time.perf_counter() - t0) * 1000),
              "api": api_timings(base), "pages": [], "scenarios": {}}

    with sync_playwright() as pw:
        plan = [("chromium", "desktop", "light", True), ("chromium", "phone", "light", False),
                ("chromium", "desktop", "dark", False), ("chromium", "phone", "dark", False)]
        if not args.quick:
            plan += [("chromium", "tablet", "light", False), ("webkit", "phone", "light", False),
                     ("firefox", "desktop", "light", False)]
        browsers = {}
        for engine, vp, scheme, axe in plan:
            if engine not in browsers:
                browsers[engine] = getattr(pw, engine).launch()
            context = browsers[engine].new_context(**VIEWPORTS[vp], color_scheme=scheme)
            for name, path in PAGES:
                shot = str(out / "shots" / f"{name}-{engine}-{vp}-{scheme}.png")
                entry = visit(context, base, name, path, shot, args.label, axe=axe)
                entry.update(engine=engine, viewport=vp, scheme=scheme)
                report["pages"].append(entry)
                print(f"{engine:8} {vp:7} {scheme:5} {name:9} status={entry['status']} ready={entry['ready']} "
                      f"{entry['ready_ms']}ms errors={len(entry['console_errors'])} stuck={entry['stuck']}")
            context.close()
        for engine in ("chromium",) if args.quick else ("chromium", "webkit"):
            if engine not in browsers:
                browsers[engine] = getattr(pw, engine).launch()
            sdir = out / f"scenarios-{engine}"
            sdir.mkdir(exist_ok=True)
            report["scenarios"][engine] = scenarios(browsers[engine], base, sdir)
        for b in browsers.values():
            b.close()

    (out / "report.json").write_text(json.dumps(report, indent=2))
    summary = summarize(report)
    (out / "summary.md").write_text(summary)
    print(summary)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as fh:
            fh.write(summary + "\n")
    if args.strict:
        problems = [p for p in report["pages"] if p["status"] != 200 or p["stuck"] or
                    any("pageerror" in e or "Content Security Policy" in e or "Content-Security-Policy" in e for e in p["console_errors"])
                    or p["horizontal_overflow_px"] > 1]
        serious = [(p["page"], v["id"]) for p in report["pages"] for v in (p.get("axe") or [])
                   if v["impact"] in ("serious", "critical")]
        failed_scenarios = [s["name"] for runs in report["scenarios"].values() for s in runs if not s["ok"]]
        if problems or serious or failed_scenarios:
            print("STRICT FAIL:", json.dumps({"pages": [(p["page"], p["engine"], p["viewport"]) for p in problems],
                                              "axe": serious, "scenarios": failed_scenarios}))
            sys.exit(1)


def summarize(r):
    lines = [f"## Browser run: {r['label']} ({r['base']})", "",
             f"First request (wakes the server): {r['first_request_ms']} ms", "",
             "| API | median ms | runs ms | KB | status |", "|---|---|---|---|---|"]
    for path, a in r["api"].items():
        lines.append(f"| `{path}` | {a['median_ms']} | {a['ms']} | {a['bytes'] // 1024} | {a['status'][0]} |")
    lines += ["", "| page | engine | view | scheme | status | ready | ready ms | LCP ms | KB | errors | stuck | overflow | axe (serious+) |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for p in r["pages"]:
        axe = p.get("axe")
        axe_txt = "" if axe is None else str(sum(1 for v in axe if v["impact"] in ("serious", "critical"))) + \
            (" (" + ", ".join(sorted({v["id"] for v in axe if v["impact"] in ("serious", "critical")})) + ")" if axe else "")
        lines.append(f"| {p['page']} | {p['engine']} | {p['viewport']} | {p['scheme']} | {p['status']} | {p['ready']} | "
                     f"{p['ready_ms']} | {p['timing'].get('lcp')} | {p['timing'].get('kb')} | {len(p['console_errors'])} | "
                     f"{'; '.join(p['stuck'])[:40]} | {p['horizontal_overflow_px']} | {axe_txt} |")
    lines += ["", "| scenario | engine | ok | ms | detail |", "|---|---|---|---|---|"]
    for engine, runs in r["scenarios"].items():
        for s in runs:
            lines.append(f"| {s['name']} | {engine} | {'✅' if s['ok'] else '❌'} | {s['ms']} | {str(s['detail'])[:160].replace('|', '/')} |")
    axe = sorted({(p["page"], v["id"], v["impact"], v.get("sample") or "", v["help"]) for p in r["pages"] for v in (p.get("axe") or [])})
    if axe:
        lines += ["", "Accessibility (axe) findings:", *[f"- {pg}: **{i}** ({imp}) {h} — `{sm}`" for pg, i, imp, sm, h in axe]]
    over = [(p["page"], p["engine"], p["viewport"], p["horizontal_overflow_px"], p.get("overflow_by")) for p in r["pages"] if p["horizontal_overflow_px"] > 1]
    if over:
        lines += ["", "Horizontal overflow:", *[f"- {a} {b} {c}: {d}px — {e}" for a, b, c, d, e in over]]
    errs = sorted({e for p in r["pages"] for e in p["console_errors"]})
    if errs:
        lines += ["", "Console errors seen:", *[f"- `{e}`" for e in errs[:25]]]
    return "\n".join(lines)


if __name__ == "__main__":
    main()
