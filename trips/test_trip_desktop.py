"""Desktop phase 2, step 5: on the trip page the tabs become a side column from 768 px. Phones keep the tab strip."""

import re
from pathlib import Path

from django.test import TestCase
from django.urls import reverse

from .factories import SignedInMixin, make_destination, make_traveler, make_trip

TABS = ["overview", "days", "places", "packing", "budget", "ask", "people"]


class TripLayoutMarkupTests(SignedInMixin, TestCase):
    def setUp(self):
        super().setUp()
        trip = make_trip(make_traveler("poster"), make_destination("Rome"), nights=2, visibility="public")
        self.html = self.client.get(reverse("trips:trip-detail", args=[trip.pk])).content.decode()

    def test_tabs_and_panels_share_one_layout_wrapper(self):
        wrapper = self.html.split('class="trip-layout"')[1]
        self.assertLess(wrapper.index('id="trip-tabs"'), wrapper.index('data-panel="overview"'))
        # the hero stays above the wrapper, full width
        self.assertLess(self.html.index("trip-hero"), self.html.index('class="trip-layout"'))

    def test_all_seven_tabs_are_still_links_in_order(self):
        nav = self.html.split('id="trip-tabs"')[1].split("</nav>")[0]
        self.assertEqual(re.findall(r'data-tab="(\w+)"', nav), TABS)

    def test_panels_are_not_inside_the_nav(self):
        nav = self.html.split('id="trip-tabs"')[1].split("</nav>")[0]
        self.assertNotIn("data-panel", nav)


class TripLayoutStyleTests(TestCase):
    def css(self):
        return (Path(__file__).parent / "static/trips/css/trip.css").read_text()

    def desktop_block(self):
        # Everything inside the "@media (min-width: 768px)" block that holds .trip-layout.
        match = re.search(r"@media \(min-width: 768px\) \{\s*\.trip-layout \{(.*?)\}", self.css(), re.S)
        self.assertIsNotNone(match, "no .trip-layout rule inside a 768px media query")
        return match.group(1)

    def test_layout_is_a_two_column_grid_from_768(self):
        self.assertIn("display: grid", self.desktop_block())

    def test_phones_have_no_trip_layout_rule_outside_the_media_query(self):
        outside = re.sub(r"@media[^{]*\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}", "", self.css(), flags=re.S)
        self.assertNotIn(".trip-layout", outside)
