"""Fixes from the screen-by-screen pass on 29 Nov. Layout rules are read from the CSS files."""

import re
from datetime import date
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.test import TestCase
from django.urls import reverse

from .factories import make_destination, make_traveler, make_trip
from .models import ItineraryItem, Trip

APP = Path(__file__).parent
SHARED = Path(settings.BASE_DIR) / "takeoff/ui-ux/static/css/style.css"
CSS = APP / "static/trips/css"


class SignUpCheckboxTests(TestCase):
    def test_the_box_sits_on_the_same_line_as_its_words(self):
        self.assertContains(self.client.get(reverse("trips:signup")), 'class="agree-row"')
        self.assertRegex((CSS / "auth.css").read_text(), r"\.agree-row \{[^}]*display: flex")


class SharedPageGapTests(TestCase):
    def test_day_cards_have_a_gap_between_them(self):
        template = (Path(settings.BASE_DIR) / "templates/trips/shared_trip.html").read_text()
        self.assertIn('class="day-list"', template)
        self.assertRegex((CSS / "trip.css").read_text(), r"\.day-list \{[^}]*gap:")


class VisitorFooterOnPhonesTests(TestCase):
    def test_a_visitor_on_a_phone_still_gets_the_footer_links(self):
        # Members have the menu for Terms and Privacy; visitors have no menu and no tab bar.
        self.assertIn("body:not(:has(.tabbar)) .site-footer { display: block; }", SHARED.read_text())
        self.assertNotContains(self.client.get(reverse("trips:home")), 'class="tabbar"')


class AskExampleTests(TestCase):
    def test_the_example_question_names_the_trips_own_city(self):
        owner = make_traveler("alice")
        trip = make_trip(owner, make_destination("Chicago", "United States"))
        self.client.force_login(owner.user)
        page = self.client.get(reverse("trips:ask-trip", args=[trip.pk]))
        self.assertContains(page, "from the airport into Chicago?")
        self.assertNotContains(page, "Kyoto")


class PastTripCardTests(TestCase):
    def card(self, start, **fields):
        make_trip(make_traveler("alice"), make_destination("Rome"), start=start, nights=5, seats_open=2,
                  visibility=Trip.PUBLIC, **fields)
        self.client.force_login(make_traveler("bob").user)
        return self.client.get(reverse("trips:trip-list")).content.decode()

    def test_a_past_trip_shows_its_year_and_ended_instead_of_open_seats(self):
        page = self.card(date(2025, 3, 7), status=Trip.PLANNED)
        self.assertIn("Mar 7 to 12, 2025", page)
        self.assertIn("Ended", page)
        self.assertNotIn("seats left", page)

    def test_an_upcoming_trip_keeps_its_seats(self):
        page = self.card(date(date.today().year + 1, 3, 7), status=Trip.PLANNED)
        self.assertIn("2 seats left", page)
        self.assertNotIn("Ended", page)


class FooterAtTheBottomTests(TestCase):
    def test_short_pages_push_the_footer_to_the_bottom(self):
        css = SHARED.read_text()
        self.assertIn("body { display: flex; flex-direction: column; min-height: 100vh; min-height: 100dvh; }", css)
        self.assertIn("main { flex: 1 0 auto; width: 100%; box-sizing: border-box; }", css)


class HeaderSearchTextTests(TestCase):
    def test_the_search_boxs_words_are_short_enough_to_fit(self):
        self.client.force_login(make_traveler("alice").user)
        page = self.client.get(reverse("trips:trip-list")).content.decode()
        self.assertIn('placeholder="Search trips"', page)


class BookingPillTextTests(TestCase):
    def test_the_words_sit_in_the_middle_of_the_pill(self):
        # "details.edit label { display: block }" was winning over the pill's own layout.
        rule = re.search(r"(?m)^\.chip\.choice \{([^}]*)\}", (CSS / "trip.css").read_text()).group(1)
        self.assertIn("display: inline-flex", rule)


class NothingToSwapTests(TestCase):
    def setUp(self):
        self.owner = make_traveler("alice")
        self.trip = make_trip(self.owner, make_destination("Rome", "Italy"), nights=2)
        self.client.force_login(self.owner.user)
        self.url = self.trip.get_absolute_url() + "?tab=days"

    def pick(self, title, hour):
        ItineraryItem.objects.create(stop=self.trip.stops.get(), day_number=1, title=title, ai_planned=True,
                                     category=ItineraryItem.ACTIVITY, start_time=f"{hour}:00")

    def test_it_says_why_when_every_listed_place_is_already_used(self):
        for hour, name in enumerate(["Colosseum", "Roman Forum", "Palatine Hill", "Vatican Museums",
                                     "St. Peter's Basilica", "Pantheon", "Trevi Fountain", "Trastevere"], start=9):
            self.pick(f"Visit {name}", hour)
        self.assertContains(self.client.get(self.url), "already uses every Rome place we list", count=1)   # not per item

    def test_no_message_while_there_is_something_to_offer(self):
        self.pick("Visit the Colosseum", 9)
        self.assertNotContains(self.client.get(self.url), "already uses every")


