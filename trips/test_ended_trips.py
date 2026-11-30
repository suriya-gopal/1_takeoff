"""The Trips page lists trips that are still to come or under way. Ended ones stay in Profile."""
from datetime import date, timedelta

from django.test import TestCase
from django.urls import reverse

from .factories import SignedInMixin, make_destination, make_traveler, make_trip
from .models import JoinRequest, Traveler, Trip


class EndedTripsTests(SignedInMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.me = Traveler.objects.get(user__username="viewer")
        other, rome, today = make_traveler("poster"), make_destination("Rome"), date.today()

        def trip(owner, title, ends_in, **kw):
            end = today + timedelta(days=ends_in)
            return make_trip(owner, rome, title, end - timedelta(days=3), nights=3, visibility=Trip.PUBLIC, **kw)

        trip(other, "Ahead", 10, status=Trip.PLANNED)
        trip(other, "Ends today", 0, status=Trip.PLANNED)
        trip(other, "Date passed", -1, status=Trip.PLANNED)
        trip(self.me, "Mine, over", -30, status=Trip.COMPLETED)
        joined = trip(other, "Joined, over", -20, status=Trip.COMPLETED)
        JoinRequest.objects.create(trip=joined, requester=self.me, status=JoinRequest.ACCEPTED)

    def test_trips_page_leaves_out_ended_trips(self):
        titles = {t.title for t in self.client.get(reverse("trips:trip-list")).context["trips"]}
        self.assertEqual(titles, {"Ahead", "Ends today"})

    def test_profile_still_has_the_ones_i_took_part_in(self):
        page = self.client.get(reverse("trips:my-profile"))
        self.assertContains(page, "Mine, over")
        self.assertContains(page, "Joined, over")
