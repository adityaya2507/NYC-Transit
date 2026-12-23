"""Feedback from riders and privacy-conscious usage counts (K1).

POST /api/feedback/   {"kind", "message", "page", "lang", "journey"?}   -> 201
    The journey is kept only when the rider ticked "attach this trip" (the page sends it then, and
    only then). It's trimmed to the trip's ends and rides; coordinates are rounded to ~100 m.
POST /api/event/      {"name"}   -> 204   (one of EVENTS; adds 1 to today's counter, nothing else)
GET  /ops/metrics/    staff only: the last 30 days of counters and the latest feedback.

No account, IP address, user agent or precise location is stored with either.
"""
import json
from datetime import timedelta

from django.contrib.admin.views.decorators import staff_member_required
from django.db.models import F
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from .models import DailyCount, Feedback

MAX_BODY = 20_000
EVENTS = {
    "trip_ok", "trip_none", "trip_error", "trip_offline_plan", "search_none", "search_error",
    "nav_start", "nav_arrived", "nav_reroute", "walk_estimated", "feedback_sent",
    "walk_routed", "walk_busy",  # counted by the server (walking.py), not sent by browsers
}
SERVER_EVENTS = {"walk_routed", "walk_estimated", "walk_busy"}  # /api/event/ refuses these
KINDS = {k for k, _ in Feedback.KINDS}
POINT_DECIMALS = 3  # ~100 m


def _same_origin(request):
    """Browsers send Origin on POST; a form on another site can't post here (no cookies are used either)."""
    origin = request.META.get("HTTP_ORIGIN")
    if not origin:
        return True  # same-origin fetches from older browsers, curl in tests
    return origin.split("://", 1)[-1] == request.get_host()


def _round(value):
    try:
        return round(float(value), POINT_DECIMALS)
    except (TypeError, ValueError):
        return None


def _end(place):
    if not isinstance(place, dict):
        return None
    out = {"name": str(place.get("name") or "")[:120]}
    if place.get("id"):
        out["id"] = str(place["id"])[:20]
    elif _round(place.get("lat")) is not None and _round(place.get("lon")) is not None:
        out["lat"], out["lon"] = _round(place["lat"]), _round(place["lon"])
    return out


def clean_journey(journey):
    """Keep only what helps fix a route: both ends (rounded) and each ride's line and stops."""
    if not isinstance(journey, dict):
        return None
    rides = []
    for leg in (journey.get("legs") or [])[:12]:
        if isinstance(leg, dict) and leg.get("kind") == "ride":
            rides.append({"route": str(leg.get("route", ""))[:12], "mode": str(leg.get("mode") or "subway")[:10],
                          "from": _end(leg.get("from")), "to": _end(leg.get("to"))})
    return {"from": _end(journey.get("from")), "to": _end(journey.get("to")), "rides": rides,
            "basis": str(journey.get("basis") or "")[:20]}


def count(name, day=None, n=1):
    """Add `n` (default one) to today's counter for `name` (a known event)."""
    if name not in EVENTS or n < 1:
        return False
    day = day or timezone.localdate()
    row, _ = DailyCount.objects.get_or_create(day=day, name=name)
    DailyCount.objects.filter(pk=row.pk).update(count=F("count") + n)
    return True


def _json(request):
    if len(request.body) > MAX_BODY:
        return None
    try:
        data = json.loads(request.body or b"{}")
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


@csrf_exempt
@require_POST
def feedback_api(request):
    if not _same_origin(request):
        return JsonResponse({"error": "Not allowed."}, status=403)
    data = _json(request)
    if data is None:
        return JsonResponse({"error": "Send JSON."}, status=400)
    kind = data.get("kind")
    message = str(data.get("message") or "").strip()
    if kind not in KINDS or not message:
        return JsonResponse({"error": "Choose what it's about and write a few words."}, status=400)
    journey = clean_journey(data.get("journey")) if data.get("consent") is True else None
    item = Feedback.objects.create(
        kind=kind, message=message[:2000], page=str(data.get("page") or "").split("?")[0][:200],
        lang=str(data.get("lang") or "")[:5], journey=journey,
    )
    count("feedback_sent")
    return JsonResponse({"ok": True, "id": item.pk}, status=201)


@csrf_exempt
@require_POST
def event_api(request):
    if not _same_origin(request):
        return HttpResponse(status=403)
    data = _json(request) or {}
    name = str(data.get("name") or "")
    if name in SERVER_EVENTS:  # only the server knows how a walk was answered
        return HttpResponse(status=400)
    return HttpResponse(status=204 if count(name) else 400)


@staff_member_required
def metrics_page(request):
    since = timezone.localdate() - timedelta(days=29)
    rows = DailyCount.objects.filter(day__gte=since)
    days = sorted({r.day for r in rows}, reverse=True)
    names = sorted({r.name for r in rows})
    table = {(r.day, r.name): r.count for r in rows}
    totals = {n: sum(c for (d, m), c in table.items() if m == n) for n in names}
    trips = totals.get("trip_ok", 0) + totals.get("trip_none", 0) + totals.get("trip_error", 0)
    rates = {
        "trip_failure": round(100 * (totals.get("trip_none", 0) + totals.get("trip_error", 0)) / trips, 1) if trips else None,
    }
    fallback = totals.get("walk_estimated", 0) + totals.get("walk_busy", 0)
    walks = totals.get("walk_routed", 0) + fallback
    rates["walk_estimate"] = round(100 * fallback / walks, 1) if walks else None
    rates["walk_busy"] = round(100 * totals.get("walk_busy", 0) / walks, 1) if walks else None
    feedback = Feedback.objects.all()[:50]
    by_kind = {label: Feedback.objects.filter(kind=k, created_at__date__gte=since).count() for k, label in Feedback.KINDS}
    response = render(request, "myapp/ops_metrics.html", {
        "days": days, "names": names, "grid": [(d, [table.get((d, n), 0) for n in names]) for d in days],
        "totals": [totals[n] for n in names], "rates": rates, "feedback": feedback, "by_kind": by_kind,
    })
    response["Cache-Control"] = "no-store"
    response["X-Robots-Tag"] = "noindex"
    return response
