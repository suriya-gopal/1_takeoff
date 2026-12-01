"""A trip card says "Your trip" on my own trips and names the owner on everyone else's."""
from datetime import date, timedelta

from django.test import TestCase
from django.urls import reverse

from .factories import SignedInMixin, make_destination, make_traveler, make_trip
from .models import Traveler, Trip


class CardOwnerTests(SignedInMixin, TestCase):
    def cards(self):
        return self.client.get(reverse("trips:trip-list")).content.decode().split("<article")[1:]

    def test_mine_say_your_trip_and_others_name_the_owner(self):
        me, rome = Traveler.objects.get(user__username="viewer"), make_destination("Rome")
        soon = date.today() + timedelta(days=20)
        make_trip(me, rome, "Mine", soon, visibility=Trip.PUBLIC, status=Trip.PLANNED)
        make_trip(make_traveler("poster"), rome, "Theirs", soon + timedelta(days=1), visibility=Trip.PUBLIC, status=Trip.PLANNED)
        mine, theirs = self.cards()
        self.assertIn("Your trip", mine)
        self.assertNotIn("Your trip", theirs)
        self.assertIn(Traveler.objects.get(user__username="poster").display_name, theirs)
