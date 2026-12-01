"""Phone redesign: home, plan-a-trip form, community hub, likes, "trips like yours", paging and search hints."""

from datetime import date, timedelta
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from . import discover
from .ai import itinerary
from .factories import SignedInMixin, make_destination, make_traveler, make_trip
from .models import ItineraryItem, Trip, TripLike, Traveler

TODAY = date.today()


def public_trip(owner, dest, title, start, **fields):
    fields = {"visibility": Trip.PUBLIC, "status": Trip.PLANNED, "seats_open": 2, **fields}
    return make_trip(owner, dest, title, start, **fields)


class PlanTripFormTests(SignedInMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.rome = make_destination("Rome", "Italy")
        make_destination("Chicago", "United States")   # "Leaving from" lists the supported cities

    def data(self, **over):
        data = {"title": "Roman weekend", "start_date": "2027-03-01", "end_date": "2027-03-08",
                "budget_min_usd": "800", "budget_max_usd": "1200", "group_size": "2", "seats_open": "0",
                "stop_1": self.rome.pk, "origin_city": "Chicago", "moods": ["Food", "Culture"]}
        data.update(over)
        return data

    def test_source_city_round_trip_and_moods_are_saved(self):
        self.client.post(reverse("trips:trip-create"), self.data())   # round_trip box left out = off
        trip = Trip.objects.get(title="Roman weekend")
        self.assertEqual((trip.origin_city, trip.round_trip, trip.moods), ("Chicago", False, "Food, Culture"))

    def test_round_trip_ticked(self):
        self.client.post(reverse("trips:trip-create"), self.data(round_trip="on"))
        self.assertTrue(Trip.objects.get(title="Roman weekend").round_trip)

    def test_unknown_mood_is_an_error_next_to_the_field(self):
        resp = self.client.post(reverse("trips:trip-create"), self.data(moods=["Skydiving"]))
        self.assertEqual(resp.status_code, 200)
        self.assertIn("moods", resp.context["form"].errors)
        self.assertFalse(Trip.objects.filter(title="Roman weekend").exists())

    def test_form_has_phone_keyboard_hints(self):
        html = self.client.get(reverse("trips:trip-create")).content.decode()
        self.assertIn('inputmode="numeric"', html)
        self.assertIn('<select name="origin_city"', html)   # a list to pick from, no typing

    def test_moods_reach_the_day_plan_prompt(self):
        self.client.post(reverse("trips:trip-create"), self.data())
        trip = Trip.objects.get(title="Roman weekend")
        seen = []
        with mock.patch.object(itinerary, "draft_city", side_effect=lambda city, days, text, *a, **k: seen.append(text) or []):
            itinerary.draft_trip(trip, "wine", False)
        self.assertIn("Food, Culture", seen[0])
        self.assertIn("wine", seen[0])


class LikeTests(SignedInMixin, TestCase):
    signed_in_as = "bob"

    def setUp(self):
        super().setUp()
        owner = make_traveler("alice")
        rome = make_destination()
        self.public = public_trip(owner, rome, "Italy loop", TODAY + timedelta(days=30))
        self.private = make_trip(owner, rome, "Secret", TODAY + timedelta(days=40))

    def test_like_toggles_and_counts(self):
        url = reverse("trips:trip-like", args=[self.public.pk])
        self.client.post(url)
        self.assertEqual(TripLike.objects.filter(trip=self.public).count(), 1)
        self.assertContains(self.client.get(reverse("trips:trip-list-generic")), "1 like")
        self.client.post(url)
        self.assertEqual(TripLike.objects.count(), 0)

    def test_private_trip_cannot_be_liked(self):
        self.assertEqual(self.client.post(reverse("trips:trip-like", args=[self.private.pk])).status_code, 404)

    def test_like_needs_login_and_post(self):
        self.client.logout()
        url = reverse("trips:trip-like", args=[self.public.pk])
        self.assertEqual(self.client.post(url).status_code, 302)
        self.assertEqual(TripLike.objects.count(), 0)
        self.client.force_login(self.public.owner.user)
        self.assertEqual(self.client.get(url).status_code, 405)


class HomeTests(SignedInMixin, TestCase):
    signed_in_as = "bob"

    def setUp(self):
        super().setUp()
        self.bob = Traveler.for_user(User.objects.get(username="bob"))
        self.alice = make_traveler("alice")
        self.rome = make_destination()

    def test_logged_out_visitor_sees_landing_without_member_trips(self):
        public_trip(self.alice, self.rome, "Italy loop", TODAY + timedelta(days=30))
        self.client.logout()
        resp = self.client.get(reverse("trips:home"))
        self.assertNotContains(resp, "Italy loop")
        self.assertContains(resp, reverse("trips:signup"))

    def test_next_trip_card_counts_days(self):
        make_trip(self.bob, self.rome, "Rome soon", TODAY + timedelta(days=12))
        resp = self.client.get(reverse("trips:home"))
        self.assertEqual(resp.context["days_to_go"], 12)
        self.assertContains(resp, "Rome soon")

    def test_trip_that_is_on_today_shows_todays_plan(self):
        trip = make_trip(self.bob, self.rome, "Rome now", TODAY - timedelta(days=1), nights=4)
        ItineraryItem.objects.create(stop=trip.stops.first(), category="activity", title="Colosseum visit", day_number=2)
        resp = self.client.get(reverse("trips:home"))
        self.assertEqual(resp.context["days_to_go"], 0)
        self.assertContains(resp, "Colosseum visit")

    def test_no_trip_means_no_countdown_card(self):
        self.assertIsNone(self.client.get(reverse("trips:home")).context["next_trip"])

    def test_recommended_skips_cities_i_already_planned(self):
        lisbon = make_destination("Lisbon", "Portugal")
        public_trip(self.alice, lisbon, "Portugal", TODAY + timedelta(days=30))
        make_trip(self.bob, self.rome, "Rome soon", TODAY + timedelta(days=12))
        public_trip(self.alice, self.rome, "Italy loop", TODAY + timedelta(days=30))
        names = [d.name for d in self.client.get(reverse("trips:home")).context["recommended"]]
        self.assertEqual(names, ["Lisbon"])


class TripsLikeYoursTests(TestCase):
    def setUp(self):
        self.me, self.other = make_traveler("me"), make_traveler("other")
        self.rome = make_destination()
        self.mine = make_trip(self.me, self.rome, "My Rome", date(2027, 5, 10), budget_min_usd=800,
                              budget_max_usd=1200, group_size=2)

    def like(self, title="Match", **over):
        start = over.pop("start", date(2027, 5, 12))
        fields = {"budget_min_usd": 1000, "budget_max_usd": 1500, **over}
        return public_trip(self.other, self.rome, title, start, **fields)

    def test_matches_destination_dates_budget_and_seats(self):
        match = self.like()
        self.assertEqual(list(discover.trips_like(self.mine)), [match])

    def test_each_rule_filters(self):
        self.like("Other dates", start=date(2027, 8, 1))
        self.like("Too pricey", budget_min_usd=3000, budget_max_usd=4000)
        self.like("Full", seats_open=0)
        public_trip(self.other, make_destination("Kyoto", "Japan"), "Elsewhere", date(2027, 5, 12))
        make_trip(self.other, self.rome, "Private", date(2027, 5, 12), budget_max_usd=1000)
        public_trip(self.me, self.rome, "Mine too", date(2027, 5, 12))
        self.assertEqual(list(discover.trips_like(self.mine)), [])


class CommunityHubTests(SignedInMixin, TestCase):
    signed_in_as = "bob"

    def setUp(self):
        super().setUp()
        self.alice = make_traveler("alice")
        rome = make_destination()
        public_trip(self.alice, rome, "Planned one", TODAY + timedelta(days=30))
        public_trip(self.alice, rome, "Done one", TODAY - timedelta(days=90), status=Trip.COMPLETED)
        make_trip(self.alice, rome, "Hidden", TODAY + timedelta(days=50))

    def test_planned_tab_is_the_default(self):
        resp = self.client.get(reverse("trips:trip-list-generic"))
        self.assertContains(resp, "Planned one")
        self.assertNotContains(resp, "Done one")
        self.assertNotContains(resp, "Hidden")

    def test_ended_trips_are_not_in_community(self):
        resp = self.client.get(reverse("trips:trip-list-generic"), {"tab": "completed"})
        self.assertNotContains(resp, "Done one")

    def test_verified_tick_and_request_to_join(self):
        resp = self.client.get(reverse("trips:trip-list-generic"))
        self.assertContains(resp, "verified-tick")
        self.assertContains(resp, "Request to join")

    def test_logged_out_visitor_is_sent_to_log_in(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse("trips:trip-list-generic")).status_code, 302)


