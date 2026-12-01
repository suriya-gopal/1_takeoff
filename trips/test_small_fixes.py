"""Tap targets of at least 44px, and the card block shows where the trip goes."""

import re
from pathlib import Path

from django.conf import settings
from django.test import TestCase

from .factories import make_destination, make_traveler, make_trip
from .models import TripStop

SHARED = Path(settings.BASE_DIR) / "takeoff/ui-ux/static/css/style.css"
HOME = Path(__file__).parent / "static/trips/css/home.css"


def rule(path, selector):
    return re.search(r"(?m)^\s*" + re.escape(selector) + r" \{([^}]*)\}", path.read_text()).group(1)


class TapTargetTests(TestCase):
    def test_chips_and_see_all_are_44px(self):
        self.assertIn("height: 44px", rule(SHARED, ".chip"))
        self.assertIn("min-height: 44px", rule(HOME, ".row-head a"))


class CoverCodeStartTests(TestCase):
    def setUp(self):
        self.owner = make_traveler("poster")
        self.chicago = make_destination("Chicago")
        self.rome = make_destination("Rome")

    def trip(self, **extra):
        trip = make_trip(self.owner, self.rome, nights=2, **extra)
        TripStop.objects.create(trip=trip, destination=self.chicago, position=0, nights=1)
        return trip

    def test_a_first_stop_that_is_the_starting_city_is_skipped(self):
        self.assertEqual(self.trip(origin_city="chicago ").cover_code, "ROM")

    def test_the_owners_home_city_is_skipped_too(self):
        self.owner.home_city = self.chicago
        self.owner.save()
        self.assertEqual(self.trip().cover_code, "ROM")

    def test_a_typed_origin_wins_over_the_home_city(self):
        self.owner.home_city = self.chicago
        self.owner.save()
        self.assertEqual(self.trip(origin_city="Boston").cover_code, "CHI")

    def test_a_trip_that_stays_home_keeps_its_city(self):
        trip = make_trip(self.owner, self.chicago, origin_city="Chicago")
        self.assertEqual(trip.cover_code, "CHI")


class ServiceWorkerFreshFilesTests(TestCase):
    def test_static_files_are_checked_with_the_server_before_a_saved_copy_is_used(self):
        # A plain fetch() may be answered by the browser's own cache, which kept an old style.css after a release.
        script = self.client.get("/sw.js").content.decode()
        self.assertIn('fetch(request, { cache: "no-cache" })', script)
        self.assertNotIn('"takeoff-v2"', script)   # a new version drops the files saved by the old script
