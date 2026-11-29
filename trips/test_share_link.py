"""A read-only link to a trip that opens without an account, created and switched off by the owner."""

from django.test import TestCase
from django.urls import reverse

from .factories import make_destination, make_traveler, make_trip
from .models import ItineraryItem


class ShareLinkTests(TestCase):
    def setUp(self):
        self.owner = make_traveler("alicia-owner")
        self.trip = make_trip(self.owner, make_destination("Rome"), title="Rome in spring")
        ItineraryItem.objects.create(stop=self.trip.stops.get(), day_number=1, title="Pantheon visit",
                                     category=ItineraryItem.ACTIVITY, notes="confirmation XK42",
                                     booking_status=ItineraryItem.BOOKED)
        self.client.force_login(self.owner.user)
        self.url = reverse("trips:trip-share", args=[self.trip.pk])

    def share(self):
        self.client.post(self.url, {"action": "create"})
        self.trip.refresh_from_db()
        return reverse("trips:shared-trip", args=[self.trip.share_token])

    def test_no_trip_is_shared_until_the_owner_asks(self):
        self.assertEqual(self.trip.share_token, "")

    def test_the_link_opens_signed_out_with_the_plan_only(self):
        link = self.share()
        self.client.logout()
        response = self.client.get(link)
        for shown in ("Rome in spring", "Pantheon visit", "Rome"):
            self.assertContains(response, shown)
        for hidden in ("XK42", "alicia", "Alicia", "Booked", "per person"):
            self.assertNotContains(response, hidden)
        self.assertContains(response, 'name="robots" content="noindex"')

    def test_the_token_is_long_and_stays_the_same_until_stopped(self):
        link = self.share()
        self.assertGreaterEqual(len(self.trip.share_token), 20)
        self.assertEqual(self.share(), link)

    def test_stopping_kills_the_link(self):
        link = self.share()
        self.client.post(self.url, {"action": "stop"})
        self.assertEqual(self.client.get(link).status_code, 404)

    def test_only_the_owner_can_create_or_stop(self):
        self.client.force_login(make_traveler("mallory").user)
        self.assertEqual(self.client.post(self.url, {"action": "create"}).status_code, 404)
        self.trip.refresh_from_db()
        self.assertEqual(self.trip.share_token, "")

    def test_the_owner_sees_the_link_on_the_trip_page(self):
        link = self.share()
        self.assertContains(self.client.get(self.trip.get_absolute_url()), "http://testserver" + link)
