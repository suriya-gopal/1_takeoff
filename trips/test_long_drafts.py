"""Drafts of up to 15 days per trip, shared between its cities and asked of the model a few days at a time."""

import json
import re
from datetime import date, timedelta
from unittest import mock

from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from .ai import itinerary, verify
from .factories import make_destination, make_traveler, make_trip
from .forms import TripForm
from .models import ItineraryItem, TripStop

MODEL = "trips.ai.model.generate_text"


class Fake:
    """Answers with as many days as asked for, and remembers each request. `bad_calls` get unusable replies."""

    def __init__(self, bad_calls=()):
        self.asked, self.prompts, self.sampled, self.bad_calls = [], [], [], set(bad_calls)

    def __call__(self, messages, **kwargs):
        prompt = messages[-1]["content"]
        days = int(re.search(r"Plan a (\d+)-day", prompt).group(1))
        self.asked.append(days)
        self.prompts.append(prompt)
        self.sampled.append(kwargs.get("sample"))
        n = len(self.asked)
        if n in self.bad_calls:
            return "no idea"
        return json.dumps({"days": [{"morning": f"walk {n}.{i}", "afternoon": f"museum {n}.{i}",
                                     "evening": f"dinner {n}.{i}"} for i in range(days)]})


def trip_with(nights, owner=None):
    owner = owner or make_traveler("alice")
    trip = make_trip(owner, make_destination("City0"), nights=nights[0], budget_max_usd=3000)
    for i, n in enumerate(nights[1:], start=1):
        TripStop.objects.create(trip=trip, destination=make_destination(f"City{i}"), position=i + 1, nights=n)
    return trip


class ShareTests(TestCase):
    def test_every_night_is_drafted_up_to_15_and_extra_nights_are_shared_evenly(self):
        for nights, expected in [([6], [6]), ([4, 3, 3], [4, 3, 3]), ([30], [15]), ([10, 10, 10], [5, 5, 5]),
                                 ([2, 30], [2, 13]), ([10, 9], [8, 7]), ([0], [1])]:
            self.assertEqual(itinerary.share_days(nights), expected, nights)


class DraftBlockTests(TestCase):
    def test_one_city_is_asked_for_five_days_at_a_time(self):
        fake = Fake()
        drafts = itinerary.draft_trip(trip_with([12]), "", False, generate=fake)
        self.assertEqual(fake.asked, [5, 5, 2])
        self.assertEqual(len(drafts[0].days), 12)

    def test_two_cities_both_get_all_their_nights(self):
        drafts = itinerary.draft_trip(trip_with([7, 6]), "", False, generate=Fake())
        self.assertEqual([(d.first_day, len(d.days)) for d in drafts], [(1, 7), (8, 6)])

    def test_each_later_block_asks_for_a_different_theme(self):
        # Measured with the real model: listing what was already planned made it copy the list (8 of 9 lines
        # repeated); a new theme with a little randomness gave 2 repeats in 27 lines.
        fake = Fake()
        itinerary.draft_trip(trip_with([12]), "wine", False, generate=fake)
        first, second, third = fake.prompts
        self.assertNotIn(itinerary.LATER_THEMES[0], first)
        self.assertIn(itinerary.LATER_THEMES[0], second)
        self.assertIn(itinerary.LATER_THEMES[1], third)
        self.assertIn("wine", third)
        self.assertEqual(fake.sampled, [False, True, True])

    def test_a_failed_block_keeps_the_days_already_drafted(self):
        fake = Fake(bad_calls={2, 3, 4})   # the second block fails all three attempts
        drafts = itinerary.draft_trip(trip_with([10, 3]), "", False, generate=fake)
        self.assertEqual([(d.first_day, len(d.days)) for d in drafts], [(1, 5), (11, 3)])

    def test_nothing_drafted_at_all_is_still_a_failure(self):
        with self.assertRaises(itinerary.DraftFailed):
            itinerary.draft_trip(trip_with([3]), "", False, generate=Fake(bad_calls={1, 2, 3}))

    def test_saving_a_day_that_repeats_a_line_does_not_crash(self):
        trip = trip_with([1])
        day = {"morning": "Free time", "afternoon": "Free time", "evening": "Dinner"}
        itinerary.save_drafts([itinerary.StopDraft(stop=trip.stops.get(), first_day=1, days=[day])])
        self.assertEqual(sorted(ItineraryItem.objects.values_list("title", flat=True)), ["Dinner", "Free time"])


@override_settings(AI_API_KEY="", AI_API_MODEL="")
class DraftPageTests(TestCase):
    def draft(self, nights):
        cache.clear()
        trip = trip_with([nights])
        self.client.force_login(trip.owner.user)
        with mock.patch(MODEL, Fake()):
            return self.client.post(reverse("trips:day-plan", args=[trip.pk]), {"action": "draft", "interests": ""})

    def test_the_page_says_when_some_nights_are_not_drafted(self):
        self.assertContains(self.draft(30), "15 of 30 nights are drafted")

    def test_no_note_when_every_night_is_drafted(self):
        self.assertNotContains(self.draft(8), "nights are drafted")


class PlaceCheckSizeTests(TestCase):
    def test_a_long_stay_leaves_room_for_the_whole_reply(self):
        trip = trip_with([15])
        day = {"morning": "a", "afternoon": "b", "evening": "c"}
        draft = itinerary.StopDraft(stop=trip.stops.get(), first_day=1, days=[dict(day) for _ in range(15)])
        with mock.patch.object(verify.remote, "chat_json", return_value={"checks": []}) as chat:
            verify.verify_drafts([draft])
        self.assertGreaterEqual(chat.call_args.kwargs["max_tokens"], 45 * 40)


class TripFormNoteTests(TestCase):
    def note(self, nights):
        city = self.city
        start = date.today() + timedelta(days=10)
        form = TripForm({"title": "T", "stop_1": city.pk, "start_date": start, "group_size": 1, "budget_min_usd": 100,
                         "end_date": start + timedelta(days=nights), "budget_max_usd": 900})
        self.assertTrue(form.is_valid(), form.errors)
        return form.long_stop_note()

    def setUp(self):
        self.city = make_destination("Rome")

    def test_note_only_when_the_trip_is_longer_than_15_nights(self):
        self.assertEqual(self.note(15), "")
        self.assertIn("up to 15 days per trip", self.note(16))
