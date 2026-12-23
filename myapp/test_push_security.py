"""MU-10 / BUG-40: push subscription ownership and endpoint validation."""
import json
from unittest.mock import patch

from django.test import TestCase, override_settings

from . import firebase_auth, push
from .models import PushSubscription
from .test_favorites import CONFIG, auth, fake_verify
from .test_upgrade import SUBSCRIPTION, SUB_URL, statuses


@override_settings(FIREBASE_WEB_CONFIG=CONFIG, PUSH_VAPID_SECRET="test-secret")
@patch.object(firebase_auth, "verify_id_token", side_effect=fake_verify)
@patch("myapp.push.send", return_value=push.SENT)
@patch("myapp.mta.route_statuses", return_value=statuses(A="Delays"))
class PushOwnershipTests(TestCase):
    def post(self, body, uid):
        return self.client.post(SUB_URL, body, content_type="application/json", **auth(uid))

    def test_foreign_endpoint_is_never_reassigned(self, *_):
        self.assertEqual(self.post({"subscription": SUBSCRIPTION}, "alice").status_code, 201)
        response = self.post({"subscription": SUBSCRIPTION}, "bob")
        self.assertEqual(response.status_code, 400)
        sub = PushSubscription.objects.get()
        self.assertEqual(sub.user.username, "alice")

    def test_ssrf_and_malformed_subscriptions_rejected(self, *_):
        keys = SUBSCRIPTION["keys"]
        bad = [
            {"endpoint": "https://169.254.169.254/latest/meta-data/", "keys": keys},
            {"endpoint": "https://evil.example.com/push", "keys": keys},
            {"endpoint": "https://fcm.googleapis.com@evil.example.com/push", "keys": keys},
            {"endpoint": "https://fcm.googleapis.com:8443/push", "keys": keys},
            {"endpoint": "https://fcm.googleapis.com/push", "keys": {"p256dh": "pub", "auth": "secret"}},
            {"endpoint": "https://fcm.googleapis.com/push", "keys": {"p256dh": keys["p256dh"], "auth": "AAEC"}},
        ]
        for sub in bad:
            self.assertEqual(self.post({"subscription": sub}, "alice").status_code, 400, sub)
        self.assertFalse(PushSubscription.objects.exists())

    def test_known_push_services_accepted(self, *_):
        for i, host in enumerate(["fcm.googleapis.com", "updates.push.services.mozilla.com",
                                  "web.push.apple.com", "db5.notify.windows.com"]):
            sub = {"endpoint": f"https://{host}/push/{i}", "keys": SUBSCRIPTION["keys"]}
            self.assertEqual(self.post({"subscription": sub}, "alice").status_code, 201, host)
