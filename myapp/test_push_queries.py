"""Fan-out query budget and delivery invariants. No network calls."""
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from . import push


@override_settings(PUSH_VAPID_SECRET="fixture")
class PushQueryTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create(username="one")
        self.other = get_user_model().objects.create(username="two")
        self.send = self.enterContext(patch.object(push, "send", return_value=push.SENT))
        self.favorite(self.user, "B")
        self.favorite(self.user, "A")

    def favorite(self, user, name):
        push.Favorite.objects.create(user=user, kind=push.Favorite.ROUTE, name=name)

    def device(self, user, name, **statuses):
        return push.PushSubscription.objects.create(
            user=user, endpoint=f"https://example.invalid/{name}", last_statuses=statuses)

    def test_reads_independent_of_devices_within_batch(self):
        for i in range(100):
            self.device(self.user, i, A=push.GOOD_SERVICE, B=push.GOOD_SERVICE)
            if i in (0, 99):
                with self.assertNumQueries(2):
                    self.assertEqual(push.notify_changes({}), 0)
        self.send.assert_not_called()

    def test_owner_filter_order_and_initialization(self):
        self.favorite(self.other, "C")
        first = self.device(self.user, 1, A="Delays", B="Delays")
        other = self.device(self.other, 2, A="Delays")
        with patch.object(push, "build_message", wraps=push.build_message) as build:
            self.assertEqual(push.notify_changes({}), 1)
            self.assertEqual(build.call_args.args[0], ["B", "A"])
        self.assertEqual(self.send.call_args.args[0], first)
        other.refresh_from_db()
        self.assertEqual(other.last_statuses, {"C": push.GOOD_SERVICE})
        self.assertEqual(push.notify_changes({}), 0)

    def test_empty_favorites(self):
        self.device(self.other, 1, A="Delays")
        self.assertEqual(push.notify_changes({}), 0)
        self.send.assert_not_called()
        self.assertEqual(push.PushSubscription.objects.get().last_statuses, {})

    def test_retry_and_gone(self):
        device = self.device(self.user, 1, A="Delays")
        self.send.side_effect = [push.FAILED, push.SENT]
        self.assertEqual(push.notify_changes({}), 0)
        device.refresh_from_db()
        self.assertEqual(device.last_statuses, {"A": "Delays"})
        self.assertEqual(push.notify_changes({}), 1)

        def gone(sub, message):
            sub.delete()
            return push.GONE

        self.send.side_effect = gone
        self.assertEqual(push.notify_changes({"A": {"status": "Delays"}}), 0)
        self.assertFalse(push.PushSubscription.objects.exists())

    @patch.object(push, "SUBSCRIPTION_BATCH_SIZE", 2)
    def test_boundary_deletion_and_new_device_during_delivery(self):
        devices = [self.device(self.user, i, A="Delays") for i in range(5)]
        seen = []

        def deliver(sub, message):
            seen.append(sub.pk)
            if sub.pk == devices[3].pk:
                sub.delete()
                self.device(self.user, "new", A="Delays")
                return push.GONE
            return push.SENT

        self.send.side_effect = deliver
        self.assertEqual(push.notify_changes({}), 4)
        self.assertCountEqual(seen, [device.pk for device in devices])
        self.assertEqual(push.notify_changes({}), 1)

    def test_query_budget_across_full_page_and_tail(self):
        # The same owner occurs on both sides of the boundary. No user join
        # or per-device favorites query should appear on the second page.
        rows = []
        for i in range(push.SUBSCRIPTION_BATCH_SIZE + 1):
            owner = self.user if i % 2 == 0 else self.other
            statuses = {"A": push.GOOD_SERVICE, "B": push.GOOD_SERVICE} if owner == self.user else {}
            rows.append(push.PushSubscription(
                user=owner, endpoint=f"https://example.invalid/{i}", last_statuses=statuses))
        push.PushSubscription.objects.bulk_create(rows)
        with self.assertNumQueries(4):
            self.assertEqual(push.notify_changes({}), 0)
        self.send.assert_not_called()
