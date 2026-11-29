"""Desktop phase 2, step 3: the Community hub gets a Sort control inside one filter bar (sticky from 768 px up)."""

from datetime import date, timedelta
from re import findall

from django.test import TestCase
from django.urls import reverse

from .factories import SignedInMixin, make_destination, make_traveler, make_trip
from .models import Trip


class CommunitySortTests(SignedInMixin, TestCase):
    def setUp(self):
        super().setUp()
        owner = make_traveler("poster")
        rome = make_destination("Rome")
        soon = date.today() + timedelta(days=10)
        # soonest first would be A, B, C. Cheapest first is C, A, B. Most seats first is B, C, A.
        make_trip(owner, rome, title="A trip", start=soon, visibility=Trip.PUBLIC, status=Trip.PLANNED,
                  budget_min_usd=900, seats_open=1)
        make_trip(owner, rome, title="B trip", start=soon + timedelta(days=5), visibility=Trip.PUBLIC,
                  status=Trip.PLANNED, budget_min_usd=1200, seats_open=4)
        make_trip(owner, rome, title="C trip", start=soon + timedelta(days=9), visibility=Trip.PUBLIC,
                  status=Trip.PLANNED, budget_min_usd=300, seats_open=2)

    def order(self, query=""):
        html = self.client.get(reverse("trips:trip-list-generic") + query).content.decode()
        return findall(r"([ABC]) trip</a>", html)

    def test_default_is_soonest_first(self):
        self.assertEqual(self.order(), ["A", "B", "C"])

    def test_cheapest_first(self):
        self.assertEqual(self.order("?sort=cheap"), ["C", "A", "B"])

    def test_most_seats_first(self):
        self.assertEqual(self.order("?sort=seats"), ["B", "C", "A"])

    def test_unknown_sort_falls_back_to_soonest(self):
        self.assertEqual(self.order("?sort=nonsense"), ["A", "B", "C"])

    def test_sort_links_mark_the_current_choice_and_keep_filters(self):
        html = self.client.get(reverse("trips:trip-list-generic") + "?sort=cheap&seats=1").content.decode()
        bar = html.split('class="filter-bar"')[1].split("</nav>")[0]
        for label in ("Soonest", "Cheapest", "Most seats"):
            self.assertIn(label, bar)
        self.assertEqual(bar.count('aria-current="true"'), 1)
        self.assertIn("sort=seats", bar)
        self.assertIn("seats=1", bar.split("Most seats")[0].rsplit("<a", 1)[1])  # the filter survives a re-sort

    def test_filter_chips_keep_the_sort(self):
        html = self.client.get(reverse("trips:trip-list-generic") + "?sort=cheap").content.decode()
        chip = html.split("Confirmed travelers only")[0].rsplit("<a", 1)[1]
        self.assertIn("sort=cheap", chip)

    def test_filter_bar_holds_the_chips_and_the_sort(self):
        html = self.client.get(reverse("trips:trip-list-generic")).content.decode()
        bar = html.split('class="filter-bar"')[1].split("</nav>")[0]
        for label in ("Confirmed travelers only", "Seats open", "Under $1,500", "Cheapest"):
            self.assertIn(label, bar)