class VagueQuestionSearchTests(TestCase):
    """ "the airport into the city" does not name the city, so a second search says which cities the trip has."""

    def ask(self, *results):
        from .ai import ask
        with mock.patch.object(ask.retrieval, "search", side_effect=list(results)) as search, \
                mock.patch.object(ask.retrieval, "guide_cities", return_value=["Rome, Italy"]), \
                mock.patch.object(ask, "guide_text", return_value="a guide"), \
                mock.patch.object(ask.model, "generate_text", return_value=""):
            return ask.answer_for_cities(["Rome, Italy"], "how do I get in from the airport?"), search

    HIT = {"id": "rome-1", "text": "a guide", "score": 0.6, "city": "Rome, Italy"}

    def test_nothing_found_searches_once_more_with_the_city_and_a_higher_bar(self):
        result, search = self.ask([], [self.HIT])
        self.assertEqual(result["sources"], [self.HIT])
        self.assertIn("Rome, Italy", search.call_args.args[0])
        self.assertGreaterEqual(search.call_args.kwargs["min_score"], 0.55)

    def test_a_first_search_that_finds_something_is_not_repeated(self):
        result, search = self.ask([self.HIT])
        self.assertEqual(search.call_count, 1)

    def test_still_nothing_means_the_guides_do_not_cover_it(self):
        result, search = self.ask([], [])
        self.assertEqual(result["status"], "no_match")


class RepeatedLineTests(TestCase):
    """A long draft is asked for in blocks and the small model repeats itself; a repeat is replaced."""

    def drop(self, city, country, days):
        from . import swap
        from .models import Destination
        changed = swap.drop_repeats(days, Destination(name=city, country=country))
        return changed, days

    def test_a_repeat_becomes_a_listed_place_the_stay_does_not_use(self):
        days = [{"morning": "Visit the Colosseum", "afternoon": "Quiet lunch", "evening": "A stroll"},
                {"morning": "Visit the Colosseum, and buy tickets online", "afternoon": "Museum", "evening": "Gelato"}]
        days[1]["morning"] = "Visit the Colosseum"
        changed, days = self.drop("Rome", "Italy", days)
        self.assertEqual(changed, [(1, "morning")])
        self.assertNotIn("Colosseum", days[1]["morning"])
        self.assertTrue(days[1]["morning"].startswith(("Visit ", "Explore ")))

    def test_lines_that_only_differ_at_the_end_count_as_repeats(self):
        line = "Enjoy a family-friendly dinner at a local restaurant, perhaps try "
        changed, days = self.drop("Rome", "Italy", [{"morning": line + "pizza", "afternoon": "A", "evening": line + "pasta"}])
        self.assertEqual(changed, [(0, "evening")])

    def test_with_no_place_left_it_is_free_time(self):
        changed, days = self.drop("Nowhere", "Land", [{"morning": "Same", "afternoon": "Same", "evening": "Other"},
                                                      {"morning": "Same", "afternoon": "B", "evening": "C"}])
        self.assertEqual(days[0]["afternoon"], "Free time in Nowhere")
        self.assertEqual(days[1]["morning"], "Free time in Nowhere")

    def test_a_draft_marks_what_it_changed(self):
        from .ai import itinerary
        trip = make_trip(make_traveler("alice"), make_destination("Rome", "Italy"), nights=2, budget_max_usd=500)
        same = [{"morning": "A walk", "afternoon": "A museum", "evening": "A dinner"} for _ in range(2)]
        with mock.patch.object(itinerary, "draft_city", return_value=same):
            drafts = itinerary.draft_trip(trip, "", False)
        self.assertIn("repeat", drafts[0].notes[(1, "morning")])


class HalfFinishedReplyTests(TestCase):
    """Seen with the real model: four whole days, then a fifth with only a morning. The four are kept."""

    def test_whole_days_are_kept_and_only_the_rest_is_asked_again(self):
        import json as j
        import re as r
        from .ai import itinerary
        asked = []

        def model_that_stops_early(messages, **kwargs):
            days = int(r.search(r"Plan a (\d+)-day", messages[-1]["content"]).group(1))
            asked.append(days)
            n = len(asked)
            plan = [{"morning": f"m{n}.{i}", "afternoon": f"a{n}.{i}", "evening": f"e{n}.{i}"} for i in range(days)]
            if days > 1:
                plan[-1] = {"morning": "only a morning"}
            return j.dumps({"days": plan})

        trip = make_trip(make_traveler("alice"), make_destination("Rome", "Italy"), nights=5, budget_max_usd=900)
        drafts = itinerary.draft_trip(trip, "", False, generate=model_that_stops_early)
        self.assertEqual(asked, [5, 1])
        self.assertEqual(len(drafts[0].days), 5)
        self.assertEqual(drafts[0].days[3]["evening"], "e1.3")


class ShortDraftRoomTests(TestCase):
    def test_one_day_gets_room_for_a_long_reply(self):
        # Measured: one-day replies run 110 to 300 tokens; at a limit of 150, 13 of 16 were cut off and rejected.
        from .ai import itinerary
        limits = []
        reply = '{"days": [{"morning": "a", "afternoon": "b", "evening": "c"}]}'
        itinerary.draft_city("Rome", 1, "art", "low", generate=lambda m, **k: limits.append(k["max_new_tokens"]) or reply)
        self.assertGreaterEqual(limits[0], 400)


class JoinButtonTests(TestCase):
    def test_the_card_button_opens_the_request_form(self):
        owner, visitor = make_traveler("alice"), make_traveler("bob")
        trip = make_trip(owner, make_destination("Rome"), start=date(date.today().year + 1, 3, 1), seats_open=2,
                         visibility=Trip.PUBLIC, status=Trip.PLANNED)
        self.client.force_login(visitor.user)
        link = f'{trip.get_absolute_url()}?tab=people#join'
        self.assertContains(self.client.get(reverse("trips:trip-list-generic")), f'href="{link}"')
        page = self.client.get(trip.get_absolute_url() + "?tab=people")
        self.assertContains(page, 'id="join"')
