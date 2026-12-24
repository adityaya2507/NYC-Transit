"""Phone/desktop alerts for saved lines, even when the site isn't open (Web Push).

How it works:
1. The browser asks for permission, subscribes with our public key, and POSTs the
   subscription to /api/push/subscriptions/ (signed in, so we know whose lines to watch).
2. Whenever fresh MTA data comes in, notify_changes() compares each subscriber's saved
   lines with what they last heard, and sends a push only for lines whose status changed.
3. /api/push/run/ refreshes and checks on demand. A GitHub Actions schedule calls it every
   few minutes, so alerts go out even when nobody has the site open.

The VAPID key pair (which proves the pushes come from this server) is derived from the
PUSH_VAPID_SECRET setting, so there's no key file to manage. Leave it empty to turn
push off; the "Get alerts" button then falls back to alerts while the tab is open.
"""
import base64
import hashlib
import json
import os
import logging
import threading
import time
from urllib.parse import urlparse

from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from django.conf import settings
from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_http_methods

from .favorites import firebase_login_required
from .models import Favorite, PushSubscription, ServiceAlert
from .mta import INFO_ONLY_TYPES

log = logging.getLogger(__name__)

# The order of the P-256 curve: a private key is any number from 1 to this minus 1.
P256_ORDER = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
KEY_LABEL = b"nyc-transit-hub vapid key\0"
GOOD_SERVICE = "Good Service"
SUBSCRIPTION_BATCH_SIZE = 500
PUSH_TTL_SECONDS = 60 * 60  # an alert older than an hour isn't worth delivering
HEADLINE_CHARS = 140  # keep the "why" short enough for a lock screen
PUSH_TIMEOUT_SECONDS = 10
CHECK_COOLDOWN_SECONDS = 60  # matches how often we refresh from the MTA anyway
GONE_STATUSES = (404, 410)  # the push service says this device unsubscribed
MAX_SUBSCRIPTIONS_PER_USER = 10
MAX_ENDPOINT_LENGTH = 1000
# Only real browser push services may receive our server-side POSTs (SSRF guard, MU-10).
PUSH_HOSTS = ("fcm.googleapis.com", "updates.push.services.mozilla.com", "web.push.apple.com")
PUSH_HOST_SUFFIXES = (".push.apple.com", ".notify.windows.com")
LANGS = ("en", "es", "zh", "bn", "ht", "ru")
NOTIFICATION_TAG = "nyc-transit-lines"  # a newer alert replaces the older one on the lock screen

TEXT = {
    "en": {"title": "Your subway lines changed", "line": "{route} line", "good": "Good service again", "planned": "Planned work", "test": "Alerts are on. You'll hear from us when a saved line changes."},
    "es": {"title": "Cambios en tus líneas", "line": "Línea {route}", "good": "Servicio normal de nuevo", "planned": "Trabajos programados", "test": "Alertas activadas. Te avisaremos cuando cambie una de tus líneas."},
    "zh": {"title": "你的地铁线路有变化", "line": "{route} 线", "good": "已恢复正常运行", "planned": "计划施工", "test": "提醒已开启。你保存的线路有变化时我们会通知你。"},
    "bn": {"title": "আপনার সাবওয়ে লাইনে পরিবর্তন", "line": "{route} লাইন", "good": "আবার ভালো সার্ভিস", "planned": "পরিকল্পিত কাজ", "test": "সতর্কবার্তা চালু। আপনার সেভ করা লাইনে পরিবর্তন হলে জানাব।"},
    "ht": {"title": "Liy ou yo chanje", "line": "Liy {route}", "good": "Bon sèvis ankò", "planned": "Travay planifye", "test": "Avètisman aktive. N ap fè w konnen lè youn nan liy ou sove yo chanje."},
    "ru": {"title": "На ваших линиях изменения", "line": "Линия {route}", "good": "Снова нормальное движение", "planned": "Плановые работы", "test": "Уведомления включены. Мы сообщим, когда на сохранённой линии что-то изменится."},
}
STATUS_TEXT = {
    "es": {"Delays": "Retrasos", "Service Change": "Cambio de servicio", "Suspended": "Suspendido", "Part Suspended": "Suspendido en parte", "Slow Speeds": "Velocidad reducida", "Reduced Service": "Servicio reducido", "Station Notice": "Aviso de estación"},
    "zh": {"Delays": "延误", "Service Change": "服务调整", "Suspended": "停运", "Part Suspended": "部分停运", "Slow Speeds": "减速运行", "Reduced Service": "班次减少", "Station Notice": "车站通知"},
    "bn": {"Delays": "দেরি", "Service Change": "সার্ভিসে পরিবর্তন", "Suspended": "বন্ধ", "Part Suspended": "আংশিক বন্ধ", "Slow Speeds": "ধীর গতি", "Reduced Service": "কম সার্ভিস", "Station Notice": "স্টেশনের নোটিশ"},
    "ht": {"Delays": "Reta", "Service Change": "Chanjman sèvis", "Suspended": "Sispann", "Part Suspended": "Sispann an pati", "Slow Speeds": "Vitès dousman", "Reduced Service": "Mwens sèvis", "Station Notice": "Avi estasyon"},
    "ru": {"Delays": "Задержки", "Service Change": "Изменение движения", "Suspended": "Остановлено", "Part Suspended": "Частично остановлено", "Slow Speeds": "Медленное движение", "Reduced Service": "Реже обычного", "Station Notice": "Объявление станции"},
}
SHORT_NAMES = {"GS": "42 St Shuttle", "FS": "Franklin Av Shuttle", "H": "Rockaway Park Shuttle", "SI": "Staten Island Railway"}

