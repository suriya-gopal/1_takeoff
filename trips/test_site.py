"""Every page and endpoint answers, and unknown addresses get the branded 404 page."""

from datetime import date, timedelta

from django.test import TestCase, override_settings
from django.urls import reverse

from .factories import SignedInMixin, make_destination, make_traveler, make_trip
from .models import Trip


class SiteRouteTests(SignedInMixin, TestCase):
    @classmethod
    def setUpTestData(cls):
        trip = make_trip(make_traveler(), make_destination(), "Italy loop", date(2026, 5, 1),
                         visibility=Trip.PUBLIC, status=Trip.PLANNED, seats_open=2)
        cls.pk = trip.pk

    def test_named_routes_respond_successfully(self):
        names = [
            "home", "trip-manual", "trip-list", "trip-list-generic", "trip-search", "trip-create",
            "insights", "chart-spec-destinations", "chart-spec-departures", "chart-trips-by-destination",
            "reports", "export-trips-csv", "export-trips-json", "api-trips", "api-destinations",
            "api-destinations-popular", "api-insights-destinations", "api-insights-departures",
            "api-ping-json", "api-ping-http-manual-json", "api-ping-http-default", "api-ping-http-text",
        ]
        for name in names:
            with self.subTest(route=name):
                self.assertEqual(self.client.get(reverse(f"trips:{name}")).status_code, 200)
        for name in ("trip-detail", "trip-budget"):
            with self.subTest(route=name):
                self.assertEqual(self.client.get(reverse(f"trips:{name}", args=[self.pk])).status_code, 200)

    @override_settings(DEBUG=False, ALLOWED_HOSTS=["testserver"])
    def test_unknown_address_shows_the_site_404_page(self):
        response = self.client.get("/no/such/page/")
        self.assertContains(response, "We couldn&rsquo;t find that page", status_code=404)

    def test_navigation_links_to_insights_and_reports(self):
        response = self.client.get(reverse("trips:home"))
        self.assertContains(response, reverse("trips:insights"))
        self.assertContains(response, reverse("trips:reports"))


class LegalPageTests(TestCase):
    def test_terms_and_privacy_cover_what_members_must_be_told(self):
        terms = self.client.get(reverse("trips:terms"))
        self.assertContains(terms, "can be wrong")
        self.assertContains(terms, "not legal advice")
        privacy = self.client.get(reverse("trips:privacy"))
        self.assertContains(privacy, "questions you ask")
        self.assertContains(privacy, "deleted with your account")
        self.assertContains(privacy, "Gemini")
        self.assertContains(privacy, "improve its products")
        self.assertContains(privacy, "only cities, dates and interests")
        self.assertContains(privacy, "not legal advice")


class FinishedTripsTests(TestCase):
    """Seed trips are dated in the past: a planned trip whose end date has passed is moved to Completed."""

    def setUp(self):
        owner, rome = make_traveler(), make_destination()
        public = dict(visibility=Trip.PUBLIC, status=Trip.PLANNED, seats_open=1)
        self.old = make_trip(owner, rome, "Old trip", date.today() - timedelta(days=30), nights=5, **public)
        self.future = make_trip(owner, rome, "Future trip", date.today() + timedelta(days=30), nights=5, **public)
        self.private = make_trip(owner, rome, "Old draft", date.today() - timedelta(days=30), nights=5)

    def test_only_finished_planned_trips_are_completed(self):
        self.assertEqual(Trip.complete_finished(), 1)
        for trip in (self.old, self.future, self.private):
            trip.refresh_from_db()
        self.assertEqual((self.old.status, self.future.status, self.private.status),
                         (Trip.COMPLETED, Trip.PLANNED, Trip.DRAFT))

    def test_community_planned_tab_hides_finished_trips(self):
        self.client.force_login(make_traveler("reader").user)
        planned = self.client.get(reverse("trips:trip-list-generic"))
        self.assertContains(planned, "Future trip")
        self.assertNotContains(planned, "Old trip")
        self.assertContains(self.client.get(reverse("trips:trip-list-generic") + "?tab=completed"), "Old trip")
