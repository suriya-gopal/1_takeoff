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
                  start=date.today() + timedelta(days=30))

    def card(self, path):
        html = self.client.get(path).content.decode()
        return html.split('<article class="card tcard')[1].split("</article>")[0]

    def test_cover_comes_first_in_the_card_and_holds_code_badge_and_seats(self):
        card = self.card(reverse("trips:trip-list-generic"))
        cover = card.split('class="tcard-cover')[1].split("</div>")[0]
        self.assertIn("FCO", cover)
        self.assertIn("COMMUNITY", cover)
        self.assertIn("seat", cover)
        self.assertLess(card.index("tcard-cover"), card.index("tcard-title"))

    def test_every_card_page_has_a_cover(self):
        for name in ("trips:home", "trips:trip-list", "trips:trip-list-generic"):
            self.assertIn("tcard-cover", self.client.get(reverse(name)).content.decode(), name)

    def test_only_the_airport_code_is_decoration(self):
        # The badge and seats in the cover are real information (the plain row is hidden on desktop), so only the code is aria-hidden.
        cover = self.card(reverse("trips:trip-list-generic")).split('class="tcard-cover')[1].split("</div>")[0]
        self.assertIn('class="cover-code" aria-hidden="true"', cover)
        self.assertNotIn('aria-hidden="true">COMMUNITY', cover)
        self.assertIn('class="tcard-cover tone-', self.card(reverse("trips:trip-list-generic")))


class CoverToneColoursTests(TestCase):
    """The five block colours stay inside the navy, amber and blue theme (no purple, orange or magenta)."""

    THEME = {
        "0b2f6b", "1f5aa8", "0b5fa8", "3d8bd6", "14315c", "2c4f82",
        "f5a623", "ffc85c", "dce8f8", "eaf1fb",
    }

    def rules(self):
        css = (Path(__file__).parent / "static/trips/css/home.css").read_text()
        found = re.findall(r"\.tcard-cover\.tone-(\d) \{([^}]*)\}", css)
        return {int(n): body for n, body in found}

    def test_there_are_five_tone_rules(self):
        self.assertEqual(sorted(self.rules()), [0, 1, 2, 3, 4])

    def test_every_colour_is_a_theme_colour(self):
        for n, body in self.rules().items():
            for hex_ in re.findall(r"#([0-9a-fA-F]{6})", body):
                self.assertIn(hex_.lower(), self.THEME, f"tone-{n} uses #{hex_}")

    def test_light_tones_use_navy_text(self):
        rules = self.rules()
        for n in (3, 4):
            self.assertIn("color: #0b2f6b", rules[n], f"tone-{n} needs navy text")
        for n in (0, 1, 2):
            self.assertNotIn("color:", rules[n].replace("background", ""), f"tone-{n} keeps white text")
