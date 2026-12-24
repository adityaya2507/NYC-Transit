"""Tests for the map, station pages, installable app and push alerts."""
import base64
import json
from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from . import firebase_auth, push
from .map_data import build_route_paths, distance_km, route_paths
from .models import Favorite, PushSubscription
from .stations import catalog
from .test_favorites import CONFIG, auth, fake_verify

SUB_URL = "/api/push/subscriptions/"
SUBSCRIPTION = {"endpoint": "https://fcm.googleapis.com/fcm/send/abc", "keys": {"p256dh": "BAABAgMEBQYHCAkKCwwNDg8QERITFBUWFxgZGhscHR4fICEiIyQlJicoKSorLC0uLzAxMjM0NTY3ODk6Ozw9Pj8", "auth": "AAECAwQFBgcICQoLDA0ODw"}}


def statuses(**by_route):
    return {r: {"status": s} for r, s in by_route.items()}


class MapDataTests(TestCase):
    def test_every_station_has_coordinates_in_new_york(self):
        for station in catalog()["stations"]:
            self.assertTrue(40.4 < station["lat"] < 41.0 and -74.3 < station["lon"] < -73.6, station["name"])

    def test_each_line_is_drawn_through_all_of_its_stations(self):
        stations = {s["id"]: s for s in catalog()["stations"]}
        for route, stretches in route_paths().items():
            drawn = {sid for stretch in stretches for sid in stretch}
            expected = {sid for sid, s in stations.items() if route in s["lines"]}
            self.assertEqual(drawn, expected, route)

    def test_neighbouring_stops_are_close_together(self):
        # A long hop would mean the line was drawn across the city in the wrong order.
        stations = {s["id"]: s for s in catalog()["stations"]}
        for route, stretches in route_paths().items():
            for stretch in stretches:
                for a, b in zip(stretch, stretch[1:]):
                    hop = distance_km(*((stations[x]["lat"], stations[x]["lon"]) for x in (a, b)))
                    self.assertLess(hop, 9, f"{route}: {stations[a]['name']} -> {stations[b]['name']}")

    def test_branches_split_and_rejoin_at_the_closest_ends(self):
        stations = [
            {"id": "1", "lines": ["X"], "gtfs_stop_ids": ["Z01"], "lat": 40.70, "lon": -74.0},
            {"id": "2", "lines": ["X"], "gtfs_stop_ids": ["Z02"], "lat": 40.71, "lon": -74.0},
            {"id": "3", "lines": ["X"], "gtfs_stop_ids": ["Y01"], "lat": 40.72, "lon": -74.0},
            {"id": "4", "lines": ["X"], "gtfs_stop_ids": ["Y02", "Z09"], "lat": 40.73, "lon": -74.0},
            {"id": "5", "lines": ["X"], "gtfs_stop_ids": ["Y03"], "lat": 40.74, "lon": -74.0},
            {"id": "6", "lines": ["X"], "gtfs_stop_ids": ["Y04"], "lat": 40.75, "lon": -74.0},
        ]
        paths = build_route_paths(stations)["X"]
        self.assertIn(["1", "2"], paths)
        self.assertIn(["3", "4", "5", "6"], paths)  # station 4 sits on both trunks; it goes with the busier one
        self.assertIn(["3", "2"], paths)  # the shortest link between the two stretches

    def test_map_api(self):
        data = self.client.get("/api/map/").json()
        self.assertGreater(len(data["stations"]), 400)
        self.assertEqual(set(data["stations"][0]), {"id", "name", "borough", "lines", "accessibility", "lat", "lon"})
        self.assertIn("A", data["paths"])


