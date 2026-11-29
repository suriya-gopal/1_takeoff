"""Download my data, dropping old Ask questions, and the request limit on the public API."""

import json
from datetime import timedelta
from io import StringIO

from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .factories import make_destination, make_traveler, make_trip
from .models import AIRequest, JoinRequest, Trip


def question(traveler, text, days_ago=0):
    return AIRequest.objects.create(traveler=traveler, feature="ask", query_text=text,
                                    created_at=timezone.now() - timedelta(days=days_ago))


class DownloadTests(TestCase):
    def setUp(self):
        self.alice, self.bob = make_traveler("alice"), make_traveler("bob")
        rome = make_destination("Rome")
        mine = make_trip(self.alice, rome, title="My Rome")
        theirs = make_trip(self.bob, make_destination("Milan"), title="Bob secret plan", visibility=Trip.PRIVATE)
        JoinRequest.objects.create(trip=mine, requester=self.bob, message="may I come")
        JoinRequest.objects.create(trip=theirs, requester=self.alice, message="me too")
        question(self.alice, "how do I get in")
        question(self.bob, "bob only question")
        self.url = reverse("trips:download-data")

    def test_it_needs_sign_in(self):
        self.assertEqual(self.client.get(self.url).status_code, 302)

    def test_it_holds_my_data_and_nothing_private_of_others(self):
        self.client.force_login(self.alice.user)
        response = self.client.get(self.url)
        self.assertIn("attachment", response["Content-Disposition"])
        text = response.content.decode()
        data = json.loads(text)
        self.assertEqual(data["account"]["email"], "alice@illinois.edu")
        self.assertEqual(data["trips"][0]["title"], "My Rome")
        self.assertEqual(data["trips"][0]["stops"][0]["city"], "Rome")
        self.assertEqual(data["join_requests_sent"][0]["message"], "me too")
        self.assertEqual(data["join_requests_received"][0]["message"], "may I come")
        self.assertEqual([q["question"] for q in data["questions"]], ["how do I get in"])
        for secret in ("bob only question", "bob@illinois.edu", "pbkdf2", "md5$"):
            self.assertNotIn(secret, text)

    def test_the_profile_links_to_it(self):
        self.client.force_login(self.alice.user)
        self.assertContains(self.client.get(reverse("trips:my-profile")), self.url)


class OldQuestionTests(TestCase):
    def test_only_question_text_older_than_90_days_is_removed(self):
        me = make_traveler("alice")
        old, new = question(me, "old one", 91), question(me, "new one", 89)
        call_command("delete_old_questions", stdout=StringIO())
        old.refresh_from_db()
        new.refresh_from_db()
        self.assertEqual((old.query_text, new.query_text), ("", "new one"))
        self.assertEqual(AIRequest.objects.count(), 2)   # the usage figures stay

    def test_the_privacy_page_says_so(self):
        self.assertContains(self.client.get(reverse("trips:privacy")), "90 days")


@override_settings(PUBLIC_API_PER_HOUR=2)
class PublicApiLimitTests(TestCase):
    def setUp(self):
        cache.clear()
        self.url = reverse("trips:api-insights-destinations")

    def test_the_third_call_in_an_hour_is_refused(self):
        self.assertEqual([self.client.get(self.url).status_code for _ in range(3)], [200, 200, 429])
        self.assertIn("error", self.client.get(self.url).json())

    def test_another_address_has_its_own_count(self):
        for _ in range(3):
            self.client.get(self.url)
        self.assertEqual(self.client.get(self.url, REMOTE_ADDR="10.0.0.9").status_code, 200)
