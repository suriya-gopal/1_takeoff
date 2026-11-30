"""Day-by-day drafts are given the city's guide notes so they suggest real places."""

import json

from django.test import SimpleTestCase, TestCase

from .ai import itinerary, prompts, retrieval
from .factories import make_destination, make_traveler, make_trip


class GuideNotesTests(SimpleTestCase):
    def test_notes_hold_the_citys_sights_within_the_word_limit(self):
        notes = retrieval.guide_notes("Chicago", "United States", max_words=150)
        self.assertIn("Millennium Park", notes)
        self.assertLessEqual(len(notes.split()), 150)
        self.assertTrue(notes.endswith((".", "!", "?")))
        self.assertNotIn("TakeOff's rough estimate", notes)

    def test_a_city_without_a_guide_has_no_notes(self):
        self.assertEqual(retrieval.guide_notes("Atlantis", "Nowhere"), "")

    def test_notes_go_into_the_last_message_only(self):
        messages = prompts.build_messages("Rome", 1, "art", "low", notes="The Pantheon is free.")
        self.assertIn("The Pantheon is free.", messages[-1]["content"])
        self.assertFalse(any("Pantheon" in m["content"] for m in messages[:-1]))

    def test_without_notes_the_request_is_unchanged(self):
        self.assertEqual(prompts.build_messages("Rome", 1, "art", "low")[-1]["content"],
                         prompts.user_prompt("Rome", 1, "art", "low"))


class DraftUsesGuideTests(TestCase):
    def test_a_trip_draft_sends_the_guide_notes_to_the_model(self):
        trip = make_trip(make_traveler("alice"), make_destination("Chicago", "United States"), nights=1)
        seen = []

        def fake(messages, **_):
            seen.append(messages[-1]["content"])
            return json.dumps({"destination": "Chicago", "days": [
                {"day": 1, "morning": "Millennium Park walk", "afternoon": "Art Institute visit",
                 "evening": "Deep-dish pizza dinner"}]})

        itinerary.draft_trip(trip, "art", False, generate=fake)
        self.assertIn("Millennium Park", seen[0])