class PageTests(TestCase):
    def test_map_page(self):
        response = self.client.get("/map/")
        self.assertContains(response, 'id="map"')
        self.assertContains(response, 'data-page="map"')
        # OpenStreetMap blocks tiles requested without a Referer.
        self.assertEqual(response["Referrer-Policy"], "strict-origin-when-cross-origin")

    def test_station_page(self):
        station = catalog()["stations"][0]
        response = self.client.get(f"/station/{station['id']}/")
        self.assertContains(response, station["name"])
        self.assertContains(response, f'data-station-id="{station["id"]}"')

    def test_unknown_station_is_404(self):
        self.assertEqual(self.client.get("/station/nope/").status_code, 404)

    def test_station_page_lists_transfers_inside_the_station(self):
        response = self.client.get("/station/317/")  # Times Sq-42 St (1 2 3)
        self.assertContains(response, 'id="transfers"')
        self.assertContains(response, "myapp/stations.css")
        data = response.context["station"]
        changes = {x["id"]: x for x in data["transfers"]}
        self.assertTrue(changes, "Times Sq joins other platforms")
        self.assertTrue(any("7" in x["lines"] for x in changes.values()))
        self.assertTrue(all(x["minutes"] >= 1 for x in changes.values()))

    def test_service_worker_is_served_from_the_root(self):
        response = self.client.get("/sw.js")
        self.assertEqual(response["Content-Type"], "text/javascript")
        self.assertEqual(response["Service-Worker-Allowed"], "/")
        self.assertIn(b"showNotification", response.content)

    def test_manifest(self):
        data = self.client.get("/manifest.webmanifest").json()
        self.assertEqual(data["display"], "standalone")
        self.assertTrue(any(i.get("purpose") == "maskable" for i in data["icons"]))


@override_settings(PUSH_VAPID_SECRET="test-secret")
class PushKeyTests(TestCase):
    def test_key_is_a_stable_p256_public_key(self):
        data = self.client.get("/api/push/key/").json()
        self.assertTrue(data["enabled"])
        raw = base64.urlsafe_b64decode(data["key"] + "==")
        self.assertEqual((len(raw), raw[0]), (65, 4))  # uncompressed point
        self.assertEqual(data["key"], push.public_key())

    @override_settings(PUSH_VAPID_SECRET="")
    def test_off_without_a_secret(self):
        self.assertEqual(self.client.get("/api/push/key/").json(), {"enabled": False, "key": None})


@override_settings(FIREBASE_WEB_CONFIG=CONFIG, PUSH_VAPID_SECRET="test-secret")
@patch.object(firebase_auth, "verify_id_token", side_effect=fake_verify)
@patch("myapp.push.send", return_value=push.SENT)
@patch("myapp.mta.route_statuses", return_value=statuses(A="Delays"))
class PushSubscriptionApiTests(TestCase):
    def post(self, body, uid="alice"):
        return self.client.post(SUB_URL, body, content_type="application/json", **auth(uid))

    def test_requires_sign_in(self, *_):
        self.assertEqual(self.client.post(SUB_URL, {}, content_type="application/json").status_code, 401)

    def test_subscribe_records_current_statuses_and_sends_a_welcome(self, _statuses, send, _verify):
        self.client.get("/api/favorites/", **auth())  # creates alice
        Favorite.objects.create(user=get_user_model().objects.get(username="alice"), kind="route", name="A")
        response = self.post({"subscription": SUBSCRIPTION, "lang": "es"})
        self.assertEqual(response.status_code, 201)
        sub = PushSubscription.objects.get()
        self.assertEqual((sub.lang, sub.last_statuses), ("es", {"A": "Delays"}))
        send.assert_called_once()
        self.assertEqual(self.post({"subscription": SUBSCRIPTION}).status_code, 200)  # again: no duplicate
        self.assertEqual(PushSubscription.objects.count(), 1)

    def test_rejects_junk(self, *_):
        self.assertEqual(self.post({"subscription": {"endpoint": "http://insecure"}}).status_code, 400)
        self.assertEqual(self.post({"subscription": "nope"}).status_code, 400)

    def test_unsubscribe_only_removes_your_own(self, *_):
        self.post({"subscription": SUBSCRIPTION}, uid="alice")
        bob = self.client.delete(SUB_URL, {"endpoint": SUBSCRIPTION["endpoint"]}, content_type="application/json", **auth("bob"))
        self.assertEqual(bob.status_code, 204)
        self.assertEqual(PushSubscription.objects.count(), 1)
        self.client.delete(SUB_URL, {"endpoint": SUBSCRIPTION["endpoint"]}, content_type="application/json", **auth("alice"))
        self.assertEqual(PushSubscription.objects.count(), 0)

    @override_settings(PUSH_VAPID_SECRET="")
    def test_503_when_push_is_off(self, *_):
        self.assertEqual(self.post({"subscription": SUBSCRIPTION}).status_code, 503)


