import os
import threading
import time

from django.conf import settings
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render
from django.utils import timezone

from django.http import Http404

from . import elevators, firebase_auth, push, reliability
from .models import ServiceAlert
from .mta import route_statuses, sync_alerts
from .stations import station_by_id

CACHE_SECONDS = 60  # contact the MTA at most once a minute (even when it is failing)
_last_attempt = None  # when we last TRIED to refresh (success or failure)
_last_warning = None  # the problem from that attempt, if any
_cooldown_lock = threading.Lock()  # makes checking + reserving the cooldown atomic (CX-17)


def refresh_if_stale(background_push=True):
    """Refresh from the MTA at most once a minute. Returns a warning text or None.

    After a successful refresh, saved-line push alerts are checked in the background."""
    global _last_attempt, _last_warning
    with _cooldown_lock:  # reserve atomically; the slow refresh itself runs outside the lock
        now = time.monotonic()
        if _last_attempt is not None and now - _last_attempt < CACHE_SECONDS:
            return _last_warning  # still inside the cooldown: no slow retry
        _last_attempt = now  # set BEFORE the call so failures also cool down
    try:
        sync_alerts()
        _last_warning = None
        statuses = route_statuses()
        try:
            reliability.record(statuses)
        except Exception:  # history is a nice-to-have; never let it break live status
            pass
        if background_push:
            push.check_soon(statuses)
    except Exception as exc:  # network down, empty feed, MTA changed format, etc.
        saved = (
            "showing the last saved data"
            if ServiceAlert.objects.exists()
            else "no saved data is available yet"
        )
        _last_warning = f"Could not refresh from the MTA ({exc}); {saved}."
    return _last_warning


_refresh_if_stale = refresh_if_stale  # older name, kept for anything that imported it


def alerts_api(request):
    """GET /api/alerts/   /api/alerts/?route=A   /api/alerts/?active=1 (only happening now)"""
    warning = refresh_if_stale()
    alerts = ServiceAlert.objects.all()
    route = request.GET.get("route", "").strip().upper()
    only_active = request.GET.get("active", "") in ("1", "true", "yes")
    now = timezone.now()
    data = [
        {
            "id": a.alert_id,
            "type": a.alert_type,
            "header": a.header,
            "description": a.description,
            "routes": a.route_list,
            "active": a.is_active(now),
            "start": a.start_time,
            "end": a.end_time,
        }
        for a in alerts
        if (not route or route in a.route_list) and (not only_active or a.is_active(now))
    ]
    return JsonResponse({"count": len(data), "warning": warning, "alerts": data})


def status_api(request):
    """GET /api/status/  -> one status per subway line (feeds the dashboard in Task 5)."""
    warning = refresh_if_stale()
    return JsonResponse({"warning": warning, "routes": route_statuses()})


STARTED_AT = time.time()


def _csp_recent():
    from .middleware import RECENT
    return list(RECENT)


def database_health():
    """Can we reach the database, how fast, and which provider is it (never the address itself)."""
    from django.db import connection

    db = settings.DATABASES["default"]
    host = (db.get("HOST") or "").lower()
    provider = ("sqlite" if "sqlite" in db["ENGINE"] else "neon" if "neon.tech" in host
                else "render" if ("render.com" in host or host.startswith("dpg-")) else "other")
    started = time.perf_counter()
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        ok, error = True, None
    except Exception as err:  # noqa: BLE001 - reported, not raised
        ok, error = False, type(err).__name__
    return {
        "ok": ok, "error": error, "provider": provider,
        "latency_ms": round((time.perf_counter() - started) * 1000, 1),
        # Still set while the one-time copy from the old Render database can run (migration 0005).
        "old_database_configured": "old" in settings.DATABASES,
    }


