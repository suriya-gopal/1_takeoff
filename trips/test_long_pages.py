"""Long phone pages: tables sit behind "Show the numbers", trip lists can show six and then "See more"."""

from pathlib import Path

from django.test import TestCase
from django.urls import reverse

from .factories import SignedInMixin, make_destination, make_traveler, make_trip, make_staff
from .models import Trip

STATIC = Path(__file__).parent / "static/trips"


class LongPageTests(SignedInMixin, TestCase):
    def setUp(self):
        super().setUp()
        make_staff(self.client)
        make_trip(make_traveler("poster"), make_destination("Rome"), visibility=Trip.PUBLIC)

    def html(self, name):
        return self.client.get(reverse("trips:" + name)).content.decode()

    def test_long_tables_start_closed(self):
        for name in ("insights", "reports", "trip-search"):
            html = self.html(name)
            self.assertIn('<details class="numbers">', html, name)
            self.assertIn("Show the numbers", html, name)
            inside = html.split('<details class="numbers">')[1].split("</details>")[0]
            self.assertIn("Rome, ", inside, name)
            self.assertIn("trips/css/lists.css", html, name)

    def test_trip_lists_are_marked_for_see_more(self):
        for name in ("trip-list", "trip-list-generic"):
            html = self.html(name)
            self.assertIn("data-see-more", html, name)
            self.assertIn("trips/css/lists.css", html, name)

    def test_script_and_style_only_collapse_on_phones(self):
        self.assertIn("data-see-more", (STATIC / "js/app.js").read_text())
        css = (STATIC / "css/lists.css").read_text()
        phone = css.split("@media (max-width: 767px)")[1]
        self.assertIn(".see-more-closed > :nth-child(n+7)", phone)
        self.assertIn("min-height: 44px", css)
