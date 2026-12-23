"""Isolated prototypes (IN-11): pages that try a technology beside the real app, never instead of it.

/prototype/maplibre/ draws the same /api/map/ data (stations, line shapes) with MapLibre GL on
OpenFreeMap vector tiles (free, no key, no limits; OpenStreetMap data, ODbL), so it can be
benchmarked against the Leaflet + tile.openstreetmap.org map at /map/ (e2e/bench_map.py).
Off unless settings.PROTOTYPES (DEBUG, or PROTOTYPES=1). Its CSP is its own and stricter than
needed elsewhere: MapLibre is pinned with Subresource Integrity, and only OpenFreeMap is reachable.
"""
from django.conf import settings
from django.http import Http404
from django.shortcuts import render
from django.views.decorators.http import require_GET

MAPLIBRE_VERSION = "4.7.1"
MAPLIBRE_JS = f"https://cdn.jsdelivr.net/npm/maplibre-gl@{MAPLIBRE_VERSION}/dist/maplibre-gl.js"
MAPLIBRE_CSS = f"https://cdn.jsdelivr.net/npm/maplibre-gl@{MAPLIBRE_VERSION}/dist/maplibre-gl.css"
# sha384 of the two files above (computed in CI by the map-bench workflow, run 51273080392, 23 Dec 2026;
# a changed file won't load).
MAPLIBRE_JS_SRI = "sha384-SYKAG6cglRMN0RVvhNeBY0r3FYKNOJtznwA0v7B5Vp9tr31xAHsZC0DqkQ/pZDmj"
MAPLIBRE_CSS_SRI = "sha384-MinO0mNliZ3vwppuPOUnGa+iq619pfMhLVUXfC4LHwSCvF9H+6P/KO4Q7qBOYV5V"
STYLE_URL = "https://tiles.openfreemap.org/styles/liberty"
CSP = "; ".join([
    "default-src 'self'",
    "script-src 'self' https://cdn.jsdelivr.net",
    "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net",
    "img-src 'self' data: blob: https://tiles.openfreemap.org",
    "connect-src 'self' https://tiles.openfreemap.org",
    "worker-src 'self' blob:",
    "child-src blob:",
    "font-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "frame-ancestors 'none'",
])


@require_GET
def maplibre(request):
    if not getattr(settings, "PROTOTYPES", False):
        raise Http404("Prototypes are off.")
    response = render(request, "myapp/prototype_maplibre.html", {
        "maplibre_js": MAPLIBRE_JS, "maplibre_css": MAPLIBRE_CSS,
        "maplibre_js_sri": MAPLIBRE_JS_SRI, "maplibre_css_sri": MAPLIBRE_CSS_SRI, "style_url": STYLE_URL,
    })
    response["Content-Security-Policy"] = CSP
    response["X-Robots-Tag"] = "noindex"
    return response
