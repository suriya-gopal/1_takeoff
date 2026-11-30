"""The place lists only name what the guides name; Swap and the draft rail use them."""

from datetime import date, time

from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from . import swap
from .ai import pick_notes
from .destinations_data import DESTINATIONS
from .factories import make_destination, make_traveler, make_trip
from .models import Destination, ItineraryItem
from .places_data import PLACES


class PlaceListTests(SimpleTestCase):
    def test_every_city_has_a_list(self):
        self.assertEqual(set(PLACES), {f"{d[0]}, {d[1]}" for d in DESTINATIONS})
        for city, (sights, areas) in PLACES.items():
            self.assertGreaterEqual(len(sights) + len(areas), 4, city)

    def test_every_place_is_named_in_that_citys_guide(self):
        missing = []
        for key, (sights, areas) in PLACES.items():
            city, country = key.split(", ")
            guide = " ".join(pick_notes.city_sentences(city, country)).lower()
            missing += [f"{key}: {n}" for n in sights + areas if swap._plain(n) not in guide]
        self.assertEqual(missing, [])


class KeepToGuideTests(SimpleTestCase):
    def test_an_unknown_name_is_replaced_by_a_real_place_not_already_used(self):
        days = [{"morning": "Walk in Millennium Park", "afternoon": "Tour the USS Constitution", "evening": "Quiet dinner"}]
        replaced = swap.keep_to_guide(days, Destination(name="Chicago", country="United States"), [])
        self.assertEqual(replaced, [(0, "afternoon")])
        self.assertEqual(days[0]["afternoon"], "Visit the Art Institute of Chicago")
        self.assertEqual(days[0]["morning"], "Walk in Millennium Park")

    def test_a_city_without_a_list_is_left_alone(self):
        days = [{"morning": "See the Great Tower"}]
        self.assertEqual(swap.keep_to_guide(days, Destination(name="Atlantis", country="Nowhere"), []), [])


class SwapTests(TestCase):
    def setUp(self):
        self.owner = make_traveler("alice")
        self.trip = make_trip(self.owner, make_destination("Chicago", "United States"), start=date(2026, 6, 1), nights=2)
        stop = self.trip.stops.get()
        self.item = ItineraryItem.objects.create(stop=stop, day_number=1, title="Walk in Millennium Park",
                                                 category=ItineraryItem.ACTIVITY, start_time=time(9), ai_planned=True,
                                                 estimated_cost_usd=40)
        self.url = reverse("trips:item-swap", args=[self.trip.pk, self.item.pk])
        self.client.force_login(self.owner.user)

    def offered(self):
        page = self.client.get(self.trip.get_absolute_url() + "?tab=days")
        return [a["title"] for a in page.context["days"][0]["items"][0].alternatives]

    def test_two_different_places_are_offered(self):
        offered = self.offered()
        self.assertEqual(len(set(offered)), 2)
        self.assertFalse(any("Millennium Park" in t for t in offered))

    def test_choosing_one_replaces_the_title_and_keeps_the_slot(self):
        choice = self.offered()[0]
        self.client.post(self.url, {"choice": choice})
        self.item.refresh_from_db()
        self.assertEqual((self.item.title, self.item.day_number, self.item.start_time, self.item.estimated_cost_usd),
                         (choice, 1, time(9), 40))

    def test_a_made_up_choice_is_refused(self):
        self.client.post(self.url, {"choice": "Visit the Moon"})
        self.item.refresh_from_db()
        self.assertEqual(self.item.title, "Walk in Millennium Park")

    def test_booked_items_and_own_items_cannot_be_swapped(self):
        choice = self.offered()[0]
        for change in ({"booking_status": ItineraryItem.BOOKED}, {"ai_planned": False}):
            ItineraryItem.objects.filter(pk=self.item.pk).update(**{"booking_status": "not_booked", "ai_planned": True, **change})
            self.assertEqual(self.client.post(self.url, {"choice": choice}).status_code, 404)
        self.assertNotIn("item-swap", self.client.get(self.trip.get_absolute_url()).content.decode())

    def test_only_planners_can_swap(self):
        self.client.force_login(make_traveler("mallory").user)
        self.assertEqual(self.client.post(self.url, {"choice": "Visit the Field Museum"}).status_code, 404)


class RailKeepsTheChosenPlaceTests(SimpleTestCase):
    chicago = Destination(name="Chicago", country="United States")

    def test_a_listed_place_with_an_unknown_extra_is_trimmed_not_moved(self):
        days = [{"morning": "Art Institute of Chicago, then lunch at Zorba Palace"}]
        swap.keep_to_guide(days, self.chicago, [])
        self.assertEqual(days[0]["morning"], "Visit the Art Institute of Chicago")

    def test_ordinary_verbs_and_adjectives_are_not_names(self):
        days = [{"morning": "Explore Navy Pier", "afternoon": "Stroll Millennium Park for European art",
                 "evening": "Relax in Hyde Park"}]
        self.assertEqual(swap.keep_to_guide(days, self.chicago, []), [])
