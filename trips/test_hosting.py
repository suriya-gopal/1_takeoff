"""Production set-up: files served by the app itself, a long enough request timeout, and the right visitor address."""

import importlib
import runpy
from pathlib import Path

from django.conf import settings
from django.test import RequestFactory, SimpleTestCase, override_settings

from .access import client_address

ROOT = Path(settings.BASE_DIR)


class ProductionSettingsTests(SimpleTestCase):
    def test_whitenoise_serves_the_static_files(self):
        production = importlib.import_module("takeoff.settings.production")
        self.assertEqual(production.MIDDLEWARE[1], "whitenoise.middleware.WhiteNoiseMiddleware")
        self.assertIn("whitenoise", production.STORAGES["staticfiles"]["BACKEND"])
        self.assertFalse(production.DEBUG)

    def test_errors_are_written_to_the_server_log(self):
        production = importlib.import_module("takeoff.settings.production")
        self.assertIn("console", production.LOGGING["loggers"]["django"]["handlers"])

    def test_gunicorn_allows_a_long_draft_and_loads_the_model_once(self):
        config = runpy.run_path(str(ROOT / "gunicorn.conf.py"))
        self.assertGreaterEqual(config["timeout"], 300)   # a 15-day draft takes about 2 minutes on a laptop
        self.assertEqual(config["workers"], 1)            # each worker would hold its own copy of the model

    def test_the_packages_are_listed(self):
        names = (ROOT / "requirements.txt").read_text()
        self.assertIn("gunicorn", names)
        self.assertIn("whitenoise", names)


class ClientAddressTests(SimpleTestCase):
    def request(self):
        return RequestFactory().get("/", REMOTE_ADDR="127.0.0.1", HTTP_X_FORWARDED_FOR="9.9.9.9, 203.0.113.5")

    def test_the_header_is_ignored_unless_there_is_a_proxy(self):
        self.assertEqual(client_address(self.request()), "127.0.0.1")

    @override_settings(BEHIND_PROXY=True)
    def test_behind_a_proxy_the_address_it_added_is_used(self):
        # Only the last entry is written by our proxy; anything before it came from the visitor and can be made up.
        self.assertEqual(client_address(self.request()), "203.0.113.5")
