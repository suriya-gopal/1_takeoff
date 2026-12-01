"""Fixes from the phone test pass (15 Nov): error page, empty-day button, unlabelled city dropdowns."""

from datetime import date

from django.test import TestCase
from django.urls import reverse

from .factories import SignedInMixin, make_destination, make_traveler, make_trip
from .models import ItineraryItem, Trip


class ForbiddenPageTests(SignedInMixin, TestCase):
    def test_non_staff_dashboard_shows_the_site_layout(self):
        response = self.client.get(reverse("trips:dashboard"))
        self.assertEqual(response.status_code, 403)
        self.assertContains(response, "Back to home", status_code=403)


class EmptyDayTests(TestCase):
    def setUp(self):
        owner = make_traveler("alice")
        self.trip = make_trip(owner, make_destination("Rome"), nights=2, start=date(2026, 5, 1),
                              status=Trip.PLANNED)
        ItineraryItem.objects.create(stop=self.trip.stops.first(), category=ItineraryItem.ACTIVITY,
                                     title="Uffizi", day_number=1)
        self.client.force_login(owner.user)

    def test_empty_day_offers_draft_and_filled_day_offers_redo(self):
        html = self.client.get(reverse("trips:trip-detail", args=[self.trip.pk]) + "?tab=days").content.decode()
        self.assertEqual(html.count("Redo this day"), 1)
        self.assertGreaterEqual(html.count("Draft this day"), 1)


class PlanFormLabelTests(SignedInMixin, TestCase):
    def test_optional_city_dropdowns_have_an_accessible_name(self):
        html = self.client.get(reverse("trips:trip-create")).content.decode()
        self.assertIn('aria-label="Stop 2', html)
        self.assertIn('aria-label="Stop 3', html)


class MenuPageTests(SignedInMixin, TestCase):
    """/more/ lists the pages that are not in the navigation."""


    def test_menu_page_still_works_without_javascript(self):
        response = self.client.get(reverse("trips:more"))
        self.assertContains(response, "Log out")
        self.assertContains(response, 'class="menu-list"')


class ProfileCardTests(SignedInMixin, TestCase):
    def test_each_detail_is_its_own_line_so_it_can_stack_on_a_phone(self):
        html = self.client.get(reverse("trips:my-profile")).content.decode()
        self.assertGreaterEqual(html.count('class="fact"'), 2)  # verification line and member-since line
        self.assertIn('<span class="fact">Member since', html)