class PagingTests(SignedInMixin, TestCase):
    signed_in_as = "bob"

    def setUp(self):
        super().setUp()
        self.alice = make_traveler("alice")
        rome = make_destination()
        for i in range(15):
            public_trip(self.alice, rome, f"Trip {i:02d}", TODAY + timedelta(days=30 + i))

    def test_all_trips_has_12_per_page(self):
        url = reverse("trips:trip-list")
        self.assertEqual(len(self.client.get(url).context["page_obj"]), 12)
        self.assertEqual(len(self.client.get(url, {"page": 2}).context["page_obj"]), 3)

    def test_bad_page_number_is_not_an_error(self):
        self.assertEqual(self.client.get(reverse("trips:trip-list"), {"page": "x"}).status_code, 200)

    def test_search_results_have_12_per_page(self):
        resp = self.client.get(reverse("trips:trip-search"), {"q": "Trip"})
        self.assertEqual(len(resp.context["results_page"]), 12)

    def test_community_hub_has_12_per_page(self):
        self.assertEqual(len(self.client.get(reverse("trips:trip-list-generic")).context["page_obj"]), 12)

    def test_profile_trips_have_12_per_page(self):
        self.client.force_login(self.alice.user)
        self.assertEqual(len(self.client.get(reverse("trips:my-trips")).context["trips_page"]), 12)


class SearchHintTests(SignedInMixin, TestCase):
    signed_in_as = "bob"

    def setUp(self):
        super().setUp()
        public_trip(make_traveler("alice"), make_destination(), "Italy loop", TODAY + timedelta(days=30),
                    budget_min_usd=1000, budget_max_usd=1500)

    def test_empty_search_shows_a_hint(self):
        resp = self.client.get(reverse("trips:trip-search"), {"q": "zzz"})
        self.assertContains(resp, "Try a shorter word")

    def test_empty_budget_search_shows_a_hint(self):
        resp = self.client.post(reverse("trips:trip-search"), {"max_budget": "100", "group_size": "1"})
        self.assertContains(resp, "Try a higher budget")

    def test_budget_ranges_overlap(self):
        # The trip costs 1000-1500. A traveler who can spend 1400-2000 overlaps it, even though 1400 > 1000.
        found = lambda low, high: self.client.post(reverse("trips:trip-search"), {
            "min_budget": low, "max_budget": high, "group_size": "1"}).context["budget_results"]
        self.assertEqual(len(found("1400", "2000")), 1)
        self.assertEqual(len(found("1600", "2000")), 0)   # starts above the trip's top price
        self.assertEqual(len(found("", "1200")), 1)       # no minimum: the old behaviour
