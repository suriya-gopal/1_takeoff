from datetime import date, timedelta

from django.test import TestCase
from django.urls import reverse

from trips.factories import make_destination, make_traveler, make_trip
from trips.models import Trip

SOON = date.today() + timedelta(days=30)


class OneSearchTests(TestCase):
    def setUp(self):
        owner = make_traveler("searchowner")
        rome = make_destination("Rome")
        for title, extra in [("Cheap", {"budget_max_usd": 800, "budget_min_usd": 500, "seats_open": 1}),
                             ("Pricey", {"budget_max_usd": 3000, "budget_min_usd": 2000, "seats_open": 4}),
                             ("Roomy", {"budget_max_usd": 900, "budget_min_usd": 600, "seats_open": 3})]:
            make_trip(owner, rome, title, SOON, visibility="public", status="planned", **extra)
        make_trip(owner, rome, "Long ago", date.today() - timedelta(days=60), visibility="public", status="completed")
        self.client.force_login(make_traveler("searcher").user)

    def found(self, **params):
        response = self.client.get(reverse("trips:trip-search"), params)
        return sorted(t.title for t in response.context["results_page"])

    def test_one_form_filters_by_budget_and_people_too(self):
        self.assertEqual(self.found(max_budget="1000"), ["Cheap", "Roomy"])
        self.assertEqual(self.found(max_budget="1000", people="2"), ["Roomy"])
        self.assertEqual(self.found(q="rome"), ["Cheap", "Pricey", "Roomy"])

    def test_a_bad_number_is_ignored_not_an_error(self):
        self.assertEqual(self.found(q="rome", max_budget="abc", people="-3"), ["Cheap", "Pricey", "Roomy"])

    def test_ended_trips_never_show_and_there_is_one_form(self):
        html = self.client.get(reverse("trips:trip-search")).content.decode()
        self.assertNotIn("Long ago", html)
        self.assertNotIn("Completed trips", html)
        self.assertNotIn('id="budget"', html)
        self.assertEqual(self.found(q="Long ago"), [])

    def test_the_summaries_are_for_staff_only(self):
        url = reverse("trips:trip-search")
        for word in ("Summaries", "Show the numbers"):
            self.assertNotContains(self.client.get(url), word)
        staff = make_traveler("searchstaff")
        staff.user.is_staff = True
        staff.user.save()
        self.client.force_login(staff.user)
        for word in ("Summaries", "Show the numbers"):
            self.assertContains(self.client.get(url), word)

    def test_end_date_limits_the_results(self):
        url_end = (SOON + timedelta(days=60)).isoformat()
        self.assertEqual(self.found(ends_by=url_end), ["Cheap", "Pricey", "Roomy"])
        self.assertEqual(self.found(ends_by=SOON.isoformat()), [])
        self.assertEqual(self.found(q="rome", ends_by="2026-99-99"), ["Cheap", "Pricey", "Roomy"])

    def test_nothing_is_listed_until_a_search_is_made(self):
        response = self.client.get(reverse("trips:trip-search"))
        for title in ("Cheap", "Pricey", "Roomy", "All community trips"):
            self.assertNotContains(response, title)
        self.assertContains(self.client.get(reverse("trips:trip-search"), {"q": "rome"}), "Cheap")


class TodayPanelTests(TestCase):
    def test_it_says_which_trip_today_belongs_to(self):
        me = make_traveler("todayme")
        make_trip(me, make_destination("Rome"), "Happening now", date.today() - timedelta(days=1), status="planned")
        self.client.force_login(me.user)
        html = self.client.get(reverse("trips:home")).content.decode()
        self.assertIn("<small>Happening now &middot; Day 2 of", html)
