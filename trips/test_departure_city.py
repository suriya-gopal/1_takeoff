""" "Leaving from" is a list of the cities TakeOff supports, plus "Somewhere else"."""
from django.test import TestCase

from .factories import make_destination
from .forms import TripForm


class DepartureCityTests(TestCase):
    def setUp(self):
        make_destination("Rome", "Italy")
        make_destination("Chicago", "United States")

    def test_offers_the_supported_cities_in_order_and_somewhere_else(self):
        choices = list(TripForm().fields["origin_city"].choices)
        self.assertEqual(choices, [("", "Somewhere else"), ("Chicago", "Chicago"), ("Rome", "Rome")])

    def test_refuses_a_city_that_is_not_on_the_list(self):
        self.assertIn("origin_city", TripForm(data={"origin_city": "Italy"}).errors)
        self.assertNotIn("origin_city", TripForm(data={"origin_city": "Rome"}).errors)
        self.assertNotIn("origin_city", TripForm(data={"origin_city": ""}).errors)
