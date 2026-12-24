import hmac
import os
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


def refresh_if_stale(background_push=True):
    """Refresh from the MTA at most once a minute. Returns a warning text or None.

    After a successful refresh, saved-line push alerts are checked in the background."""
    global _last_attempt, _last_warning
    if _last_attempt is not None and time.monotonic() - _last_attempt < CACHE_SECONDS:
        return _last_warning  # still inside the cooldown: no slow retry
    _last_attempt = time.monotonic()  # set BEFORE the call so failures also cool down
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


def _csp_report_count():
    from .middleware import RECENT
    return len(RECENT)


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


def _version():
    return (os.environ.get("RENDER_GIT_COMMIT") or "")[:7] or None


def health_api(request):
    """GET /api/health/ -> cheap public liveness/readiness for deploy checks and monitors.

    Only what existing monitors need: `ok`, `version` (deploy check), timetable and bus
    readiness (browser CI waits for `"ready": true`), bus-schedule expiry warning, and
    whether the database answers. No feed fetches and no diagnostic detail here; that
    lives behind auth in health_diagnostics_api. Rate-limited like every other API
    (generously; see middleware.RATE_LIMITS).
    """
    from . import buses, timetable

    database_ok = database_health()["ok"]
    table = timetable.status()
    bus = buses.status()
    response = JsonResponse({
        "ok": database_ok and table["ready"],
        "version": _version(),
        "timetable": {"ready": table["ready"], "loading": table["loading"]},
        "buses": {"ready": bus["ready"], "loading": bus["loading"],
                  "days_left": bus["days_left"], "expiring": bus["expiring"],
                  "expired": bus["expired"]},
        "database": {"ok": database_ok},
    }, status=200 if database_ok else 503)
    response["Cache-Control"] = "no-store"
    return response


DIAGNOSTICS_CACHE_KEY = "health-diagnostics-v1"
DIAGNOSTICS_CACHE_SECONDS = 15


def _diagnostics_payload():
    """The full diagnostic picture. Anything detailed added later (e.g. a monitoring
    block) belongs here, never in the public health payload."""
    from concurrent.futures import ThreadPoolExecutor

    from . import arrivals, buses, lirr, timetable

    def age(feed):
        try:
            arrivals.feed_data(feed)
        except Exception:  # noqa: BLE001 - an unreachable feed just has no age
            return feed, None
        value = arrivals.feed_age(feed)
        return feed, None if value is None else int(value)

    with ThreadPoolExecutor(max_workers=len(arrivals.FEEDS)) as pool:
        feeds = dict(pool.map(age, arrivals.FEEDS))
    database = database_health()
    table = timetable.status()
    return {
        "ok": database["ok"] and table["ready"],
        "version": _version(),
        "timetable": table,
        "buses": buses.status(),
        "lirr": lirr.status(),
        "feed_ages": feeds,
        "database": database,
        # Count only: report bodies are never republished, even to diagnostics callers.
        "csp_report_count": _csp_report_count(),
        "uptime_s": int(time.time() - STARTED_AT),
    }


def _diagnostics_authorised(request):
    """Staff session, or the HEALTH_DIAGNOSTICS_TOKEN header. Fails closed: with no
    token configured and no staff session, nobody gets diagnostics."""
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated and user.is_active and user.is_staff:
        return True
    expected = os.environ.get("HEALTH_DIAGNOSTICS_TOKEN") or ""
    supplied = request.headers.get("X-Health-Token") or ""
    return bool(expected) and hmac.compare_digest(supplied, expected)


def health_diagnostics_api(request):
    """GET /api/health/diagnostics/ -> full diagnostics, staff/token only.

    Feed ages are read through the same cache the trip planner and train map use (a fresh
    fetch at most every 30 s). The payload is cached briefly and the endpoint is
    rate-limited, so even authorised callers cannot make it do unbounded work.
    """
    if not _diagnostics_authorised(request):
        response = JsonResponse({"error": "Diagnostics need a staff sign-in or the health token."},
                                status=401)
        response["Cache-Control"] = "no-store"
        return response
    from django.core.cache import cache

    payload = cache.get(DIAGNOSTICS_CACHE_KEY)
    if payload is None:
        payload = _diagnostics_payload()
        cache.set(DIAGNOSTICS_CACHE_KEY, payload, DIAGNOSTICS_CACHE_SECONDS)
    response = JsonResponse(payload, status=200 if payload["database"]["ok"] else 503)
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
