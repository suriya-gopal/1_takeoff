"""The trip page: a route ticket, then one strip of pill tabs above the open panel at every width."""

import re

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
        # the route ticket stays above the wrapper
        self.assertLess(self.html.index('class="h-next inner"'), self.html.index('class="trip-layout"'))

    def test_all_seven_tabs_are_still_links_in_order(self):
        nav = self.html.split('id="trip-tabs"')[1].split("</nav>")[0]
        self.assertEqual(re.findall(r'data-tab="(\w+)"', nav), TABS)

    def test_panels_are_not_inside_the_nav(self):
        nav = self.html.split('id="trip-tabs"')[1].split("</nav>")[0]
        self.assertNotIn("data-panel", nav)
