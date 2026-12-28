"""Navigation reliability simulations: a headless phone browser with a fake clock and fake GPS,
against the real pages and scripts. The trip, walking-route and arrival answers are fixed test data
(so the checks don't depend on the timetable or OpenStreetMap). These are SIMULATIONS, not
real-world tests: real GPS underground, real tall-building drift and real phones are not covered.

    python e2e/nav_sim.py http://127.0.0.1:8000     # exits 1 if any check fails
"""
import json, os, sys, time
from urllib.parse import parse_qs, urlparse
from playwright.sync_api import sync_playwright

base = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
S = (40.7560, -73.9870); E = (40.7578, -73.9850)
WALK = f"{base}/plan/?from_lat={S[0]}&from_lon={S[1]}&from_name=Start%20corner&to_lat={E[0]}&to_lon={E[1]}&to_name=Bryant%20Park&travel=walk"
results = {}
A = {"id": "317", "name": "Times Sq-42 St", "lat": 40.75529, "lon": -73.98760}
B = {"id": "338", "name": "Atlantic Av-Barclays Ctr", "lat": 40.68446, "lon": -73.97689}


def fake_walk(route):
    q = parse_qs(urlparse(route.request.url).query)
    fa = [float(x) for x in q["from"][0].split(",")]; ta = [float(x) for x in q["to"][0].split(",")]
    mid = [fa[0], ta[1]]
    route.fulfill(json={"estimated": False, "source": "osrm", "distance_m": 310, "duration_s": 250, "geometry": [fa, mid, ta],
                        "steps": [{"type": "depart", "modifier": "", "name": "West 44th Street", "distance_m": 120, "duration_s": 95, "at": fa},
                                  {"type": "turn", "modifier": "right", "name": "7th Avenue", "distance_m": 190, "duration_s": 155, "at": mid},
                                  {"type": "arrive", "modifier": "", "name": "", "distance_m": 0, "duration_s": 0, "at": ta}]})


def fake_trip(route, mode="subway", typical=False):
    t0 = int(time.time()) + 240
    def opt(line, mins, label):
        ride = {"kind": "ride", "route": line, "mode": mode, "also": [], "direction": "S", "toward": ["Jamaica" if mode == "bus" else "Flatbush Av"],
                "from": {"id": A["id"], "name": A["name"]}, "to": {"id": B["id"], "name": B["name"]},
                "stops": [{"id": A["id"], "name": A["name"], "min": 0, "time": t0}, {"id": B["id"], "name": B["name"], "min": mins - 4, "time": t0 + (mins - 4) * 60}],
                "minutes": mins - 4, "depart": t0, "arrive": t0 + (mins - 4) * 60, "live": False, "shape": [[A["lat"], A["lon"]], [B["lat"], B["lon"]]]}
        return {"minutes": mins, "labels": [label], "leave_at": t0, "arrive_at": t0 + mins * 60, "transfers": 0, "walk_m": 120, "live": False,
                "legs": [{"kind": "walk", "from": {"id": None, "name": "Start", "lat": A["lat"] + 0.002, "lon": A["lon"] - 0.002}, "to": {"id": A["id"], "name": A["name"], "lat": A["lat"], "lon": A["lon"]}, "minutes": 4,
                          "entrance": {"kind": "elevator", "corner": "NW", "streets": "7th Ave & 42nd St", "lat": A["lat"] + 0.0003, "lon": A["lon"] - 0.0002}},
                         ride,
                         {"kind": "walk", "from": {"id": B["id"], "name": B["name"], "lat": B["lat"], "lon": B["lon"]}, "to": {"id": None, "name": "Barclays Center", "lat": B["lat"] - 0.0015, "lon": B["lon"] + 0.001}, "minutes": 3, "final": True}]}
    line = "Q43" if mode == "bus" else "2"
    options = [opt(line, 24, "fastest"), opt(line, 27, "fewest_transfers")]
    if typical:
        for option in options:
            option.pop("leave_at")
            option.pop("arrive_at")
    route.fulfill(json={"options": options, "timed": not typical, "basis": "typical" if typical else "timetable", "fare": 3.0,
                        "live_feeds": 8, "live_missing": 0, "from": {"id": A["id"], "name": A["name"]}, "to": {"id": B["id"], "name": B["name"]}})


