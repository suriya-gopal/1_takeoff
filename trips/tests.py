"""
Model constraints, pages, search, forms and the JSON API.

Run with:  python manage.py test trips
"""

from datetime import date, timedelta

from django.contrib.auth.models import User
from django.db.models import ProtectedError
from django.db.utils import IntegrityError
from django.test import Client, TestCase
from django.urls import reverse

from .factories import SignedInMixin, make_staff
from .models import Destination, ItineraryItem, JoinRequest, Traveler, Trip, TripStop


class TripModelConstraintTests(TestCase):
    """Exercises the uniqueness constraints and deletion behaviour."""

    def setUp(self):
        self.rome = Destination.objects.create(name="Rome", country="Italy")
        self.owner = Traveler.objects.create(
            user=User.objects.create_user("alice", "alice@illinois.edu", "pw"),
            display_name="Alice",
            is_domain_verified=True,
        )
        self.trip = Trip.objects.create(
            owner=self.owner,
            title="Italy loop",
            start_date=date(2026, 5, 1),
            end_date=date(2026, 5, 8),
            visibility=Trip.PUBLIC,
        )
        self.stop = TripStop.objects.create(
            trip=self.trip, destination=self.rome, position=1, nights=3
        )

    def test_same_city_cannot_appear_twice_in_one_trip(self):
        with self.assertRaises(IntegrityError):
            TripStop.objects.create(
                trip=self.trip, destination=self.rome, position=2, nights=1
            )

    def test_two_cities_cannot_share_a_route_position(self):
        milan = Destination.objects.create(name="Milan", country="Italy")
        with self.assertRaises(IntegrityError):
            TripStop.objects.create(
                trip=self.trip, destination=milan, position=1, nights=2
            )

    def test_destination_in_use_is_protected_from_deletion(self):
        with self.assertRaises(ProtectedError):
            self.rome.delete()

    def test_deleting_a_trip_cascades_to_stops_and_items(self):
        ItineraryItem.objects.create(
            stop=self.stop, category=ItineraryItem.ACTIVITY,
            title="Colosseum", day_number=1,
        )
        self.trip.delete()
        self.assertEqual(TripStop.objects.count(), 0)
        self.assertEqual(ItineraryItem.objects.count(), 0)
        # The shared Destination survives; only the trip's own rows went away.
        self.assertEqual(Destination.objects.filter(pk=self.rome.pk).count(), 1)

    def test_one_join_request_per_person_per_trip(self):
        bob = Traveler.objects.create(
            user=User.objects.create_user("bob", "bob@illinois.edu", "pw"),
            display_name="Bob",
        )
        JoinRequest.objects.create(trip=self.trip, requester=bob)
        with self.assertRaises(IntegrityError):
            JoinRequest.objects.create(trip=self.trip, requester=bob)


class TripDataTestCase(SignedInMixin, TestCase):
    """
    Small shared data set: one public planned trip, one private draft, one completed, all owned by
    Alice. Tests run signed in as Bob, a traveler who owns none of them.
    """

    signed_in_as = "bob"

    @classmethod
    def setUpTestData(cls):
        cls.rome = Destination.objects.create(name="Rome", country="Italy")
        cls.lisbon = Destination.objects.create(name="Lisbon", country="Portugal")
        cls.kyoto = Destination.objects.create(name="Kyoto", country="Japan")
        cls.alice = Traveler.objects.create(
            user=User.objects.create_user("alice", "alice@illinois.edu", "pw"),
            display_name="Alice", is_domain_verified=True)
        cls.bob = Traveler.objects.create(
            user=User.objects.create_user("bob", "bob@example.com", "pw"), display_name="Bob")

        def make(title, dest, **kw):
            trip = Trip.objects.create(
                owner=cls.alice, title=title, start_date=date(2027, 5, 1), end_date=date(2027, 5, 8), **kw)  # ahead of today, or complete_finished() would close it
            TripStop.objects.create(trip=trip, destination=dest, position=1, nights=7)
            return trip

        cls.public = make("Italy loop", cls.rome, visibility=Trip.PUBLIC, status=Trip.PLANNED,
                          seats_open=2, budget_min_usd=1000, budget_max_usd=1500)
        cls.private = make("Secret Lisbon", cls.lisbon, visibility=Trip.PRIVATE, status=Trip.DRAFT)
        cls.done = make("Kyoto memories", cls.kyoto, visibility=Trip.PUBLIC, status=Trip.COMPLETED)