_lock = threading.Lock()
_last_check = None


# ---------- keys ----------

def is_enabled():
    return bool(getattr(settings, "PUSH_VAPID_SECRET", ""))


def _private_key():
    digest = hashlib.sha256(KEY_LABEL + settings.PUSH_VAPID_SECRET.encode()).digest()
    return ec.derive_private_key(int.from_bytes(digest, "big") % (P256_ORDER - 1) + 1, ec.SECP256R1())


def public_key():
    """The key browsers need to subscribe (base64url, uncompressed P-256 point)."""
    raw = _private_key().public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


# ---------- messages ----------

def _status_text(status, lang):
    if status == GOOD_SERVICE:
        return TEXT[lang]["good"]
    if status.startswith("Planned"):
        return TEXT[lang]["planned"]
    return STATUS_TEXT.get(lang, {}).get(status, status)


def build_message(changed, current, lang, headlines=None):
    """The notification for these changed lines, in the subscriber's language.

    When a single line got worse, the MTA's own headline says why ("...because of a
    signal problem at 59 St"), so it goes under the status.
    """
    lang = lang if lang in TEXT else "en"
    lines = [
        f"{SHORT_NAMES.get(r) or TEXT[lang]['line'].format(route=r)}: {_status_text(current[r], lang)}"
        for r in changed
    ]
    headline = (headlines or {}).get(changed[0]) if len(changed) == 1 and current[changed[0]] != GOOD_SERVICE else None
    if headline:
        lines.append(headline if len(headline) <= HEADLINE_CHARS else headline[:HEADLINE_CHARS - 1].rstrip() + "…")
    url = f"/lines/?route={changed[0]}" if len(changed) == 1 else "/lines/"
    return {"title": TEXT[lang]["title"], "body": "\n".join(lines), "url": url, "tag": NOTIFICATION_TAG}


# ---------- sending ----------

SENT, GONE, FAILED = "sent", "gone", "failed"


def send(subscription, message):
    """Deliver one push: SENT, GONE (device unsubscribed, so we forget it) or FAILED (try later)."""
    from py_vapid import Vapid
    from pywebpush import WebPushException, webpush

    try:
        webpush(
            subscription_info={"endpoint": subscription.endpoint, "keys": {"p256dh": subscription.p256dh, "auth": subscription.auth}},
            data=json.dumps(message),
            vapid_private_key=Vapid(private_key=_private_key()),
            vapid_claims={"sub": settings.PUSH_CONTACT},
            ttl=PUSH_TTL_SECONDS,
            timeout=PUSH_TIMEOUT_SECONDS,
        )
    except WebPushException as exc:
        if exc.response is not None and exc.response.status_code in GONE_STATUSES:
            subscription.delete()
            return GONE
        log.warning("Push to %s failed: %s", subscription.endpoint[:60], exc)
        return FAILED
    except Exception as exc:  # network trouble
        log.warning("Push to %s failed: %s", subscription.endpoint[:60], exc)
        return FAILED
    return SENT


