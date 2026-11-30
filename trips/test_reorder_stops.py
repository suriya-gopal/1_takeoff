"""Owners and co-owners can reorder a trip's cities; each city's planned items move with it."""

from django.test import TestCase
from django.urls import reverse

from .ai import itinerary as ai_plan
from .factories import make_destination, make_traveler, make_trip
from .models import ItineraryItem, TripStop


class ReorderStopsTests(TestCase):
    def setUp(self):
        self.owner = make_traveler("alice")
        self.trip = make_trip(self.owner, make_destination("Rome"), nights=2)            # days 1-2
        self.rome = self.trip.stops.get()
        self.venice = TripStop.objects.create(trip=self.trip, destination=make_destination("Venice"), position=2, nights=3)
        self.trip.end_date = self.trip.start_date.replace(day=self.trip.start_date.day + 5)  # 6 days in all
        self.trip.save()
        for stop, day, title in ((self.rome, 1, "Walk"), (self.rome, 2, "Museum"), (self.venice, 3, "Walk"),
                                 (self.venice, 5, "Boat"), (self.venice, 6, "Leaving lunch")):
            ItineraryItem.objects.create(stop=stop, day_number=day, title=title, category=ItineraryItem.ACTIVITY)
        self.client.force_login(self.owner.user)

    def move(self, stop, direction):
        return self.client.post(reverse("trips:stop-move", args=[self.trip.pk, stop.pk]), {"direction": direction})

    def route(self):
        return [s.destination.name for s in self.trip.stops.order_by("position")]

    def days(self, stop):
        return {i.title: i.day_number for i in stop.items.all()}

    def test_moving_a_city_swaps_the_order_and_its_days_move_with_it(self):
        self.assertRedirects(self.move(self.venice, "up"), self.trip.get_absolute_url() + "?tab=overview")
        self.assertEqual(self.route(), ["Venice", "Rome"])
        self.assertEqual(self.days(self.venice), {"Walk": 1, "Boat": 3, "Leaving lunch": 3})
        self.assertEqual(self.days(self.rome), {"Walk": 4, "Museum": 5})

    def test_moving_back_restores_the_route(self):
        self.move(self.rome, "down")
        self.move(self.rome, "up")
        self.assertEqual(self.route(), ["Rome", "Venice"])
        self.assertEqual(self.days(self.rome), {"Walk": 1, "Museum": 2})

    def test_moving_past_either_end_changes_nothing(self):
        self.move(self.rome, "up")
        self.move(self.venice, "down")
        self.assertEqual(self.route(), ["Rome", "Venice"])

    def test_only_people_who_plan_the_trip_may_move_stops(self):
        self.client.force_login(make_traveler("mallory").user)
        self.assertEqual(self.move(self.venice, "up").status_code, 404)
        self.assertEqual(self.route(), ["Rome", "Venice"])

    def test_get_is_not_allowed(self):
        self.assertEqual(self.client.get(reverse("trips:stop-move", args=[self.trip.pk, self.rome.pk])).status_code, 405)

    def test_the_trip_page_offers_the_buttons_to_planners(self):
        response = self.client.get(self.trip.get_absolute_url())
        self.assertContains(response, "Move Venice earlier")
        self.assertNotContains(response, "Move Rome earlier")

    def test_an_unsaved_draft_follows_the_new_order(self):
        data = [{"stop_id": self.rome.pk, "first_day": 1, "days": [{"morning": "a1", "afternoon": "b1", "evening": "c1"}]}]
        self.move(self.rome, "down")
        self.assertEqual(ai_plan.from_session(self.trip, data)[0].first_day, 4)