class UrlAndNavigationTests(TripDataTestCase):
    def test_home_page_and_nav_use_named_urls(self):
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        for name in ("trips:trip-search", "trips:trip-create"):
            self.assertContains(resp, reverse(name))

    def test_get_absolute_url_matches_detail_route(self):
        self.assertEqual(self.public.get_absolute_url(), f"/trips/{self.public.pk}/")
        self.assertEqual(self.client.get(self.public.get_absolute_url()).status_code, 200)

    def test_list_links_to_detail_via_get_absolute_url(self):
        self.assertContains(self.client.get(reverse("trips:trip-list")), self.public.get_absolute_url())


class SearchTests(TripDataTestCase):
    def test_full_list_never_contains_private_trips(self):
        resp = self.client.get(reverse("trips:trip-search"), {"people": "1"})
        self.assertContains(resp, "Italy loop")
        self.assertNotContains(resp, "Secret Lisbon")

    def test_get_search_spans_relationships(self):
        resp = self.client.get(reverse("trips:trip-search"), {"q": "Italy"})   # matches destination *country*
        self.assertEqual([t.title for t in resp.context["search_results"]], ["Italy loop"])

    def test_search_leaves_out_ended_trips(self):
        resp = self.client.get(reverse("trips:trip-search"), {"q": "Kyoto"})
        self.assertEqual(list(resp.context["results_page"]), [])

    def test_post_budget_search(self):
        resp = self.client.post(reverse("trips:trip-search"), {"max_budget": "1200", "group_size": "2"})
        self.assertEqual([t.title for t in resp.context["budget_results"]], ["Italy loop"])
        resp = self.client.post(reverse("trips:trip-search"), {"max_budget": "500", "group_size": "1"})
        self.assertEqual(list(resp.context["budget_results"]), [])

    def test_post_budget_search_rejects_junk(self):
        resp = self.client.post(reverse("trips:trip-search"), {"max_budget": "abc"})
        self.assertIsNotNone(resp.context["budget_error"])

    def test_post_requires_csrf_token(self):
        strict = Client(enforce_csrf_checks=True)
        self.assertEqual(strict.post(reverse("trips:trip-search"), {"max_budget": "1200"}).status_code, 403)

    def test_aggregations_present(self):
        ctx = self.client.get(reverse("trips:trip-search")).context
        self.assertEqual(ctx["total_trips"], 2)            # Bob sees the two public trips, not Alice's private one
        self.assertEqual(ctx["public_trips"], 2)
        rome = [d for d in ctx["trips_per_destination"] if d.name == "Rome"][0]
        self.assertEqual(rome.n_trips, 1)
        self.assertNotIn("Lisbon", [d.name for d in ctx["trips_per_destination"]])


class ChartTests(TripDataTestCase):
    def test_chart_endpoint_returns_png(self):
        resp = self.client.get(reverse("trips:chart-trips-by-destination"))
        self.assertEqual(resp["Content-Type"], "image/png")
        self.assertTrue(resp.content.startswith(b"\x89PNG"))

    def test_chart_with_no_data_still_renders(self):
        Trip.objects.all().delete()
        self.assertEqual(self.client.get(reverse("trips:chart-trips-by-destination")).status_code, 200)

    def test_insights_page_has_text_description_and_caption(self):
        make_staff(self.client)
        resp = self.client.get(reverse("trips:insights"))
        self.assertContains(resp, 'aria-label="Bar chart')
        self.assertContains(resp, "<figcaption>")


