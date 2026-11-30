"""Desktop phase 2, step 4: each trip card leads with a colour block (airport code of the first city)."""

import re
from datetime import date, timedelta
from pathlib import Path

from django.test import TestCase
from django.urls import reverse

from .factories import SignedInMixin, make_destination, make_traveler, make_trip
from .models import Destination, Trip, TripStop


class CoverPropertiesTests(TestCase):
    def setUp(self):
        self.owner = make_traveler("poster")

    def test_cover_code_is_the_first_citys_airport_code(self):
        rome = Destination.objects.create(name="Rome", country="Italy", avg_daily_cost_usd=100, iata_code="FCO")
        trip = make_trip(self.owner, rome)
        self.assertEqual(trip.cover_code, "FCO")

    def test_cover_code_falls_back_to_the_first_three_letters_of_the_name(self):
        trip = make_trip(self.owner, make_destination("Porto"))
        self.assertEqual(trip.cover_code, "POR")

    def test_cover_code_uses_the_first_stop_in_route_order(self):
        trip = make_trip(self.owner, make_destination("Rome"), nights=2)
        TripStop.objects.create(trip=trip, destination=make_destination("Venice"), position=0, nights=1)
        self.assertEqual(trip.cover_code, "VEN")

    def test_cover_code_is_empty_without_stops(self):
        trip = Trip.objects.create(owner=self.owner, title="Empty", start_date=date(2026, 5, 1), end_date=date(2026, 5, 3))
        self.assertEqual(trip.cover_code, "")

    def test_cover_tone_is_one_of_five_and_the_same_every_time(self):
        trip = make_trip(self.owner, make_destination("Rome"))
        self.assertIn(trip.cover_tone, range(5))
        self.assertEqual(trip.cover_tone, trip.cover_tone)

    def test_trips_to_the_same_city_share_a_tone(self):
        rome = make_destination("Rome")
        self.assertEqual(make_trip(self.owner, rome).cover_tone, make_trip(self.owner, rome, title="Again").cover_tone)


class CoverOnCardsTests(SignedInMixin, TestCase):
    def setUp(self):
        super().setUp()
        rome = Destination.objects.create(name="Rome", country="Italy", avg_daily_cost_usd=100, iata_code="FCO")
        make_trip(make_traveler("poster"), rome, title="Rome in spring", visibility=Trip.PUBLIC, status=Trip.PLANNED,
                  start=date.today() + timedelta(days=30), seats_open=2)

    def card(self, path):
        html = self.client.get(path).content.decode()
        return html.split('<article class="h-tc')[1].split("</article>")[0]

    def test_scenery_comes_first_and_the_card_holds_code_label_and_seats(self):
        card = self.card(reverse("trips:trip-list-generic"))
        for text in ('class="h-art"', "FCO", "Community", "<strong>2</strong> seats left"):
            self.assertIn(text, card)
        self.assertLess(card.index("h-art"), card.index("h-txt"))

    def test_every_card_page_has_the_scenery(self):
        for name in ("trips:trip-list", "trips:trip-list-generic"):
            self.assertIn('class="h-art"', self.client.get(reverse(name)).content.decode(), name)

    def test_only_the_drawing_and_airport_code_are_decoration(self):
        card = self.card(reverse("trips:trip-list-generic"))
        self.assertIn('<b aria-hidden="true">FCO</b>', card)
        self.assertNotIn('aria-hidden="true">Community', card)


class SceneryColoursTests(TestCase):
    """The five drawings stay inside the navy, amber and blue theme."""

    THEME = {"0b2f6b", "0b5fa8", "071f49", "14315c", "f5a623", "ffc85c"}

    def test_every_colour_is_a_theme_colour(self):
        art = (Path(__file__).parent.parent / "templates/trips/_art.html").read_text()
        found = set(re.findall(r'fill="#([0-9a-f]{6})"', art))
        self.assertTrue(found)
        self.assertLessEqual(found, self.THEME)