def health_api(request):
    """GET /api/health/ -> timetable, live feeds, database and version (for checking a deploy).

    Feed ages come from the same cache the trip planner and train map use. Health never waits for the MTA: it
    reports the copy it has (`null` when it has none yet) and starts a refresh in the background when one is due,
    so a slow feed can't hold up a deploy check or Render's health check (A2-18, Codex on #3).
    """
    from . import arrivals, timetable

    feeds = {}
    for feed in arrivals.FEEDS:
        arrivals.refresh_in_background(feed)
        value = arrivals.feed_age(feed)
        feeds[feed] = None if value is None else int(value)
    database = database_health()
    table = timetable.status()
    ok = database["ok"] and table["ready"]
    response = JsonResponse({
        "ok": ok,
        "timetable": table,
        "buses": __import__("myapp.buses", fromlist=["status"]).status(),
        "lirr": __import__("myapp.lirr", fromlist=["status"]).status(),
        "citibike": __import__("myapp.citibike", fromlist=["status"]).status(),  # cache state only, no fetch
        "feed_ages": feeds,
        "database": database,
        "version": (os.environ.get("RENDER_GIT_COMMIT") or "")[:7] or None,
        "csp_reports": _csp_recent(),
        "uptime_s": int(time.time() - STARTED_AT),
    }, status=200 if database["ok"] else 503)
    response["Cache-Control"] = "no-store"
    return response


def elevators_api(request):
    """GET /api/elevators/   /api/elevators/?route=A  -> elevator/escalator outages (accessibility)."""
    outages, warning = elevators.get_outages()
    route = request.GET.get("route", "").strip().upper()
    if route:
        outages = [o for o in outages if route in o["lines"]]
    return JsonResponse({"count": len(outages), "warning": warning, "outages": outages})


def _page_context(page, **extra):
    return {
        "firebase_config": settings.FIREBASE_WEB_CONFIG if firebase_auth.is_configured() else None,
        "page": page,
        **extra,
    }


def home(request):
    """GET / -> the hub: plan a trip, live service, nearby stations, your commute."""
    return render(request, "myapp/home.html", _page_context("home"))


def plan_page(request):
    """GET /plan/ -> the journey planner (the map page opened on directions)."""
    return render(request, "myapp/map.html", _page_context("plan"))


def profile_page(request):
    """GET /profile/ -> saved places, favourites, recent trips, alerts and settings."""
    return render(request, "myapp/profile.html", _page_context("profile"))


def stations_page(request):
    """GET /stations/ -> find a station: search, near you, saved stations, elevators out, A-Z."""
    return render(request, "myapp/stations.html", _page_context("stations"))


def map_page(request):
    """GET /map/ -> the live subway map. Data loads from /api/map/ and /api/status/."""
    return render(request, "myapp/map.html", _page_context("map"))


def stops_page(request):
    """GET /stops/ -> pick a train, see every stop it makes. Data loads from /api/line/<route>/."""
    return render(request, "myapp/stops.html", _page_context("stops"))


def station_page(request, station_id):
    """GET /station/<id>/ -> everything about one station: its lines, elevators, alerts, neighbours."""
    station = station_by_id(station_id)
    if not station:
        raise Http404("No such station")
    from . import transit

    station = {**station, "transfers": transit.station_transfers(station["id"])}
    return render(request, "myapp/station.html", _page_context("station", station=station))


# The service worker must be served from the site root so it can show alerts for every page.
SERVICE_WORKER_PATH = settings.BASE_DIR / "myapp" / "static" / "myapp" / "sw.js"


def service_worker(request):
    response = HttpResponse(SERVICE_WORKER_PATH.read_bytes(), content_type="text/javascript")
    response["Cache-Control"] = "no-cache"  # pick up a new version on the next visit
    response["Service-Worker-Allowed"] = "/"
    return response


def manifest(request):
    """The web app manifest, so the site can be installed on a phone's home screen."""
    from django.templatetags.static import static

    data = {
        "name": "NYC Transit Hub",
        "short_name": "Transit Hub",
        "description": "Plan NYC subway trips on the real timetable with live trains, and check service, stations and elevators.",
        "shortcuts": [
            {"name": "Plan a trip", "url": "/plan/"},
            {"name": "Service status", "url": "/lines/"},
            {"name": "Live map", "url": "/map/"},
        ],
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "background_color": "#0B1220",
        "theme_color": "#0B1220",
        "icons": [
            {"src": static("myapp/icons/icon-192.png"), "sizes": "192x192", "type": "image/png"},
            {"src": static("myapp/icons/icon-512.png"), "sizes": "512x512", "type": "image/png"},
            {"src": static("myapp/icons/icon-maskable-512.png"), "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
            {"src": static("myapp/brand/logo-mark.svg"), "sizes": "any", "type": "image/svg+xml"},
        ],
    }
    return JsonResponse(data, content_type="application/manifest+json")
