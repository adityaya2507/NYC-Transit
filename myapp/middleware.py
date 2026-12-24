"""Security headers for every page.

The Content-Security-Policy is enforced. It ran as Report-Only first: no violation reports
reached the server (Render logs, 7 days) and the browser tests in e2e/run.py, which fail on
any CSP console message in Chromium, WebKit and Firefox, stayed clean; opening Google sign-in
produced no reports either. CSP_ENFORCE=0 switches back to Report-Only in an emergency.
"""
import os

CSP = "; ".join([
    "default-src 'self'",
    # inline: the tiny theme/text-size script in <head> and Django's json_script data blocks
    "script-src 'self' 'unsafe-inline' https://www.gstatic.com https://apis.google.com",
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
    "font-src 'self' https://fonts.gstatic.com",
    "img-src 'self' data: blob: https://tile.openstreetmap.org https://*.tile.openstreetmap.org https://*.googleusercontent.com https://www.google.com",
    # www.google.com: Google sign-in pings it (cleardot.gif) from the page
    # photon.komoot.io / Overpass: place suggestions and nearby places come straight from the
    # browser (both refuse requests from cloud servers); only the typed text or the map point is sent
    "connect-src 'self' https://*.googleapis.com https://www.gstatic.com https://apis.google.com https://www.google.com https://photon.komoot.io https://overpass-api.de https://overpass.private.coffee https://maps.mail.ru",
    "frame-src https://*.firebaseapp.com https://accounts.google.com https://apis.google.com",
    "worker-src 'self'",
    "manifest-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
    "report-uri /api/csp-report/",
])
PERMISSIONS = "geolocation=(self), camera=(), microphone=(), payment=(), usb=()"


class SecurityHeadersMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
        self.enforce = os.environ.get("CSP_ENFORCE", "1") != "0"

    def __call__(self, request):
        response = self.get_response(request)
        if response.get("Content-Type", "").startswith("text/html"):
            header = "Content-Security-Policy" if self.enforce else "Content-Security-Policy-Report-Only"
            response.setdefault(header, CSP)
        response.setdefault("Permissions-Policy", PERMISSIONS)
        return response


# ---------- where browsers send what the policy would have blocked ----------

import json
import logging
import time

from django.http import HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

log = logging.getLogger("csp")
MAX_REPORTS_PER_HOUR = 200
MAX_BODY_BYTES = 16 * 1024
_window = {"start": 0.0, "count": 0}
RECENT = []  # the last few (sanitised); only their count is ever reported


def _clean_report_uri(value):
    """A CSP report URI with query, fragment and any userinfo removed, so trip/search
    text a browser puts in a document URI is never stored or logged."""
    from urllib.parse import urlsplit

    text = str(value or "")
    try:
        parts = urlsplit(text)
    except ValueError:
        return text.split("?", 1)[0].split("#", 1)[0][:200]
    if not parts.scheme or not parts.netloc:
        return text.split("?", 1)[0].split("#", 1)[0][:200]
    host = parts.hostname or ""
    if parts.port:
        host = f"{host}:{parts.port}"
    return f"{parts.scheme}://{host}{parts.path}"[:200]


@csrf_exempt
@require_POST
def csp_report(request):
    """POST /api/csp-report/ (browsers only). Logged, rate-limited, never stored on disk."""
    now = time.time()
    if now - _window["start"] > 3600:
        _window.update(start=now, count=0)
    _window["count"] += 1
    if _window["count"] <= MAX_REPORTS_PER_HOUR and len(request.body) <= MAX_BODY_BYTES:
        try:
            report = json.loads(request.body or b"{}").get("csp-report", {})
        except ValueError:
            report = {}
        entry = {"violated-directive": str(report.get("violated-directive", ""))[:200],
                 "blocked-uri": _clean_report_uri(report.get("blocked-uri", "")),
                 "document-uri": _clean_report_uri(report.get("document-uri", ""))}
        log.warning("CSP report: %s", entry)
        RECENT.append(entry)
        del RECENT[:-10]
    return HttpResponse(status=204)


