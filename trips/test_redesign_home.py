"""Redesigned Home: next-trip route ticket, today's plan, trips you can join and daily costs."""

from datetime import date, timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .factories import SignedInMixin, make_destination, make_traveler, make_trip
from .models import ItineraryItem, JoinRequest, Traveler, Trip, TripStop

TODAY = date.today()
SOON = TODAY + timedelta(days=30)


class HomeBase(SignedInMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.me = Traveler.for_user(User.objects.get(username="viewer"))
        self.rome = make_destination("Rome")

    def home(self):
        return self.client.get(reverse("trips:home"))


class RouteTicketTests(HomeBase):
    def trip_with(self, *names):
        trip = make_trip(self.me, make_destination(names[0]), "My route", SOON, nights=len(names))
        for position, name in enumerate(names[1:], 2):
            TripStop.objects.create(trip=trip, destination=make_destination(name), position=position, nights=1)
        return trip

    def stops(self):
        page = self.home()
        return [stop["code"] for stop in page.context["route"]], page

    def test_one_stop_and_a_missing_airport_code(self):
        self.trip_with("Lisbon")
        codes, page = self.stops()
        self.assertEqual(codes, ["LIS"])  # no airport code: first three letters
        self.assertContains(page, "h-road n1")

    def test_two_stops(self):
        self.trip_with("Milan", "Venice")
        codes, page = self.stops()
        self.assertEqual(codes, ["MIL", "VEN"])
        self.assertContains(page, "h-road n2")

    def test_more_than_three_stops_keeps_the_ends_and_counts_the_rest(self):
        self.trip_with("Milan", "Venice", "Florence", "Naples", "Palermo")
        codes, page = self.stops()
        self.assertEqual(codes, ["MIL", "VEN", "PAL"])
        self.assertContains(page, "2 more stops")

    def test_a_trip_with_no_stops(self):
        Trip.objects.create(owner=self.me, title="Bare", start_date=SOON, end_date=SOON + timedelta(days=2))
        self.assertContains(self.home(), "Route not set yet")

    def test_no_trips(self):
        page = self.home()
        self.assertContains(page, "No trip planned yet")
        self.assertContains(page, reverse("trips:trip-create"))

    def test_the_ticket_links_to_the_trip_its_days_and_ask(self):
        trip = self.trip_with("Milan")
        page = self.home()
        for url in (trip.get_absolute_url(), trip.get_absolute_url() + "?tab=days",
                    reverse("trips:ask-trip", args=[trip.pk])):
            self.assertContains(page, f'href="{url}"')


class TodayTests(HomeBase):
    def test_today_is_hidden_when_no_trip_is_on(self):
        make_trip(self.me, self.rome, "Later", SOON)
        self.assertNotContains(self.home(), "h-today")

    def test_today_shows_the_trip_in_progress_while_the_ticket_counts_down_to_the_next(self):
        now = make_trip(self.me, self.rome, "Rome now", TODAY - timedelta(days=1), nights=3)
        ItineraryItem.objects.create(stop=now.stops.first(), category="activity", title="Colosseum", day_number=2)
        later = make_trip(self.me, make_destination("Lisbon"), "Later", SOON)
        page = self.home()
        self.assertEqual(page.context["next_trip"], later)
        self.assertEqual(page.context["days_to_go"], 30)
        for text in ("Today in Rome", "Day 2 of 4", "Colosseum"):
            self.assertContains(page, text)

    def test_an_empty_day_says_so(self):
        make_trip(self.me, self.rome, "Rome now", TODAY, nights=3)
        self.assertContains(self.home(), "Nothing is planned for today yet")


class JoinableTests(HomeBase):
    def public(self, title, owner=None, **fields):
        fields = {"seats_open": 2, "visibility": Trip.PUBLIC, "status": Trip.PLANNED, "start": SOON, **fields}
        return make_trip(owner or make_traveler(title.replace(" ", "")), self.rome, title, **fields)

    def titles(self):
        return [trip.title for trip in self.home().context["joinable"]]

    def test_leaves_out_my_own_full_closed_and_ended_trips(self):
        self.public("Open")
        self.public("Mine", owner=self.me)
        self.public("Full", seats_open=0)
        self.public("Closed", status=Trip.COMPLETED)
        self.public("Draft", status=Trip.DRAFT)
        self.public("Ended", start=TODAY - timedelta(days=30))
        joined = self.public("Joined")
        JoinRequest.objects.create(trip=joined, requester=self.me, status=JoinRequest.ACCEPTED)
        self.assertEqual(self.titles(), ["Open"])

    def test_trips_like_mine_come_first(self):
        make_trip(self.me, self.rome, "My Rome", SOON + timedelta(days=60), budget_min_usd=800, budget_max_usd=1200)
        self.public("Sooner but different")
        self.public("Like mine", start=SOON + timedelta(days=61), budget_min_usd=900, budget_max_usd=1100)
        self.assertEqual(self.titles(), ["Like mine", "Sooner but different"])

    def test_a_card_opens_the_join_form(self):
        trip = self.public("Open")
        self.assertContains(self.home(), f'href="{trip.get_absolute_url()}?tab=people#join"')

    def test_nothing_to_join(self):
        self.assertContains(self.home(), "No trips are open to join")


class SearchPillTests(HomeBase):
    def test_home_has_one_search_form_that_sends_q(self):
        html = self.home().content.decode()
        self.assertEqual(html.count('role="search"'), 1)
        self.assertIn(f'action="{reverse("trips:trip-search")}"', html)
        self.assertIn('name="q"', html)
