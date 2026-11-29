"""A repeated Ask question is answered from the saved reply, until the guides or the checks change."""

from unittest import mock

from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from .ai import answer_cache
from .factories import make_destination, make_traveler, make_trip
from .models import AIRequest

ANSWER = {"answer": "Take the train.", "status": "answered", "sources": [], "unsupported": [], "search_ms": 300,
          "generate_s": 3.0, "removed": [], "unknown": [], "cities": ["Rome, Italy"], "said_unknown": False,
          "reason": ""}


class KeyTests(TestCase):
    def test_same_question_in_other_words_of_case_space_and_punctuation(self):
        a = answer_cache.key(["Rome, Italy", "Milan, Italy"], "How do I get in?")
        self.assertEqual(a, answer_cache.key(["Milan, Italy", "Rome, Italy"], "  how do i get   in "))

    def test_other_cities_or_another_question_do_not_share(self):
        a = answer_cache.key(["Rome, Italy"], "How do I get in?")
        self.assertNotEqual(a, answer_cache.key(["Milan, Italy"], "How do I get in?"))
        self.assertNotEqual(a, answer_cache.key(["Rome, Italy"], "How do I get out?"))

    def test_changed_guides_or_checks_make_a_new_key(self):
        a = answer_cache.key(["Rome, Italy"], "q?")
        with mock.patch.object(answer_cache, "fingerprint", return_value="different"):
            self.assertNotEqual(a, answer_cache.key(["Rome, Italy"], "q?"))
        with self.settings(AI_ASK_MIN_SCORE=0.9):
            self.assertNotEqual(a, answer_cache.key(["Rome, Italy"], "q?"))

    def test_the_fingerprint_reads_the_guide_and_the_check_files(self):
        names = {p.name for p in answer_cache.FILES}
        self.assertLessEqual({"destination_guides.md", "ask.py", "retrieval.py", "guardrails.py"}, names)


class AskPageCacheTests(TestCase):
    def setUp(self):
        cache.clear()
        owner = make_traveler("alice")
        trip = make_trip(owner, make_destination("Rome", "Italy"))
        self.url = reverse("trips:ask-trip", args=[trip.pk])
        self.client.force_login(owner.user)

    def ask(self, question, result=ANSWER):
        with mock.patch("trips.ai.ask.answer_question", return_value=dict(result)) as model_call:
            page = self.client.post(self.url, {"question": question})
        return page, model_call

    def test_the_second_time_the_model_is_not_asked(self):
        self.ask("How do I get in?")
        page, model_call = self.ask("how do I get in")
        model_call.assert_not_called()
        self.assertContains(page, "Take the train.")
        self.assertContains(page, "saved answer")
        self.assertEqual(AIRequest.objects.filter(feature="ask").count(), 2)

    def test_a_saved_answer_does_not_use_up_the_hourly_limit(self):
        self.ask("How do I get in?")
        with self.settings(AI_ASK_PER_HOUR=1):
            page, _ = self.ask("How do I get in?")
        self.assertEqual(page.status_code, 200)

    def test_a_failed_attempt_is_not_saved(self):
        self.ask("How do I get in?", {**ANSWER, "status": "sources_only", "answer": ""})
        _, model_call = self.ask("How do I get in?")
        model_call.assert_called_once()