def _saved_routes(user):
    return list(user.favorites.filter(kind=Favorite.ROUTE).order_by("created_at").values_list("name", flat=True))


def headlines(now=None):
    """{route: the headline of its most recent alert in effect right now} (MTA wording)."""
    now = now or timezone.now()
    found = {}
    for alert in ServiceAlert.objects.order_by("-start_time"):
        if alert.alert_type in INFO_ONLY_TYPES or not alert.is_active(now):
            continue
        for route in alert.route_list:
            found.setdefault(route, " ".join(alert.header.split()))
    return found


def _current(routes, statuses):
    return {r: statuses.get(r, {}).get("status", GOOD_SERVICE) for r in routes}


def _subscriptions_with_routes():
    # Descend by primary key so new devices wait for the next run. Materialize
    # each page before delivery and capture its boundary before GONE deletes it.
    pending = PushSubscription.objects.order_by("-pk")
    while batch := list(pending[:SUBSCRIPTION_BATCH_SIZE]):
        boundary = batch[-1].pk
        yield from _routes_for_batch(batch)
        if len(batch) < SUBSCRIPTION_BATCH_SIZE:
            break
        pending = PushSubscription.objects.filter(pk__lt=boundary).order_by("-pk")


def _routes_for_batch(subscriptions):
    routes = {sub.user_id: [] for sub in subscriptions}
    favorites = Favorite.objects.filter(user_id__in=routes.keys(), kind=Favorite.ROUTE)
    for user_id, name in favorites.order_by("created_at").values_list("user_id", "name"):
        routes[user_id].append(name)
    for sub in subscriptions:
        yield sub, routes[sub.user_id]


def notify_changes(statuses):
    """Push to every subscriber whose saved lines changed since they last heard. Returns pushes sent."""
    if not is_enabled() or not _lock.acquire(blocking=False):
        return 0  # off, or another check is already running
    sent = 0
    try:
        why = None  # looked up only if someone needs a message
        for sub, routes in _subscriptions_with_routes():
            current = _current(routes, statuses)
            # Lines saved after the last check just start being watched: no alert for them yet.
            changed = [r for r in current if r in sub.last_statuses and sub.last_statuses[r] != current[r]]
            if changed:
                why = headlines() if why is None else why
                result = send(sub, build_message(changed, current, sub.lang, why))
                if result != SENT:
                    continue  # GONE: deleted. FAILED: keep the old statuses so the next check retries.
                sent += 1
                sub.last_sent_at = timezone.now()
            if current != sub.last_statuses or changed:
                sub.last_statuses = current
                sub.save(update_fields=["last_statuses", "last_sent_at"])
    finally:
        _lock.release()
    return sent


def check_soon(statuses):
    """Run notify_changes in the background, at most once a minute (called after each MTA refresh)."""
    global _last_check
    if not is_enabled():
        return
    if _last_check is not None and time.monotonic() - _last_check < CHECK_COOLDOWN_SECONDS:
        return
    _last_check = time.monotonic()
    threading.Thread(target=_notify_quietly, args=(statuses,), daemon=True).start()


def _notify_quietly(statuses):
    try:
        notify_changes(statuses)
    except Exception:  # never let a push problem break anything else
        log.exception("Checking for push alerts failed")


# ---------- API ----------

@require_GET
def push_key_api(request):
    """GET /api/push/key/ -> {"enabled": true, "key": "..."} (enabled false when push is off)."""
    return JsonResponse({"enabled": is_enabled(), "key": public_key() if is_enabled() else None})


