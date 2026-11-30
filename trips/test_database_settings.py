"""PostgreSQL is the database, and its driver is listed in the requirements."""

from pathlib import Path

from django.conf import settings
from django.db import connection
from django.test import TestCase


class DatabaseTests(TestCase):
    def test_runs_on_postgresql(self):
        self.assertEqual(connection.vendor, "postgresql")

    def test_driver_is_a_requirement(self):
        self.assertIn("psycopg[binary]", (Path(settings.BASE_DIR) / "requirements.txt").read_text())
