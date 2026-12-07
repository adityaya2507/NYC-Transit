"""The one-time Render Postgres -> Neon copy (migration 0005)."""
import os
from unittest import mock

from django.apps import apps
from django.test import TestCase

from myapp import db_copy


class NeonGuardTests(TestCase):
    def test_no_old_database_and_not_neon_does_nothing(self):
        with mock.patch.dict(os.environ, {"DATABASE_URL": "postgresql://x@render/db"}):
            self.assertEqual(db_copy.copy_old_data(apps, "default"), {})

    def test_moving_to_neon_without_old_database_stops_the_deploy(self):
        with mock.patch.dict(os.environ, {"DATABASE_URL": "postgresql://u@ep-x.us-east-2.aws.neon.tech/neondb"}):
            with self.assertRaises(db_copy.CopyError):
                db_copy.copy_old_data(apps, "default")

    def test_skip_flag_allows_starting_empty(self):
        env = {"DATABASE_URL": "postgresql://u@ep-x.neon.tech/neondb", "SKIP_DATA_COPY": "1"}
        with mock.patch.dict(os.environ, env):
            self.assertEqual(db_copy.copy_old_data(apps, "default"), {})