def _valid_subscription(endpoint, p256dh, auth):
    """A subscription we may store and later POST to: https on a known push
    service, with well-formed Web Push keys (65-byte P-256 point, 16-byte auth)."""
    if len(endpoint) > MAX_ENDPOINT_LENGTH:
        return False
    url = urlparse(endpoint)
    host = (url.hostname or "").lower()
    if url.scheme != "https" or url.username or url.password or url.port not in (None, 443):
        return False
    if host not in PUSH_HOSTS and not host.endswith(PUSH_HOST_SUFFIXES):
        return False
    try:
        pad = lambda v: v + "=" * (-len(v) % 4)
        point = base64.urlsafe_b64decode(pad(p256dh))
        secret = base64.urlsafe_b64decode(pad(auth))
    except Exception:
        return False
    return len(point) == 65 and point[0] == 4 and len(secret) == 16


def _error(message, status):
    return JsonResponse({"error": message}, status=status)


@firebase_login_required
@require_http_methods(["POST", "DELETE"])
def push_subscriptions_api(request):
    """POST {"subscription": {...}, "lang": "en"} to start alerts on this device; DELETE {"endpoint"} to stop."""
    if not is_enabled():
        return _error("Push alerts aren't set up on this server.", 503)
    try:
        body = json.loads(request.body or b"{}")
    except json.JSONDecodeError:
        return _error("Request body must be JSON.", 400)
    if not isinstance(body, dict):
        return _error("Send a JSON object.", 400)
    user = request.firebase_user

    if request.method == "DELETE":
        PushSubscription.objects.filter(user=user, endpoint=str(body.get("endpoint", ""))).delete()
        return HttpResponse(status=204)

    sub = body.get("subscription") if isinstance(body.get("subscription"), dict) else {}
    keys = sub.get("keys") if isinstance(sub.get("keys"), dict) else {}
    endpoint, p256dh, auth = str(sub.get("endpoint", "")), str(keys.get("p256dh", "")), str(keys.get("auth", ""))
    if not _valid_subscription(endpoint, p256dh, auth):
        return _error("That doesn't look like a push subscription.", 400)
    lang = body.get("lang") if body.get("lang") in LANGS else "en"
    existing = PushSubscription.objects.filter(endpoint=endpoint).first()
    if existing and existing.user_id != user.id:
        # An endpoint belongs to the account that registered it (BUG-40): never
        # reassign another user's device, whatever keys are presented.
        return _error("That doesn't look like a push subscription.", 400)
    if not existing and user.push_subscriptions.count() >= MAX_SUBSCRIPTIONS_PER_USER:
        return _error(f"You can turn on alerts on up to {MAX_SUBSCRIPTIONS_PER_USER} devices.", 400)

    from .mta import route_statuses  # here, not at the top, to keep imports one-way

    subscription, created = PushSubscription.objects.update_or_create(
        endpoint=endpoint,
        defaults={
            "user": user, "p256dh": p256dh, "auth": auth, "lang": lang,
            # Start from what's happening now, so the first alert is about a real change.
            "last_statuses": _current(_saved_routes(user), route_statuses()),
        },
    )
    if created:
        send(subscription, {"title": "NYC Transit Hub", "body": TEXT[lang]["test"], "url": "/lines/", "tag": NOTIFICATION_TAG})
    return JsonResponse({"ok": True, "created": created}, status=201 if created else 200)


@csrf_exempt
@require_http_methods(["GET", "POST"])
def push_run_api(request):
    """Refresh from the MTA (at most once a minute) and push any changes. Safe to call often:
    a push only ever goes out when a saved line's status actually changes."""
    from .mta import route_statuses
    from .views import refresh_if_stale

    # Only the scheduled job, which sends PUSH_RUN_TOKEN, may trigger a run. On Render a
    # missing token fails closed instead of leaving the endpoint open to anyone; local
    # development without the token stays open so the endpoint can be tried by hand.
    expected = os.environ.get("PUSH_RUN_TOKEN", "")
    if not expected and os.environ.get("RENDER"):
        return JsonResponse({"error": "Push runs are not configured."}, status=503)
    if expected:
        import hmac
        given = request.headers.get("X-Push-Run-Token", "")
        if not hmac.compare_digest(given.encode(), expected.encode()):
            return JsonResponse({"error": "Not allowed."}, status=403)
    warning = refresh_if_stale(background_push=False)
    sent = notify_changes(route_statuses())
    return JsonResponse({"enabled": is_enabled(), "sent": sent, "warning": warning})
