"""The signed-out Home keeps a swipeable row of destinations with two arrow buttons."""

from datetime import date, timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .factories import SignedInMixin, make_destination, make_traveler, make_trip
from .models import Traveler, Trip


class HomeRowArrowTests(SignedInMixin, TestCase):
    """Step 2: each Home row has a title on the left and two arrow buttons that scroll the row."""

    def setUp(self):
        super().setUp()
        owner = make_traveler("poster")
        make_trip(owner, make_destination("Rome"), title="Rome in spring", visibility=Trip.PUBLIC, status=Trip.PLANNED,
                  start=date.today() + timedelta(days=30))

    def home(self):
        self.client.logout()
        return self.client.get(reverse("trips:home")).content.decode()

    def test_the_recommended_row_gets_two_named_arrows(self):
        html = self.home()
        self.assertEqual(html.count("data-row-prev"), 1)
        self.assertEqual(html.count("data-row-next"), 1)
        self.assertIn('aria-label="Scroll Recommended for you left"', html)
        self.assertIn('aria-label="Scroll Recommended for you right"', html)


    def test_arrow_script_is_shipped(self):
        from django.contrib.staticfiles import finders
        with open(finders.find("trips/js/app.js")) as f:
            self.assertIn("data-row-prev", f.read())
