"""A visitor who is not signed in sees no member's trip, name or plan."""

from datetime import date, timedelta

from django.test import TestCase
from django.urls import reverse

from .factories import make_destination, make_traveler, make_trip
from .models import Trip


class VisitorPrivacyTests(TestCase):
    def setUp(self):
        self.owner = make_traveler("priya-poster")
        make_trip(self.owner, make_destination("Rome"), title="Rome in spring", visibility=Trip.PUBLIC,
                  status=Trip.PLANNED, start=date.today() + timedelta(days=30), seats_open=2)

    def assert_nothing_personal(self, response):
        for private in ("Rome in spring", "priya", "Priya", "seat"):
            self.assertNotContains(response, private)

    def test_home_shows_no_trips_and_invites_sign_up(self):
        response = self.client.get(reverse("trips:home"))
        self.assert_nothing_personal(response)
        self.assertContains(response, "to see the trips travelers have posted")

    def test_community_pages_need_login(self):
        for name in ("trip-list-generic", "trip-manual"):
            url = reverse("trips:" + name)
            self.assertRedirects(self.client.get(url), f"{reverse('trips:login')}?next={url}",
                                 fetch_redirect_response=False)

    def test_members_still_see_them(self):
        self.client.force_login(make_traveler("viewer").user)
        for name in ("home", "trip-list-generic", "trip-manual"):
            self.assertContains(self.client.get(reverse("trips:" + name)), "Rome in spring", msg_prefix=name)
