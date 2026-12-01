"""Sample members and trips for showing the app: realistic names, valid ratings, and removable as one set."""

from io import StringIO

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase

from .models import Traveler, Trip, TripLike, TripRating


def seed(*args):
    call_command("seed_showcase", *args, stdout=StringIO())


class SeedShowcaseTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("viewer", "viewer@example.com", "pw")
        self.viewer = Traveler.for_user(self.user)
        seed("--member", "viewer")

    def test_trips_look_real_and_every_rating_is_allowed(self):
        self.assertGreaterEqual(Trip.objects.count(), 10)
        for trip in Trip.objects.all():
            self.assertNotRegex(trip.title.lower(), "demo|sample|test")
            self.assertTrue(trip.stops.exists(), trip.title)
        for rating in TripRating.objects.all():
            self.assertTrue(rating.trip.can_rate(rating.traveler), rating.trip.title)
        self.assertTrue(TripLike.objects.exists())

    def test_sample_accounts_cannot_log_in_and_carry_no_verified_tick(self):
        for traveler in Traveler.objects.exclude(pk=self.viewer.pk):
            self.assertFalse(traveler.user.has_usable_password())
            self.assertFalse(traveler.is_domain_verified)

    def test_the_member_has_one_finished_trip_left_to_rate(self):
        rateable = [t for t in Trip.objects.all() if t.can_rate(self.viewer)]
        self.assertEqual(len(rateable), 1)
        self.assertFalse(rateable[0].ratings.filter(traveler=self.viewer).exists())

    def test_running_twice_adds_nothing_and_remove_takes_it_all_back(self):
        before = (Trip.objects.count(), User.objects.count(), TripRating.objects.count())
        seed("--member", "viewer")
        self.assertEqual((Trip.objects.count(), User.objects.count(), TripRating.objects.count()), before)
        seed("--remove")
        self.assertEqual(Trip.objects.count(), 0)
        self.assertEqual(list(User.objects.values_list("username", flat=True)), ["viewer"])
