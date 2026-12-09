"""The signed-out Home shows nothing from inside the app: the destination row it once had is gone."""

from datetime import date, timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .factories import SignedInMixin, make_destination, make_traveler, make_trip
from .models import Traveler, Trip


class VisitorHomeTests(SignedInMixin, TestCase):
    def setUp(self):
        super().setUp()
        owner = make_traveler("poster")
        make_trip(owner, make_destination("Rome"), title="Rome in spring", visibility=Trip.PUBLIC, status=Trip.PLANNED,
                  start=date.today() + timedelta(days=30))

    def test_a_visitor_gets_no_destination_row(self):
        self.client.logout()
        html = self.client.get(reverse("trips:home")).content.decode()
        for gone in ("data-row-prev", "Recommended for you", "dest-card"):
            self.assertNotIn(gone, html)
