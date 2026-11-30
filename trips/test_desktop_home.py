"""Desktop phase 2, step 1: Home gets one search bar and three large entry cards (shown from 768 px up)."""

from datetime import date, timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .factories import SignedInMixin, make_destination, make_traveler, make_trip
from .models import Traveler, Trip


class HomeEntryCardsTests(SignedInMixin, TestCase):
    def tiles(self, html):
        return html.split('class="home-tiles"')[1].split("</nav>")[0]

    def test_signed_in_home_has_three_entry_cards(self):
        html = self.client.get(reverse("trips:home")).content.decode()
        tiles = self.tiles(html)
        self.assertIn(f'href="{reverse("trips:trip-create")}"', tiles)
        self.assertIn(f'href="{reverse("trips:trip-list-generic")}"', tiles)
        for title in ("Plan a trip", "Community trips", "Ask about a trip"):
            self.assertIn(title, tiles)

    def test_ask_card_goes_to_the_trips_list_when_there_is_no_trip(self):
        tiles = self.tiles(self.client.get(reverse("trips:home")).content.decode())
        self.assertIn(f'href="{reverse("trips:trip-list")}"', tiles)

    def test_ask_card_opens_the_next_trips_ask_page(self):
        me = Traveler.for_user(User.objects.get(username="viewer"))
        trip = make_trip(me, make_destination("Rome"), start=date.today() + timedelta(days=10), nights=3)
        tiles = self.tiles(self.client.get(reverse("trips:home")).content.decode())
        self.assertIn(f'href="{reverse("trips:ask-trip", args=[trip.pk])}"', tiles)

    def test_one_headline_search_form_on_the_page_body(self):
        html = self.client.get(reverse("trips:home")).content.decode()
        body = html.split("<main>")[1]
        self.assertEqual(body.count('role="search"'), 1)

    def test_visitor_sees_the_landing_card_and_no_entry_cards(self):
        self.client.logout()
        html = self.client.get(reverse("trips:home")).content.decode()
        self.assertIn("Plan together. Travel together.", html)
        self.assertNotIn("home-tiles", html)


class HomeRowArrowTests(SignedInMixin, TestCase):
    """Step 2: each Home row has a title on the left and two arrow buttons that scroll the row."""

    def setUp(self):
        super().setUp()
        owner = make_traveler("poster")
        make_trip(owner, make_destination("Rome"), title="Rome in spring", visibility=Trip.PUBLIC, status=Trip.PLANNED,
                  start=date.today() + timedelta(days=30))

    def home(self):
        return self.client.get(reverse("trips:home")).content.decode()

    def test_recommended_and_community_rows_each_get_two_named_arrows(self):
        html = self.home()
        self.assertEqual(html.count("data-row-prev"), 2)
        self.assertEqual(html.count("data-row-next"), 2)
        self.assertIn('aria-label="Scroll Recommended for you left"', html)
        self.assertIn('aria-label="Scroll Community trips right"', html)

    def test_arrows_sit_with_the_title_and_the_see_all_link(self):
        head = self.home().split('class="row-head')[1].split("</div>")[0]
        for part in ("<h2>", "data-row-prev", "data-row-next", "See all"):
            self.assertIn(part, head)

    def test_arrow_script_is_shipped(self):
        from django.contrib.staticfiles import finders
        with open(finders.find("trips/js/app.js")) as f:
            self.assertIn("data-row-prev", f.read())