class FormTests(TripDataTestCase):
    def valid_trip_data(self, **over):
        # Dates are counted from today, because the form refuses a trip that starts in the past.
        start = date.today() + timedelta(days=30)
        data = {"title": "Roman weekend", "start_date": start.isoformat(), "end_date": (start + timedelta(days=7)).isoformat(),
                "budget_min_usd": "800", "budget_max_usd": "1200", "group_size": "2", "seats_open": "2",
                "stop_1": self.rome.pk, "stop_2": self.lisbon.pk, "looking_for_companions": "on"}
        data.update(over)
        return data

    def test_create_trip_redirects_to_detail_and_builds_ordered_stops(self):
        resp = self.client.post(reverse("trips:trip-create"), self.valid_trip_data())
        trip = Trip.objects.get(title="Roman weekend")
        self.assertRedirects(resp, trip.get_absolute_url())
        self.assertEqual(trip.owner, self.bob)   # owner is the signed-in traveler, not a form field
        self.assertEqual(trip.visibility, Trip.PUBLIC)
        self.assertEqual([s.destination.name for s in trip.stops.all()], ["Rome", "Lisbon"])
        self.assertEqual(sum(s.nights for s in trip.stops.all()), 7)

    def test_unticked_companions_makes_private_draft(self):
        data = self.valid_trip_data(); data.pop("looking_for_companions")
        self.client.post(reverse("trips:trip-create"), data)
        trip = Trip.objects.get(title="Roman weekend")
        self.assertEqual((trip.visibility, trip.status, trip.seats_open), (Trip.PRIVATE, Trip.DRAFT, 0))

    def test_bad_dates_show_form_error_not_500(self):
        resp = self.client.post(reverse("trips:trip-create"), self.valid_trip_data(end_date="2026-10-01"))
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(Trip.objects.filter(title="Roman weekend").exists())

    def test_trip_cannot_start_in_the_past(self):
        yesterday = date.today() - timedelta(days=1)
        resp = self.client.post(reverse("trips:trip-create"), self.valid_trip_data(
            start_date=yesterday.isoformat(), end_date=date.today().isoformat()))
        self.assertEqual(resp.status_code, 200)
        self.assertIn("start_date", resp.context["form"].errors)
        self.assertFalse(Trip.objects.filter(title="Roman weekend").exists())

    def test_trip_cannot_be_longer_than_60_nights(self):
        start = date.today() + timedelta(days=10)
        resp = self.client.post(reverse("trips:trip-create"), self.valid_trip_data(
            start_date=start.isoformat(), end_date=(start + timedelta(days=61)).isoformat()))
        self.assertIn("end_date", resp.context["form"].errors)
        ok = self.client.post(reverse("trips:trip-create"), self.valid_trip_data(
            start_date=start.isoformat(), end_date=(start + timedelta(days=60)).isoformat(), stop_2=""))
        self.assertEqual(ok.status_code, 302)

    def test_join_request_post_creates_row_then_redirects(self):
        url = self.public.get_absolute_url()
        resp = self.client.post(url, {"message": "Count me in"})
        self.assertRedirects(resp, url)
        self.assertEqual(JoinRequest.objects.get(trip=self.public, requester=self.bob).message, "Count me in")

    def test_asking_again_while_a_request_exists_is_refused(self):
        url = self.public.get_absolute_url()
        self.client.post(url, {"message": "one"})
        resp = self.client.post(url, {"message": "two"})
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(JoinRequest.objects.filter(trip=self.public).count(), 1)
        self.assertEqual(JoinRequest.objects.get(trip=self.public).message, "one")

    def test_accepted_companion_cannot_reset_to_pending(self):
        JoinRequest.objects.create(trip=self.public, requester=self.bob, status=JoinRequest.ACCEPTED)
        resp = self.client.post(self.public.get_absolute_url(), {"message": "again"})
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(JoinRequest.objects.get(trip=self.public).status, JoinRequest.ACCEPTED)

    def test_can_ask_again_after_a_decline_but_only_twice(self):
        url = self.public.get_absolute_url()
        join = JoinRequest.objects.create(trip=self.public, requester=self.bob, status=JoinRequest.DECLINED, decline_count=1)
        self.assertEqual(self.client.post(url, {"message": "second try"}).status_code, 302)
        join.refresh_from_db()
        self.assertEqual((join.status, join.message), (JoinRequest.PENDING, "second try"))
        join.status, join.decline_count = JoinRequest.DECLINED, 2     # declined a second time
        join.save()
        self.assertEqual(self.client.post(url, {"message": "third try"}).status_code, 400)
        join.refresh_from_db()
        self.assertEqual(join.status, JoinRequest.DECLINED)

    def test_rejecting_a_request_counts_the_decline(self):
        join = JoinRequest.objects.create(trip=self.public, requester=self.bob)
        self.client.force_login(self.alice.user)
        self.client.post(reverse("trips:decide-join-request", args=[self.public.pk, join.pk]), {"decision": "reject"})
        join.refresh_from_db()
        self.assertEqual((join.status, join.decline_count), (JoinRequest.DECLINED, 1))

    def test_owner_cannot_join_own_trip_and_private_trip_is_closed(self):
        self.client.force_login(self.alice.user)
        resp = self.client.post(self.public.get_absolute_url(), {"message": ""})
        self.assertEqual(resp.status_code, 400)
        self.client.force_login(self.bob.user)
        # Alice's private trip does not exist as far as Bob can tell.
        resp = self.client.post(self.private.get_absolute_url(), {"message": ""})
        self.assertEqual(resp.status_code, 404)
        self.assertEqual(JoinRequest.objects.count(), 0)