def fake_connection(route):
    """The same trip, then a change to an R that leaves 5 minutes after you arrive (2 of them to change trains)."""
    fake = {}
    fake_trip(type("Capture", (), {"fulfill": staticmethod(lambda json: fake.update(json))}))
    for option in fake["options"]:
        first, last = option["legs"][1], option["legs"][2]
        depart = first["arrive"] + 300
        ride = {**first, "route": "R", "from": first["to"], "to": {"id": "33", "name": "36 St"}, "depart": depart, "arrive": depart + 600, "minutes": 10,
                "stops": [{**first["stops"][1], "time": depart}, {"id": "33", "name": "36 St", "min": 10, "time": depart + 600}]}
        change = {"kind": "transfer", "at": first["to"], "minutes": 5, "change_minutes": 2, "how": "other_platform"}
        option["legs"] = [option["legs"][0], first, change, ride, last]
        option["arrive_at"] = ride["arrive"] + 180
    route.fulfill(json=fake)


def fake_arrivals(route):
    now = int(time.time())
    route.fulfill(json={"arrivals": {"N": [], "S": [{"route": "2", "toward": "Brooklyn", "minutes": 3, "at": now + 180}]},
                        "updated": now, "available": True, "complete": True, "station": {"id": A["id"], "name": A["name"]}})


# A speech engine that behaves like the browser's: one sentence at a time, cancel() cuts off the
# current one and drops the rest. window.nycSpoken: what was said to the end; nycCut: what was cut off.
FAKE_SPEECH = """
(() => {
  const heard = [], cut = [];
  let queue = [], timer = null;
  const synth = {
    get speaking() { return queue.length > 0; }, pending: false, paused: false,
    getVoices: () => [], resume() {}, pause() {},
    speak(u) { queue.push(u); if (timer === null) this._go(); },
    _go() {
      const u = queue[0]; if (!u) return;
      timer = setTimeout(() => { timer = null; queue.shift(); heard.push(u.text); u.onend && u.onend(); if (timer === null) this._go(); }, 1500 + 60 * u.text.length);
    },
    cancel() { clearTimeout(timer); timer = null; cut.push(...queue.map((u) => u.text)); queue = []; },
  };
  class Utterance { constructor(text) { this.text = text; } }
  Object.defineProperty(window, "speechSynthesis", { value: synth, configurable: true });
  window.SpeechSynthesisUtterance = Utterance;
  window.nycSpoken = heard; window.nycCut = cut;
})();
"""


def spoken(pg):
    return pg.evaluate("() => ({heard: [...window.nycSpoken], cut: [...window.nycCut]})")


def mock(pg, mode="subway"):
    pg.route("**/api/walk/**", fake_walk)
    pg.route("**/api/trip/**", lambda r: fake_trip(r, mode))
    pg.route("**/api/arrivals/**", fake_arrivals)

def check(name, ok, detail=""):
    results[name] = bool(ok)
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail else ""))


def banner(pg):
    return pg.locator(".nav-banner").inner_text().replace("\n", " / ")


def state(pg):
    return pg.evaluate("() => { const s = window.nycNavState?.(); return s ? {index: s.index, verified: s.verified, problem: s.routeProblem, n: s.route?.geometry?.length, first: s.route?.geometry?.[0], estimated: !!s.route?.estimated} : null; }")


def start_walk(pg):
    pg.goto(WALK); pg.wait_for_selector("body[data-ready]", timeout=15000); pg.wait_for_timeout(1500)
    pg.locator("#trip-results .trip-option-open").first.click(); pg.wait_for_selector(".route-summary #trip-start", timeout=15000); pg.wait_for_timeout(800)
    pg.locator("#trip-start").click(); pg.wait_for_timeout(1500)


# A phone stamps each fix with its own clock. Playwright's fake clock doesn't reach the geolocation override (it
# stamps real time), so stamp fixes from the page's clock, window.__fixDelayMs earlier: a callback that arrives late.
FIX_TIMES_JS = """(() => {
  const g = navigator.geolocation; if (!g) return;
  const wrap = (cb) => (p) => cb({ coords: p.coords, timestamp: Date.now() - (window.__fixDelayMs || 0) });
  const watch = g.watchPosition.bind(g), once = g.getCurrentPosition.bind(g);
  g.watchPosition = (ok, err, o) => watch(wrap(ok), err, o);
  g.getCurrentPosition = (ok, err, o) => once(wrap(ok), err, o);
})();"""


