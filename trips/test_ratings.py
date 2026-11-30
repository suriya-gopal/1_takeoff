"""Star ratings: only people who went may rate a finished trip; two ratings are needed before a score shows."""

from datetime import date, timedelta

from django.test import TestCase
from django.urls import reverse

from trips.factories import make_destination, make_traveler, make_trip
from trips.models import JoinRequest, Trip, TripRating

SOON = date.today() + timedelta(days=30)
PAST = date.today() - timedelta(days=60)


def finished(owner, city, title, start=PAST, **fields):
    return make_trip(owner, city, title, start, visibility=fields.pop("visibility", "public"),
                     status=fields.pop("status", "completed"), **fields)


def went(trip, *travelers):
    for traveler in travelers:
        JoinRequest.objects.create(trip=trip, requester=traveler, status=JoinRequest.ACCEPTED)


def rate(trip, *pairs):
    for traveler, stars in pairs:
        TripRating.objects.create(trip=trip, traveler=traveler, stars=stars)


class WhoMayRateTests(TestCase):
    def setUp(self):
        self.owner, self.mate, self.stranger = (make_traveler(n) for n in ("owner", "mate", "stranger"))
        self.rome = make_destination("Rome")
        self.trip = finished(self.owner, self.rome, "Done")
        went(self.trip, self.mate)

    def post(self, who, stars="4", trip=None, **extra):
        self.client.force_login(who.user)
        return self.client.post(reverse("trips:trip-rate", args=[(trip or self.trip).pk]), {"stars": stars, **extra})

    def test_a_traveler_who_went_can_rate_and_change_the_rating(self):
        self.assertEqual(self.post(self.mate, "4").status_code, 302)
        self.post(self.mate, "5")
        self.assertEqual(list(TripRating.objects.values_list("stars", flat=True)), [5])

    def test_the_owner_and_people_who_did_not_go_cannot(self):
        pending = make_traveler("pending")
        JoinRequest.objects.create(trip=self.trip, requester=pending)
        for who in (self.owner, self.stranger, pending):
            self.assertEqual(self.post(who).status_code, 404, who)
        self.assertEqual(TripRating.objects.count(), 0)

    def test_not_before_the_trip_is_over(self):
        planned = finished(self.owner, self.rome, "Ahead", SOON, status="planned")
        early = finished(self.owner, self.rome, "Marked early", SOON)   # "Mark completed" pressed before the dates
        for trip in (planned, early):
            went(trip, self.mate)
            self.assertEqual(self.post(self.mate, trip=trip).status_code, 404, trip.title)

    def test_only_one_to_five_by_post_and_never_off_site(self):
        for bad in ("0", "6", "x", ""):
            self.assertEqual(self.post(self.mate, bad).status_code, 400, bad)
        self.assertEqual(self.client.get(reverse("trips:trip-rate", args=[self.trip.pk])).status_code, 405)
        response = self.post(self.mate, next="https://evil.example.com/")
        self.assertRedirects(response, self.trip.get_absolute_url(), fetch_redirect_response=False)

    def test_the_question_appears_on_home_and_the_trip_only_for_who_went(self):
        action = reverse("trips:trip-rate", args=[self.trip.pk])
        self.client.force_login(self.mate.user)
        for url in (reverse("trips:home"), self.trip.get_absolute_url()):
            self.assertContains(self.client.get(url), action)
        self.client.force_login(self.owner.user)
        for url in (reverse("trips:home"), self.trip.get_absolute_url()):
            self.assertNotContains(self.client.get(url), action)

    def test_home_stops_asking_once_rated(self):
        rate(self.trip, (self.mate, 3))
        self.client.force_login(self.mate.user)
        self.assertNotContains(self.client.get(reverse("trips:home")), "How was")

    def test_ratings_are_in_the_data_download(self):
        rate(self.trip, (self.mate, 3))
        self.client.force_login(self.mate.user)
        self.assertEqual(self.client.get(reverse("trips:download-data")).json()["ratings"],
                         [{"trip": "Done", "stars": 3}])


class HighlyRatedTests(TestCase):
    def setUp(self):
        owner = make_traveler("owner")
        rome, kyoto = make_destination("Rome"), make_destination("Kyoto", "Japan")
        a, b, c = (make_traveler(n) for n in ("a", "b", "c"))
        rate(finished(owner, rome, "Great Rome"), (a, 5), (b, 5))
        rate(finished(owner, rome, "Good Rome"), (a, 4), (b, 4), (c, 4))
        rate(finished(owner, rome, "Poor Rome"), (a, 2), (b, 3))
        rate(finished(owner, rome, "One vote Rome"), (a, 5))
        rate(finished(owner, rome, "Secret Rome", visibility="private"), (a, 5), (b, 5))
        rate(finished(owner, kyoto, "Great Kyoto"), (a, 5), (b, 4))
        finished(owner, rome, "Coming Rome", SOON, status="planned")
        self.client.force_login(make_traveler("viewer").user)

    def titles(self, **params):
        return [t.title for t in self.client.get(reverse("trips:highly-rated"), params).context["trips"]]

    def test_best_average_first_with_at_least_two_ratings_and_four_stars(self):
        self.assertEqual(self.titles(), ["Great Rome", "Great Kyoto", "Good Rome"])
        self.assertEqual(self.titles(city="rome"), ["Great Rome", "Good Rome"])

    def test_the_card_shows_the_score_and_how_many_rated(self):
        self.assertContains(self.client.get(reverse("trips:highly-rated"), {"city": "japan"}), "4.5 (2)")

    def test_a_city_search_shows_them_under_the_results(self):
        response = self.client.get(reverse("trips:trip-search"), {"q": "Rome"})
        self.assertEqual([t.title for t in response.context["top_rated"]], ["Great Rome", "Good Rome"])
        self.assertContains(response, "Highly rated in Rome")
        self.assertContains(response, reverse("trips:highly-rated") + "?city=Rome")

    def test_nothing_extra_when_no_trip_qualifies(self):
        self.assertNotContains(self.client.get(reverse("trips:trip-search"), {"q": "Lisbon"}), "Highly rated in")

    def test_community_has_no_view_tabs(self):
        self.assertNotContains(self.client.get(reverse("trips:trip-list-generic")), 'aria-label="Community views"')
