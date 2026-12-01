from datetime import date, timedelta

from django.test import TestCase
from django.urls import reverse

from trips.factories import make_destination, make_traveler, make_trip
from trips.models import Trip


class MyTripsTests(TestCase):
    def setUp(self):
        me = make_traveler("mytrips")
        rome = make_destination("Rome")
        for i in range(15):   # made in this order, so "Trip 14" is the newest
            make_trip(me, rome, f"Trip {i:02d}", date.today() + timedelta(days=30 + i))
        self.client.force_login(me.user)

    def test_profile_shows_the_three_newest_and_a_view_all_link(self):
        response = self.client.get(reverse("trips:my-profile"))
        self.assertEqual([t.title for t in response.context["recent_trips"]], ["Trip 14", "Trip 13", "Trip 12"])
        self.assertNotContains(response, "Trip 11")
        self.assertContains(response, reverse("trips:my-trips"))
        self.assertContains(response, "View all")

    def test_the_all_trips_page_has_every_trip_12_at_a_time(self):
        url = reverse("trips:my-trips")
        self.assertEqual(len(self.client.get(url).context["trips_page"]), 12)
        self.assertEqual(len(self.client.get(url, {"page": 2}).context["trips_page"]), 3)

    def test_no_view_all_when_everything_is_already_shown(self):
        Trip.objects.exclude(title__in=["Trip 00", "Trip 01"]).delete()
        self.assertNotContains(self.client.get(reverse("trips:my-profile")), "View all")

    def test_signed_out_visitors_are_sent_to_log_in(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse("trips:my-trips")).status_code, 302)
