"""The city list: every city has a guide, and adding cities never wipes or overwrites data."""

from decimal import Decimal
from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from .ai import retrieval
from .destinations_data import DESTINATIONS
from .factories import make_destination, make_traveler, make_trip
from .models import Destination, Trip


class CityListTests(TestCase):
    def test_every_city_has_a_guide_and_every_guide_a_city(self):
        listed = {f"{name}, {country}" for name, country, *_ in DESTINATIONS}
        self.assertEqual(listed, set(retrieval.guide_cities()))

    def test_countries_covered(self):
        count = lambda c: sum(1 for d in DESTINATIONS if d[1] == c)
        self.assertEqual((count("United States"), count("Italy")), (25, 9))

    def test_command_adds_missing_cities_and_keeps_existing_data(self):
        rome = make_destination("Rome", "Italy")
        Destination.objects.filter(pk=rome.pk).update(avg_daily_cost_usd=999)
        trip = make_trip(make_traveler("alice"), rome)
        call_command("add_destinations", stdout=StringIO())
        call_command("add_destinations", stdout=StringIO())      # twice adds nothing more
        self.assertEqual(Destination.objects.count(), len(DESTINATIONS))
        self.assertEqual(Destination.objects.get(pk=rome.pk).avg_daily_cost_usd, Decimal("999"))
        self.assertTrue(Trip.objects.filter(pk=trip.pk).exists())
