"""Your data on our server: see it all, or delete it all.

GET    /api/me/   -> everything stored about the signed-in user (a JSON download)
DELETE /api/me/   -> deletes the account record, saved lines and stations, and alert devices

Saved places, trip history and preferences live only in the browser (localStorage) and
never reach the server; after a successful DELETE the profile page deletes the Firebase
sign-in account and clears that on-device data and the offline caches itself. Feedback
reports are stored without any account link, so they are not (and cannot be) deleted here. Every request needs
Authorization: Bearer <Firebase ID token>, and only ever touches that user's own rows.
"""
import time

from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from .favorites import firebase_login_required

RECENT_SIGN_IN_SECONDS = 5 * 60  # account deletion needs a sign-in this fresh
ENDPOINT_SHOWN = 60  # push endpoints are long, opaque URLs; the start is enough to recognise one


def export(user):
    return {
        "exported_at": timezone.now().isoformat(),
        "account": {"id": user.username, "email": user.email, "created": user.date_joined.isoformat()},
        "favorites": [
            {"kind": f.kind, "name": f.name, "station_id": f.station_id, "created_at": f.created_at.isoformat()}
            for f in user.favorites.order_by("created_at", "id")
        ],
        "alert_devices": [
            {"endpoint": s.endpoint[:ENDPOINT_SHOWN] + ("…" if len(s.endpoint) > ENDPOINT_SHOWN else ""), "language": s.lang,
             "created_at": s.created_at.isoformat(), "last_alert_at": s.last_sent_at.isoformat() if s.last_sent_at else None,
             "lines_watched": sorted(s.last_statuses)}
            for s in user.push_subscriptions.order_by("created_at")
        ],
        "not_stored_on_server": ["saved places", "trip history", "preferences", "your location"],
        "not_linked_to_your_account": ["feedback reports (stored without an account, so they cannot be deleted with it)"],
    }


@firebase_login_required
@require_http_methods(["GET", "DELETE"])
def me_api(request):
    user = request.firebase_user
    if request.method == "GET":
        response = JsonResponse(export(user), json_dumps_params={"indent": 2})
        response["Content-Disposition"] = 'attachment; filename="nyc-transit-hub-my-data.json"'
        response["Cache-Control"] = "no-store"
        return response
    auth_time = getattr(request, "firebase_claims", {}).get("auth_time", 0)
    if not auth_time or time.time() - auth_time > RECENT_SIGN_IN_SECONDS:
        return JsonResponse({"error": "Please sign in again to delete your account."}, status=401)
    user.delete()  # favorites and push subscriptions go with it (on_delete=CASCADE)
    return HttpResponse(status=204)