def step_to(pg, ctx, lat, lon, ms=9000, acc=8):
    pg.clock.fast_forward(ms); ctx.set_geolocation({"latitude": lat, "longitude": lon, "accuracy": acc}); pg.wait_for_timeout(500)


with sync_playwright() as p:
    chrome = os.environ.get("CHROME_PATH")
    b = p.chromium.launch(**({"executable_path": chrome} if chrome else {}))

    def new_ctx(perm=True, at=S):
        c = b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, service_workers="block",
                          geolocation={"latitude": at[0], "longitude": at[1], "accuracy": 8}, permissions=["geolocation"] if perm else [])
        c.add_init_script(FIX_TIMES_JS)
        return c

    # Without the timetable, two routes used to leave the planner stuck on placeholders.
    ctx = new_ctx()
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.route("**/api/trip/**", lambda route: fake_trip(route, typical=True))
    pg.route("**/api/arrivals/**", fake_arrivals)
    pg.route("**/api/walk/**", fake_walk)
    pg.goto(base + "/plan/?from=317&to=338")
    cards = pg.locator("#trip-results .trip-option-open")
    cards.nth(1).wait_for(timeout=15000)
    check("typical routes are comparable before selecting", not pg.locator("#trip-results .skeleton, .trip-steps").count())
    cards.nth(1).click()
    pg.locator(".route-summary #trip-start").wait_for(timeout=15000)
    pg.locator("#trip-results > button").first.click()
    check("all options restores typical routes", cards.count() >= 2 and not pg.locator(".trip-steps").count())
    check("no errors comparing typical routes", not errs, "; ".join(errs[:2]))
    ctx.close()

    # 1. Wrong turn while the walking router is down: keep the checked route, say so, never a straight line.
    ctx = new_ctx(); pg = ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    mock(pg); pg.clock.install(); start_walk(pg)
    check("walk starts on a checked street route", state(pg)["verified"])
    pg.locator(".nav-steps summary").first.click()
    turns = pg.locator(".nav-turn-list li").all_inner_texts()
    check("full turn list shows every manoeuvre, the next one marked", len(turns) == 2 and pg.locator(".nav-turn-list li.next").count() == 1
          and "7th Avenue" in turns[0], " | ".join(turns))
    pg.clock.run_for(6000)
    check("the step list stays open while the sheet updates", pg.locator(".nav-steps[open]").count() == 1)
    pg.route("**/api/walk/**", lambda r: r.abort())
    for lon in (-73.9866, -73.9862, -73.9858):
        step_to(pg, ctx, S[0], lon, 12000)
    for k in range(1, 10):
        step_to(pg, ctx, S[0] - 0.0001 * k, -73.9858)
    pg.wait_for_timeout(1500); st = state(pg)
    check("wrong turn + router down keeps the last checked route", st["verified"] and not st["estimated"], json.dumps(st))
    check("rider is told the route couldn't be updated", "last checked route" in banner(pg), banner(pg)[:140])
    check("no page errors (wrong turn)", not errs, "; ".join(errs[:2]))

    # 2. Connection drops mid-walk, then returns.
    pg.unroute("**/api/walk/**"); pg.route("**/api/walk/**", fake_walk)
    ctx.set_offline(True); pg.evaluate("window.dispatchEvent(new Event('offline'))"); pg.wait_for_timeout(500)
    check("offline: guidance continues on the checked route", state(pg)["verified"] and "Offline" in banner(pg), banner(pg)[:140])
    ctx.set_offline(False); pg.evaluate("window.dispatchEvent(new Event('online'))"); pg.wait_for_timeout(800)
    check("back online: offline notice cleared", "Offline" not in banner(pg))

    # 3. Accidental refresh mid-walk while routing is unavailable: resume, same stage, checked route.
    saved = pg.evaluate("JSON.parse(localStorage.getItem('nyc-transit-nav'))")
    check("trip and checked route saved on the device", saved and saved.get("routes") and len(saved["routes"]["0"]["geometry"]) > 1)
    pg.unroute("**/api/walk/**"); pg.route("**/api/walk/**", lambda r: r.abort())
    pg.reload(); pg.wait_for_selector("body[data-ready]", timeout=15000); pg.wait_for_timeout(2500)
    st = state(pg)
    check("refresh resumes navigation", st is not None and pg.locator(".nav-screen").count() == 1)
    check("after refresh with router down: still the checked route", st and st["verified"] and not st["estimated"], json.dumps(st))
    ctx.close()

    # 4. Router down from the very start (nothing saved): straight-line guide, clearly labelled, dashed.
    ctx = new_ctx(); pg = ctx.new_page(); pg.clock.install()
    # What our server answers when OpenStreetMap routing (OSRM) is down: an estimate, flagged.
    est = {"estimated": True, "distance_m": 260, "duration_s": 250, "geometry": [], "steps": []}
    mock(pg); pg.unroute("**/api/walk/**"); pg.route("**/api/walk/**", lambda r: r.fulfill(json=est))
    pg.goto(WALK); pg.wait_for_selector("body[data-ready]", timeout=15000); pg.wait_for_timeout(1500)
    pg.evaluate("localStorage.removeItem('nyc-transit-nav')")
    pg.locator("#trip-results .trip-option-open").first.click(); pg.wait_for_selector(".route-summary #trip-start", timeout=15000); pg.wait_for_timeout(800); pg.locator("#trip-start").click(); pg.wait_for_timeout(2000)
    st = state(pg)
    check("cold start with router down: straight-line guide", st and st["estimated"])
    check("straight-line guide labelled as not a checked route", "not a checked walking route" in banner(pg), banner(pg)[:160])
    ctx.close()

    # 4b. Connection gone: the plan kept from earlier is shown, marked with its time (never as live).
    ctx = new_ctx(); pg = ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    mock(pg)
    pg.goto(base + "/plan/?from=317&to=338"); pg.wait_for_selector("#trip-results .trip-option-open", timeout=15000)
    pg.unroute("**/api/trip/**"); pg.route("**/api/trip/**", lambda r: r.abort())
    pg.reload(); pg.wait_for_selector("body[data-ready]", timeout=15000)
    pg.wait_for_selector("#trip-results .trip-option-open", timeout=15000)
    note = pg.locator(".saved-plan").inner_text() if pg.locator(".saved-plan").count() else ""
    check("offline: the last plan for this trip is shown, marked with its time", "No connection" in note, note[:120])
    check("no page errors (saved plan)", not errs, "; ".join(errs[:2]))
    ctx.close()

    # 4c. The trip assistant: words -> the planner's own options (no answers of its own).
    ctx = new_ctx(); pg = ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    asked = []
    pg.route("**/api/trip/**", lambda r: (asked.append(r.request.url), fake_trip(r)))
    pg.goto(base + "/plan/"); pg.wait_for_selector("body[data-ready]", timeout=15000)
    pg.evaluate("() => localStorage.setItem('nyc-transit-places', JSON.stringify({home: {id: '338', name: 'Atlantic Av-Barclays Ctr'}}))")
    pg.goto(base + "/plan/?from=317&ask=" + "take%20me%20home%20without%20buses%20before%206pm")
    pg.wait_for_selector("#trip-results .trip-option-open", timeout=15000); pg.wait_for_timeout(500)
    note = pg.locator("#ask-note").inner_text() if pg.locator("#ask-note").count() else ""
    last = asked[-1] if asked else ""
    check("assistant: 'take me home without buses before 6pm' plans home, no buses, arrive by", "to=338" in last and "avoid=bus" in last and "arrive_by=" in last
          and pg.locator("#trip-when").input_value() == "arrive" and "no buses" in note, last[-120:] + " | " + note)
    check("assistant: leaving out buses wasn't saved as a preference", "avoidBus" not in (pg.evaluate("() => localStorage.getItem('nyc-transit-nav-settings')") or ""))
    pg.goto(base + "/plan/?from=317&ask=" + "get%20me%20to%20Barclays%20Center%20step-free")
    pg.wait_for_timeout(1500)
    check("assistant: a place name goes to the search box for the rider to pick", pg.locator("#trip-to").input_value() == "barclays center"
          and pg.locator("#trip-step-free").is_checked())
    pg.goto(base + "/"); pg.wait_for_selector("body[data-ready]", timeout=15000)
    pg.fill("#hub-to", "find the cheapest way to JFK"); pg.press("#hub-to", "Enter"); pg.wait_for_timeout(1500)
    check("assistant: a request typed on the home page opens the planner with it", "/plan/?ask=" in pg.url, pg.url[-80:])
    check("no page errors (assistant)", not errs, "; ".join(errs[:2]))
    ctx.close()

    # 4d. Report a problem: the trip goes along only when the box is ticked.
    ctx = new_ctx(); pg = ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    mock(pg); sent = []
    pg.route("**/api/feedback/", lambda r: (sent.append(r.request.post_data_json), r.fulfill(status=201, json={"ok": True})))
    pg.goto(base + "/plan/?from=317&to=338"); pg.wait_for_selector("#trip-results .trip-option-open", timeout=15000)
    pg.locator("#trip-results .trip-option-open").first.click()
    pg.evaluate("() => document.getElementById('trip-report').click()")
    pg.select_option("#fb-kind", "entrance"); pg.fill("#fb-message", "That entrance is closed")
    pg.locator(".feedback-form button[type=submit]").click(); pg.wait_for_timeout(500)
    pg.evaluate("() => document.getElementById('trip-report').click()")
    pg.select_option("#fb-kind", "route"); pg.fill("#fb-message", "Odd route"); pg.check("#fb-consent")
    pg.locator(".feedback-form button[type=submit]").click(); pg.wait_for_timeout(500)
    check("feedback: no trip without consent, trip with it", len(sent) == 2 and "journey" not in sent[0] and sent[1].get("consent") is True
          and sent[1]["journey"]["to"]["id"] == "338" and sent[0]["page"] == "/plan/", json.dumps(sent)[:160])
    check("no page errors (feedback)", not errs, "; ".join(errs[:2]))
    ctx.close()

    # 5. Subway trip: walk -> board -> underground (no GPS) -> off -> walk -> arrive; missed train.
    def subway_trip(bus=False, trip=None):
        ctx = new_ctx(at=(40.7575, -73.9875)); pg = ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.add_init_script(FAKE_SPEECH)
        pg.clock.install()
        mock(pg, "bus" if bus else "subway")
        if trip:
            pg.route("**/api/trip/**", trip)
        pg.goto(base + "/plan/?from=317&to=338"); pg.wait_for_selector("body[data-ready]", timeout=15000); pg.wait_for_timeout(2500)
        pg.locator("#trip-results .trip-option-open").first.click(); pg.wait_for_selector(".route-summary #trip-start", timeout=15000); pg.wait_for_timeout(800)
        pg.locator("#trip-start").click(); pg.wait_for_timeout(1500)
        return ctx, pg, errs

    ctx, pg, errs = subway_trip()
    nav = pg.evaluate("JSON.parse(localStorage.getItem('nyc-transit-nav'))")
    ent = nav["option"]["legs"][0]["entrance"]
    step_to(pg, ctx, ent["lat"], ent["lon"], 15000); step_to(pg, ctx, ent["lat"] + 0.00001, ent["lon"], 5000); pg.wait_for_timeout(800)
    check("walk -> board: reaches the platform stage", state(pg)["index"] == 1, banner(pg)[:100])
    pg.clock.run_for(20000); pg.wait_for_timeout(300)  # real time passing, so each sentence can finish
    said = spoken(pg)
    side = [x for x in said["heard"] if x.startswith("The subway entrance is") and "on your ahead" not in x]
    board = [x for x in said["heard"] if x.startswith("Take the 2 train")]
    check("voice: the entrance side and the boarding cue are both said in full (CL-23)",
          side and board and said["heard"].index(side[0]) < said["heard"].index(board[0])
          and len(board) == 1 and not any(x.startswith(("The subway entrance", "Take the 2")) for x in said["cut"]), json.dumps(said)[:300])
    pg.get_by_text("I'm on the train").click(); pg.wait_for_timeout(600)
    # Underground: no fixes at all for 12 minutes.
    for _ in range(6):
        pg.clock.fast_forward(120000); pg.wait_for_timeout(300)
    check("underground GPS loss: stays on the ride, no false 'missed' alert", state(pg)["index"] == 2 and "has left" not in banner(pg), banner(pg)[:120])
    pg.get_by_text("I got off").click(); pg.wait_for_timeout(1500)
    st = state(pg); exit_ = nav["option"]["legs"][2]["from"]
    near_station = st and st["first"] and abs(st["first"][0] - exit_["lat"]) < 0.002 and abs(st["first"][1] - exit_["lon"]) < 0.002
    check("ride -> walk: last walk starts at the station, not the stale pre-ride fix", near_station, json.dumps(st))
    end = nav["option"]["legs"][-1]["to"]
    step_to(pg, ctx, end["lat"], end["lon"], 15000); step_to(pg, ctx, end["lat"] + 0.00001, end["lon"], 5000); pg.wait_for_timeout(1200)
    check("walk -> arrived", "arrived" in banner(pg).lower() or "You're here" in banner(pg) or state(pg)["index"] == 4, banner(pg)[:100])
    check("no page errors (subway trip)", not errs, "; ".join(errs[:2]))
    ctx.close()

    # Missed train (a): live arrivals keep coming -> the banner moves on to the next train.
    ctx, pg, errs = subway_trip()
    nav = pg.evaluate("JSON.parse(localStorage.getItem('nyc-transit-nav'))"); ent = nav["option"]["legs"][0]["entrance"]
    step_to(pg, ctx, ent["lat"], ent["lon"], 15000); step_to(pg, ctx, ent["lat"] + 0.00001, ent["lon"], 5000); pg.wait_for_timeout(800)
    for _ in range(5):
        pg.clock.fast_forward(120000); ctx.set_geolocation({"latitude": ent["lat"], "longitude": ent["lon"], "accuracy": 15}); pg.wait_for_timeout(400)
    pg.wait_for_timeout(1500)
    text = banner(pg)
    check("missed train with live data: shows the next train", "Train in" in text or "arriving" in text, text[:80])
    # 3 minutes' wait (fake_arrivals) + the ride + the last walk, from now; a minute either way for rounding
    legs = nav["option"]["legs"]
    shown = pg.evaluate("""(s) => [document.querySelector('.nav-summary .meta').textContent, [-60, 0, 60].map((x) =>
        new Date(Date.now() + (s + x) * 1000).toLocaleTimeString('en-US', {hour: 'numeric', minute: '2-digit', timeZone: 'America/New_York'}))]""", (3 + legs[1]["minutes"] + legs[2]["minutes"]) * 60)
    check("missed train with live data: the arrival time includes the wait for the next one", any(x in shown[0] for x in shown[1]), json.dumps(shown))
    ctx.close()
    # Missed train (b): no live data -> alert, then "Missed it?" plans again from here.
    ctx, pg, errs = subway_trip()
    pg.unroute("**/api/arrivals/**"); pg.route("**/api/arrivals/**", lambda r: r.abort())
    nav = pg.evaluate("JSON.parse(localStorage.getItem('nyc-transit-nav'))"); ent = nav["option"]["legs"][0]["entrance"]
    step_to(pg, ctx, ent["lat"], ent["lon"], 15000); step_to(pg, ctx, ent["lat"] + 0.00001, ent["lon"], 5000); pg.wait_for_timeout(800)
    for _ in range(5):
        pg.clock.fast_forward(120000); ctx.set_geolocation({"latitude": ent["lat"], "longitude": ent["lon"], "accuracy": 15}); pg.wait_for_timeout(400)
    pg.wait_for_timeout(1500)
    text = banner(pg)
    check("missed train without live data: rider is told", "has left" in text, text[:160])
    replans = []
    pg.on("request", lambda r: replans.append(r.url) if "/api/trip/" in r.url else None)
    pg.get_by_role("button", name="Missed it").first.click(); pg.wait_for_timeout(2500)
    check("missed train: a new trip is planned from where you are", replans and pg.locator(".nav-screen").count() == 0, replans[:1])
    check("no page errors (missed train)", not errs, "; ".join(errs[:2]))
    ctx.close()

    # Missed train (c): underground, so the last GPS fix is old -> plan from the station, not from that fix.
    ctx, pg, errs = subway_trip()
    pg.unroute("**/api/arrivals/**"); pg.route("**/api/arrivals/**", lambda r: r.abort())
    nav = pg.evaluate("JSON.parse(localStorage.getItem('nyc-transit-nav'))"); ent = nav["option"]["legs"][0]["entrance"]
    step_to(pg, ctx, ent["lat"], ent["lon"], 15000); step_to(pg, ctx, ent["lat"] + 0.00001, ent["lon"], 5000); pg.wait_for_timeout(800)
    for _ in range(5):
        pg.clock.fast_forward(120000); pg.wait_for_timeout(300)
    seen = pg.evaluate("document.querySelector('.nav-summary').textContent")
    check("missed train without live data: no made-up arrival time", "arrival" not in seen and "min left" not in seen, seen[:120])
    replans = []
    pg.on("request", lambda r: replans.append(r.url) if "/api/trip/" in r.url else None)
    pg.get_by_role("button", name="Missed it").first.click(); pg.wait_for_timeout(2500)
    check("missed train underground: planned from the station you're in", replans and f"from={A['id']}" in replans[0], replans[:1])
    check("no page errors (missed train underground)", not errs, "; ".join(errs[:2]))
    ctx.close()

    # CL-58: above ground, the GPS shows the train has gone on past your stop -> say so, plan from where it saw you.
    ctx, pg, errs = subway_trip()
    nav = pg.evaluate("JSON.parse(localStorage.getItem('nyc-transit-nav'))"); ent = nav["option"]["legs"][0]["entrance"]
    step_to(pg, ctx, ent["lat"], ent["lon"], 15000); step_to(pg, ctx, ent["lat"] + 0.00001, ent["lon"], 5000); pg.wait_for_timeout(800)
    pg.get_by_text("I'm on the train").click(); pg.wait_for_timeout(600)
    step_to(pg, ctx, B["lat"] + 0.0004, B["lon"], 60000, acc=15)  # at your stop (the leg's stop has no coordinates)
    check("ride: near your stop, the 'Off the train?' hint shows (BUG-82)", "Off the train?" in banner(pg), banner(pg)[:200])
    check("ride: at your stop, no 'gone past' warning", "gone past" not in banner(pg), banner(pg)[:200])
    step_to(pg, ctx, B["lat"] - 0.009, B["lon"], 30000, acc=15)  # one fix 1 km on: not enough on its own
    check("ride past your stop: one fix isn't enough", "gone past" not in banner(pg), banner(pg)[:200])
    step_to(pg, ctx, B["lat"] - 0.011, B["lon"], 25000, acc=15)
    check("ride past your stop: two fresh fixes say so (CL-58)", "may have gone past Atlantic Av-Barclays Ctr" in banner(pg)
          and "get off at the next stop" in banner(pg), banner(pg)[:240])
    pg.clock.run_for(20000); pg.wait_for_timeout(300)
    check("ride past your stop: said aloud once", sum("gone past" in x for x in spoken(pg)["heard"]) == 1, json.dumps(spoken(pg))[:300])
    pg.clock.fast_forward(180000); pg.wait_for_timeout(400)  # back underground: no fixes for 3 minutes
    check("ride past your stop: the warning stays without GPS", "gone past" in banner(pg), banner(pg)[:200])
    replans = []
    pg.on("request", lambda r: replans.append(r.url) if "/api/trip/" in r.url else None)
    pg.get_by_role("button", name="Find another way").first.click(); pg.wait_for_timeout(2500)
    q = parse_qs(urlparse(replans[0]).query) if replans else {}
    seen_lat = float((q.get("lat") or q.get("from_lat") or ["0"])[0])
    check("ride past your stop: plans from where the GPS last saw you, not the boarding station",
          replans and abs(seen_lat - (B["lat"] - 0.011)) < 0.0005 and f"from={A['id']}" not in replans[0], replans[:1])
    check("no page errors (past your stop)", not errs, "; ".join(errs[:2]))
    ctx.close()

    # CL-58 review: callbacks that arrive 90 s after the fixes were taken (a busy phone) never say "gone past".
    ctx, pg, errs = subway_trip()
    nav = pg.evaluate("JSON.parse(localStorage.getItem('nyc-transit-nav'))"); ent = nav["option"]["legs"][0]["entrance"]
    step_to(pg, ctx, ent["lat"], ent["lon"], 15000); step_to(pg, ctx, ent["lat"] + 0.00001, ent["lon"], 5000); pg.wait_for_timeout(800)
    pg.get_by_text("I'm on the train").click(); pg.wait_for_timeout(600)
    pg.evaluate("window.__fixDelayMs = 90000")
    step_to(pg, ctx, B["lat"] + 0.0004, B["lon"], 60000, acc=15)
    check("late callbacks: an old fix near your stop doesn't say 'Off the train?'", "Off the train?" not in banner(pg), banner(pg)[:200])
    step_to(pg, ctx, B["lat"] - 0.009, B["lon"], 30000, acc=15)
    step_to(pg, ctx, B["lat"] - 0.011, B["lon"], 25000, acc=15)
    check("late callbacks: two old fixes past your stop don't say 'gone past'", "gone past" not in banner(pg), banner(pg)[:200])
    pg.evaluate("window.__fixDelayMs = 0")
    step_to(pg, ctx, B["lat"] - 0.012, B["lon"], 5000, acc=15)
    step_to(pg, ctx, B["lat"] - 0.013, B["lon"], 25000, acc=15)
    check("late callbacks: once fixes arrive on time, two of them do", "gone past" in banner(pg), banner(pg)[:200])
    check("no page errors (late callbacks)", not errs, "; ".join(errs[:2]))
    ctx.close()

    # Connections: on time, nothing to warn about; boarding 12 minutes late, the R 5 minutes later is at risk.
    ctx, pg, errs = subway_trip(trip=fake_connection)
    nav = pg.evaluate("JSON.parse(localStorage.getItem('nyc-transit-nav'))"); ent = nav["option"]["legs"][0]["entrance"]
    step_to(pg, ctx, ent["lat"], ent["lon"], 15000); step_to(pg, ctx, ent["lat"] + 0.00001, ent["lon"], 5000); pg.wait_for_timeout(800)
    check("connection: no warning while you're on time", state(pg)["index"] == 1 and "too late" not in banner(pg), banner(pg)[:120])
    for _ in range(8):
        pg.clock.fast_forward(120000); pg.wait_for_timeout(300)
    pg.get_by_text("I'm on the train").click(); pg.wait_for_timeout(600)
    check("connection: boarding late warns about the next train", "too late for the" in banner(pg) and " R at " in banner(pg), banner(pg)[:260])
    pg.clock.fast_forward(20 * 60000); pg.wait_for_timeout(300)
    pg.get_by_text("I got off").click(); pg.wait_for_timeout(600)
    replans = []
    pg.on("request", lambda r: replans.append(r.url) if "/api/trip/" in r.url else None)
    pg.get_by_role("button", name="Find another way").first.click(); pg.wait_for_timeout(2500)
    check("connection: another way is planned from the station you're changing at", replans and f"from={B['id']}" in replans[0], replans[:1])
    check("no page errors (connection)", not errs, "; ".join(errs[:2]))
    ctx.close()

    # Bus: walk -> bus stop -> on the bus -> off -> walk.
    ctx, pg, errs = subway_trip(bus=True)
    nav = pg.evaluate("JSON.parse(localStorage.getItem('nyc-transit-nav'))"); ent = nav["option"]["legs"][0]["entrance"]
    step_to(pg, ctx, ent["lat"], ent["lon"], 15000); step_to(pg, ctx, ent["lat"] + 0.00001, ent["lon"], 5000); pg.wait_for_timeout(800)
    text = banner(pg)
    check("walk -> bus stop: tells you which bus", "Q43" in text and "Bus in" in text and "Train" not in text, text[:120])
    on = pg.get_by_text("I'm on the bus")
    (on if on.count() else pg.get_by_text("I'm on the train")).first.click(); pg.wait_for_timeout(600)
    check("on the bus: ride stage", state(pg)["index"] == 2, banner(pg)[:100])
    pg.get_by_text("I got off").click(); pg.wait_for_timeout(1500)
    check("bus -> walk", state(pg)["index"] == 3 and state(pg)["verified"], banner(pg)[:100])
    check("no page errors (bus trip)", not errs, "; ".join(errs[:2]))
    ctx.close(); b.close()

print(f"\n{sum(results.values())}/{len(results)} checks passed")
summary = os.environ.get("GITHUB_STEP_SUMMARY")
if summary:
    with open(summary, "a") as f:
        f.write(f"### Navigation simulations: {sum(results.values())}/{len(results)} passed\n\n")
        f.write("Simulated (fake GPS and clock, fixed trip data), not real-world.\n\n")
        f.writelines(f"- {'✅' if ok else '❌'} {name}\n" for name, ok in results.items())
sys.exit(0 if all(results.values()) else 1)
