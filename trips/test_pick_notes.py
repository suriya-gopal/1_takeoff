""""Why this" and "Watch out" under drafted picks, worked out from the guide and the item itself (no model call)."""

from datetime import date, time

from django.test import SimpleTestCase, TestCase

from .ai import pick_notes
from .factories import make_destination, make_traveler, make_trip
from .models import ItineraryItem

JUNE, JANUARY = date(2026, 6, 10), date(2027, 1, 10)


class PickNotesTests(SimpleTestCase):
    def notes(self, title, day=JUNE, city="Chicago", country="United States"):
        return pick_notes.pick_notes(title, city, country, day)

    def test_why_is_the_guide_sentence_about_the_place(self):
        why, watch = self.notes("Walk around Millennium Park")
        self.assertIn("Millennium Park", why)
        self.assertEqual(watch, "")

    def test_a_name_the_guide_never_mentions_is_a_warning(self):
        _, watch = self.notes("Boat ride past the USS Constitution")
        self.assertIn("Not in our Chicago guide: USS Constitution", watch)

    def test_outdoor_plans_in_winter_are_a_warning(self):
        self.assertIn("January", self.notes("Morning hike by the lake", JANUARY)[1])
        self.assertEqual(self.notes("Morning hike by the lake", JUNE)[1], "")

    def test_a_city_without_a_guide_says_nothing(self):
        self.assertEqual(self.notes("Visit the Great Tower", city="Atlantis", country="Nowhere"), ("", ""))

    def test_a_vague_pick_says_nothing(self):
        self.assertEqual(self.notes("Dinner at a local restaurant"), ("", ""))


class PickNotesOnTheTripPageTests(TestCase):
    def setUp(self):
        owner = make_traveler("alice")
        self.trip = make_trip(owner, make_destination("Chicago", "United States"), start=JUNE, nights=2)
        stop = self.trip.stops.get()
        for title, planned, start in (("Walk around Millennium Park", True, time(9)),
                                      ("My own USS Constitution idea", False, time(14))):
            ItineraryItem.objects.create(stop=stop, day_number=1, title=title, category=ItineraryItem.ACTIVITY,
                                         ai_planned=planned, start_time=start)
        self.client.force_login(owner.user)

    def test_only_drafted_items_get_notes(self):
        response = self.client.get(self.trip.get_absolute_url() + "?tab=days")
        items = response.context["days"][0]["items"]
        self.assertEqual([bool(i.why) for i in items], [True, False])
        self.assertNotContains(response, "Not in our Chicago guide")


class PickNotesOnTheDraftTests(TestCase):
    def test_the_preview_explains_its_picks(self):
        from .ai.itinerary import StopDraft
        from .ai.views import days_for_display

        trip = make_trip(make_traveler("alice"), make_destination("Chicago", "United States"), start=JANUARY, nights=1)
        draft = StopDraft(stop=trip.stops.get(), first_day=1, days=[
            {"morning": "Walk around Millennium Park", "afternoon": "Boat ride on the lake", "evening": "Quiet dinner"}])
        slots = days_for_display([draft])[0]["days"][0]["slots"]
        self.assertIn("Millennium Park", slots[0][3])
        self.assertIn("January", slots[1][4])
