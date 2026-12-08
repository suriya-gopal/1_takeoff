"""Things that went wrong in the load test: duplicate submissions and too many AI requests at once."""

import datetime
from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import cache
from django.db import IntegrityError
from django.test import TestCase, override_settings
from django.urls import reverse

from .ai import model
from .factories import make_destination, make_traveler, make_trip
from .models import Trip


class DuplicateTripTests(TestCase):
    def setUp(self):
        self.me = make_traveler("alice")
        self.client.force_login(self.me.user)
        city = make_destination("Rome", "Italy")
        start = datetime.date.today() + datetime.timedelta(days=30)
        self.data = {"title": "Spring break", "start_date": start, "end_date": start + datetime.timedelta(days=3),
                     "group_size": 2, "budget_min_usd": 100, "budget_max_usd": 500, "stop_1": city.pk}

    def post(self):
        return self.client.post(reverse("trips:trip-create"), self.data)

    def test_same_trip_twice_shows_a_message(self):
        self.post()
        response = self.post()
        self.assertContains(response, "You already have a trip with this name on that date.")
        self.assertEqual(Trip.objects.count(), 1)

    def test_two_saves_at_the_same_moment_show_the_message(self):
        with mock.patch("trips.forms.TripForm.save", side_effect=IntegrityError):
            response = self.post()
        self.assertContains(response, "You already have a trip with this name on that date.")
        self.assertNotContains(response, "Trip saved.")


class SameUsernameTests(TestCase):
    def test_two_sign_ups_at_the_same_moment_show_a_message(self):
        data = {"username": "sam", "email": "sam@example.com", "password1": "Zebra-lamp-42x",
                "password2": "Zebra-lamp-42x", "agree": "on"}
        with mock.patch("trips.forms.SignUpForm.save", side_effect=IntegrityError):
            response = self.client.post(reverse("trips:signup"), data)
        self.assertContains(response, "A user with that username already exists.")
        self.assertFalse(User.objects.exists())


@override_settings(AI_LOCAL_ENABLED=True, AI_MAX_QUEUE=1)
class BusyAssistantTests(TestCase):
    """With the only place in the queue taken, the AI pages answer at once instead of waiting."""

    def setUp(self):
        cache.clear()
        self.me = make_traveler("alice")
        self.client.force_login(self.me.user)
        self.trip = make_trip(self.me, make_destination("Rome", "Italy"))

    def assert_busy(self, response):
        self.assertContains(response, model.BUSY_MESSAGE, status_code=503)

    def test_ask(self):
        with model.slot(), mock.patch("trips.ai.ask.answer_question") as answer:
            response = self.client.post(reverse("trips:ask-trip", args=[self.trip.pk]),
                                        {"question": "What should I eat in Rome?"})
        self.assert_busy(response)
        answer.assert_not_called()

    def test_draft(self):
        with model.slot(), mock.patch("trips.ai.itinerary.draft_trip") as draft:
            response = self.client.post(reverse("trips:day-plan", args=[self.trip.pk]), {"action": "draft"})
        self.assert_busy(response)
        draft.assert_not_called()

    def test_redo_one_day(self):
        with model.slot(), mock.patch("trips.ai.itinerary.draft_city") as draft:
            response = self.client.post(reverse("trips:day-redo", args=[self.trip.pk, 1]), follow=True)
        self.assertContains(response, model.BUSY_MESSAGE)
        draft.assert_not_called()

    def test_the_place_is_freed_afterwards(self):
        for _ in range(2):
            with model.slot():
                pass
