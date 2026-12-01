"""Every action says whether it worked."""
from datetime import date, timedelta

from django.contrib.auth.models import User
from django.contrib.messages import get_messages
from django.test import TestCase
from django.urls import reverse

from .factories import SignedInMixin, make_destination, make_traveler, make_trip
from .models import Trip


def said(response):
    return [str(m) for m in get_messages(response.wsgi_request)]


class ActionConfirmationTests(SignedInMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.rome = make_destination("Rome")
        self.trip = make_trip(make_traveler("poster"), self.rome, "Italy loop", date.today() + timedelta(days=30),
                              visibility=Trip.PUBLIC, status=Trip.PLANNED, seats_open=2)

    def follow(self, url, data):
        return said(self.client.post(url, data, follow=True))

    def test_liking_and_unliking(self):
        url = reverse("trips:trip-like", args=[self.trip.pk])
        self.assertIn("Added to your likes.", self.follow(url, {}))
        self.assertIn("Removed from your likes.", self.follow(url, {}))

    def test_request_to_join_sent_or_not(self):
        url = self.trip.get_absolute_url()
        self.assertIn("Request sent.", self.follow(url, {"message": "Hi"}))
        self.assertIn("Request not sent. See the note below.", self.follow(url, {"message": "Hi"}))

    def test_planning_a_trip_saved_or_not(self):
        url = reverse("trips:trip-create")
        start = date.today() + timedelta(days=5)
        data = {"title": "First trip", "start_date": start.isoformat(), "end_date": (start + timedelta(days=3)).isoformat(),
                "budget_min_usd": "100", "budget_max_usd": "200", "group_size": "1", "seats_open": "0", "stop_1": self.rome.pk}
        self.assertIn("Trip saved.", self.follow(url, data))
        self.assertIn("Trip not saved. Check the fields marked below.", self.follow(url, dict(data, title="")))

    def test_pages_carry_the_marker_that_makes_the_message_disappear(self):
        page = self.client.post(reverse("trips:trip-like", args=[self.trip.pk]),
                                {"next": reverse("trips:trip-list-generic")}, follow=True)
        self.assertContains(page, 'class="flash-messages" role="status" data-toast')


class AccountConfirmationTests(TestCase):
    def test_log_in_sign_up_and_log_out(self):
        User.objects.create_user("asha", password="secret-pass-123")
        response = self.client.post(reverse("trips:login"), {"username": "asha", "password": "secret-pass-123"}, follow=True)
        self.assertIn("You are logged in.", said(response))
        self.assertIn("You are logged out.", said(self.client.post(reverse("trips:logout"), follow=True)))
        response = self.client.post(reverse("trips:signup"), {
            "username": "new1", "email": "new1@example.com", "agree": "on",
            "password1": "a-Strong-pass-123", "password2": "a-Strong-pass-123"}, follow=True)
        self.assertIn("Your account is ready.", said(response))
