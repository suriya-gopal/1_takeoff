"""Each trip keeps one landmark photo of its cover city."""

from datetime import date
from unittest import mock

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from .factories import make_destination, make_traveler, make_trip
from .models import Trip, TripStop


def listed(*files):
    return [{"file": f, "alt": f"View of {f}", "author": "A", "license": "CC0", "source": "https://example.org"} for f in files]


PHOTOS = {"Rome, Italy": listed("rome-1.webp", "rome-2.webp", "rome-3.webp"), "Milan, Italy": listed("milan-1.webp")}


class TripPhotoTests(TestCase):
    def setUp(self):
        patcher = mock.patch("trips.ai.retrieval.city_photos", return_value=PHOTOS)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.owner = make_traveler("poster")
        self.rome, self.milan = make_destination("Rome"), make_destination("Milan")

    def new_trip(self, city, title="Trip"):
        # The photo is chosen once the stops are saved for good ("on commit"), so tests run those callbacks.
        with self.captureOnCommitCallbacks(execute=True):
            trip = make_trip(self.owner, city, title=title)
        return Trip.objects.get(pk=trip.pk)

    def test_trips_to_one_city_get_the_least_used_photo(self):
        chosen = [self.new_trip(self.rome, f"Trip {n}").cover_photo for n in range(4)]
        self.assertEqual(chosen, ["rome-1.webp", "rome-2.webp", "rome-3.webp", "rome-1.webp"])
        self.assertEqual(Trip.objects.get(title="Trip 0").photo["alt"], "View of rome-1.webp")

    def test_a_city_without_photos_leaves_the_drawn_scenery(self):
        trip = self.new_trip(make_destination("Atlantis", "Sea"))
        self.assertEqual(trip.cover_photo, "")
        self.assertIsNone(trip.photo)

    def test_the_photo_changes_only_when_the_cover_city_does(self):
        trip = self.new_trip(self.rome)
        with self.captureOnCommitCallbacks(execute=True):
            TripStop.objects.create(trip=trip, destination=self.milan, position=2, nights=1)
        trip.refresh_from_db()
        self.assertEqual(trip.cover_photo, "rome-1.webp")  # Rome is still first
        with self.captureOnCommitCallbacks(execute=True):
            trip.stops.get(destination=self.rome).delete()
        trip.refresh_from_db()
        self.assertEqual(trip.cover_photo, "milan-1.webp")

    def test_the_command_fills_trips_that_have_none(self):
        trip = make_trip(self.owner, self.rome)  # callbacks not run: like a trip made before photos existed
        self.assertEqual(Trip.objects.get(pk=trip.pk).cover_photo, "")
        call_command("add_trip_photos", verbosity=0)
        self.assertEqual(Trip.objects.get(pk=trip.pk).cover_photo, "rome-1.webp")


class PhotoOnPagesTests(TestCase):
    def setUp(self):
        patcher = mock.patch("trips.ai.retrieval.city_photos", return_value=PHOTOS)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.owner = make_traveler("poster")
        self.rome = make_destination("Rome")
        with self.captureOnCommitCallbacks(execute=True):
            self.trip = make_trip(self.owner, self.rome, start=date(2030, 5, 1), visibility="public",
                                  status="planned", seats_open=2, share_token="secret-token")
        self.client.force_login(self.owner.user)

    def page(self, name, *args):
        return self.client.get(reverse(f"trips:{name}", args=args)).content.decode()

    def test_cards_show_the_photo_lazily_with_alt_text(self):
        for name in ("trip-list", "trip-list-generic", "my-profile"):
            self.assertRegex(self.page(name), r'<img class="cover-photo" src="[^"]*cities/rome-1\.webp" alt="View of rome-1\.webp" loading="lazy"', name)

    def test_a_trip_without_a_photo_keeps_the_drawn_scenery(self):
        Trip.objects.update(cover_photo="")
        html = self.page("trip-list")
        self.assertNotIn("cover-photo", html)
        self.assertIn('viewBox="0 0 120 80"', html)

    def test_the_shared_page_shows_it_with_a_credit_and_the_trip_page_does_not(self):
        html = self.page("shared-trip", "secret-token")
        self.assertIn("cities/rome-1.webp", html)
        self.assertIn("Photo: A, CC0", html)
        self.assertNotIn("img/cities/", self.page("trip-detail", self.trip.pk))

    def test_the_plan_form_shows_no_photo(self):
        html = self.client.get(reverse("trips:trip-create")).content.decode()
        self.assertNotIn("img/cities/", html)

    def test_anyone_can_read_the_credits(self):
        self.client.logout()
        html = self.page("photo-credits")
        for text in ("Rome, Italy", "View of rome-3.webp", "CC0", "https://example.org", "resized"):
            self.assertIn(text, html)
        self.assertIn(reverse("trips:photo-credits"), self.page("terms"))