@override_settings(PUSH_VAPID_SECRET="test-secret")
class NotifyChangesTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create(username="alice")
        for route in ("A", "L"):
            Favorite.objects.create(user=self.user, kind="route", name=route)
        self.sub = PushSubscription.objects.create(
            user=self.user, endpoint="https://push.example.com/1", p256dh="k", auth="a",
            last_statuses={"A": "Good Service", "L": "Good Service"},
        )

    @patch("myapp.push.send", return_value=push.SENT)
    def test_pushes_only_the_lines_that_changed(self, send):
        self.assertEqual(push.notify_changes(statuses(A="Delays")), 1)
        message = send.call_args[0][1]
        self.assertEqual(message["body"], "A line: Delays")
        self.assertEqual(message["url"], "/lines/?route=A")
        self.sub.refresh_from_db()
        self.assertEqual(self.sub.last_statuses, {"A": "Delays", "L": "Good Service"})
        # Same data again: nothing new, nothing sent.
        self.assertEqual(push.notify_changes(statuses(A="Delays")), 0)
        self.assertEqual(send.call_count, 1)

    @patch("myapp.push.send", return_value=push.SENT)
    def test_a_newly_saved_line_is_watched_without_an_alert(self, send):
        Favorite.objects.create(user=self.user, kind="route", name="G")
        push.notify_changes(statuses(G="Delays"))
        send.assert_not_called()
        self.sub.refresh_from_db()
        self.assertEqual(self.sub.last_statuses["G"], "Delays")

    @patch("myapp.push.send", return_value=push.FAILED)
    def test_a_failed_push_is_retried_next_time(self, send):
        push.notify_changes(statuses(A="Delays"))
        push.notify_changes(statuses(A="Delays"))
        self.assertEqual(send.call_count, 2)

    def test_message_text(self):
        self.assertEqual(push.build_message(["A"], {"A": "Good Service"}, "en")["body"], "A line: Good service again")
        self.assertEqual(push.build_message(["GS"], {"GS": "Planned - Part Suspended"}, "en")["body"], "42 St Shuttle: Planned work")
        spanish = push.build_message(["A", "L"], {"A": "Delays", "L": "Delays"}, "es")
        self.assertEqual(spanish["body"], "Línea A: Retrasos\nLínea L: Retrasos")
        self.assertEqual(spanish["url"], "/lines/")

    def test_device_that_unsubscribed_is_forgotten(self):
        from pywebpush import WebPushException

        gone = WebPushException("gone", response=MagicMock(status_code=410))
        with patch("pywebpush.webpush", side_effect=gone):
            self.assertEqual(push.send(self.sub, {"title": "t"}), push.GONE)
        self.assertFalse(PushSubscription.objects.exists())

    def test_real_send_signs_with_our_key(self):
        with patch("pywebpush.webpush") as webpush:
            self.assertEqual(push.send(self.sub, {"title": "t"}), push.SENT)
        kwargs = webpush.call_args.kwargs
        self.assertEqual(json.loads(kwargs["data"]), {"title": "t"})
        self.assertEqual(kwargs["subscription_info"]["keys"], {"p256dh": "k", "auth": "a"})

    @patch("myapp.views.sync_alerts", side_effect=OSError("offline in tests"))
    @patch("myapp.push.send", return_value=push.SENT)
    def test_run_endpoint_checks_even_when_the_mta_is_down(self, send, _sync):
        from . import views

        views._last_attempt = None
        response = self.client.get("/api/push/run/").json()
        self.assertTrue(response["enabled"])
        self.assertIn("offline in tests", response["warning"])