class ApiTests(TripDataTestCase):
    def test_api_trips_only_public_and_json_mime(self):
        resp = self.client.get(reverse("trips:api-trips"))
        self.assertEqual(resp["Content-Type"], "application/json")
        titles = {t["title"] for t in resp.json()["results"]}
        self.assertEqual(titles, {"Italy loop", "Kyoto memories"})

    def test_api_filters(self):
        get = lambda **p: self.client.get(reverse("trips:api-trips"), p).json()
        self.assertEqual(get(country="italy")["count"], 1)
        self.assertEqual(get(status="completed")["count"], 1)
        self.assertEqual(get(max_budget="900")["count"], 1)      # Kyoto (budget 0) only
        self.assertEqual(get(min_seats="2")["count"], 1)
        self.assertEqual(get(q="zzz")["count"], 0)

    def test_api_bad_param_is_400_json(self):
        resp = self.client.get(reverse("trips:api-trips"), {"max_budget": "lots"})
        self.assertEqual(resp.status_code, 400)
        self.assertIn("error", resp.json())

    def test_api_exposes_no_private_owner_data(self):
        body = self.client.get(reverse("trips:api-trips")).content.decode()
        self.assertNotIn("alice@illinois.edu", body)

    def test_cbv_api_counts_public_trips(self):
        data = self.client.get(reverse("trips:api-destinations"), {"country": "Portugal"}).json()
        self.assertEqual(data["results"][0]["public_trips"], 0)   # its only trip is private

    def test_mime_types_differ(self):
        ct = lambda name: self.client.get(reverse(name))["Content-Type"]
        self.assertEqual(ct("trips:api-ping-json"), "application/json")
        self.assertEqual(ct("trips:api-ping-http-manual-json"), "application/json")
        self.assertTrue(ct("trips:api-ping-http-default").startswith("text/html"))
        self.assertEqual(ct("trips:api-ping-http-text"), "text/plain")