# ---------- rate limits for the API ----------

from django.core.cache import cache  # noqa: E402
from django.http import JsonResponse  # noqa: E402

# (path prefix, requests allowed per visitor per minute). First match wins. The trip planner
# and departure boards do real work per request; everything else is cheap or cached.
RATE_LIMITS = [
    ("/api/trip/", 60),
    ("/api/lines/compare/", 40),
    ("/api/push/run/", 20),
    ("/api/me/", 20),
    ("/api/feedback/", 5),  # a few reports a minute is plenty for a person
    ("/api/event/", 120),
    ("/api/health/diagnostics/", 30),  # does real work; auth + short cache on top
    ("/api/health/", 120),  # generous: deploy checks poll, CI waits for readiness
    ("/api/", 600),  # generous: a campus or office shares one address
]
RATE_WINDOW_SECONDS = 60


class RateLimitMiddleware:
    """Fixed-window limit per visitor (IP) and API area, kept in Django's cache (per worker).
    Over the limit: 429 with Retry-After, so a script hammering the API can't starve real users."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path
        if path.startswith("/api/"):
            from .geocode import client_ip

            prefix, limit = next((p, n) for p, n in RATE_LIMITS if path.startswith(p))
            window = int(time.time() // RATE_WINDOW_SECONDS)
            key = f"rl:{prefix}:{client_ip(request)}:{window}"
            count = cache.get(key, 0) + 1
            cache.set(key, count, RATE_WINDOW_SECONDS)
            if count > limit:
                response = JsonResponse({"error": "Too many requests. Try again in a minute."}, status=429)
                response["Retry-After"] = str(RATE_WINDOW_SECONDS - int(time.time()) % RATE_WINDOW_SECONDS)
                return response
        return self.get_response(request)


# ---------- /admin/ ----------

ADMIN_PREFIX = "/admin/"
ADMIN_LOGIN_ATTEMPTS = 5  # failed-or-not login POSTs per visitor...
ADMIN_LOGIN_WINDOW_SECONDS = 15 * 60  # ...per 15 minutes


class AdminGuardMiddleware:
    """Extra protection around Django's admin, on top of its own server-side checks (a signed-in,
    active staff account for every page, CSRF on every form):
      * ADMIN_ENABLED=0 hides it entirely (404), e.g. when nobody needs it;
      * ADMIN_ALLOWED_IPS (comma-separated) limits it to those addresses;
      * at most ADMIN_LOGIN_ATTEMPTS login attempts per visitor per 15 minutes (password guessing);
      * never cached, never indexed by search engines."""

    def __init__(self, get_response):
        self.get_response = get_response
        self.enabled = os.environ.get("ADMIN_ENABLED", "1") != "0"
        self.allowed = {ip.strip() for ip in os.environ.get("ADMIN_ALLOWED_IPS", "").split(",") if ip.strip()}

    def __call__(self, request):
        if not request.path.startswith(ADMIN_PREFIX):
            return self.get_response(request)
        from django.http import Http404

        from .geocode import client_ip

        ip = client_ip(request)
        if not self.enabled or (self.allowed and ip not in self.allowed):
            raise Http404("Not found")
        if request.method == "POST" and request.path.startswith(ADMIN_PREFIX + "login"):
            key = f"admin-login:{ip}:{int(time.time() // ADMIN_LOGIN_WINDOW_SECONDS)}"
            count = cache.get(key, 0) + 1
            cache.set(key, count, ADMIN_LOGIN_WINDOW_SECONDS)
            if count > ADMIN_LOGIN_ATTEMPTS:
                log.warning("admin login rate-limited for %s", ip)
                response = HttpResponse("Too many sign-in attempts. Try again in 15 minutes.", status=429, content_type="text/plain")
                response["Retry-After"] = str(ADMIN_LOGIN_WINDOW_SECONDS)
                return response
        response = self.get_response(request)
        response["Cache-Control"] = "no-store"
        response["X-Robots-Tag"] = "noindex, nofollow"
        return response
