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


class MenuDrawerTests(SignedInMixin, TestCase):
    """The hamburger opens a drawer over the current page; /more/ stays as the no-JavaScript fallback."""

    def drawer(self, html):
        return html.split('id="menu-drawer"')[1].split("</nav>")[0]

    def test_signed_in_pages_have_a_closed_drawer_wired_to_the_hamburger(self):
        html = self.client.get(reverse("trips:home")).content.decode()
        self.assertIn('aria-controls="menu-drawer"', html)
        self.assertIn('aria-expanded="false"', html)
        drawer = self.drawer(html)
        for text in ("Search trips", "Terms and conditions", "Privacy", "Log out"):
            self.assertIn(text, drawer)

    def test_signed_out_pages_have_no_drawer(self):
        self.client.logout()
        self.assertNotContains(self.client.get(reverse("trips:login")), "menu-drawer")

    def test_menu_page_still_works_without_javascript(self):
        response = self.client.get(reverse("trips:more"))
        self.assertContains(response, "Log out")
        self.assertContains(response, 'class="menu-list"')


class HeaderTests(SignedInMixin, TestCase):
    """One-row header: logo mark and name, text links, search, Plan a trip, account menu."""

    def header(self, response):
        return response.content.decode().split("<header")[1].split("</header>")[0]

    def test_links_live_in_the_header_and_search_is_not_repeated(self):
        header = self.header(self.client.get(reverse("trips:home")))
        nav = header.split('class="subnav"')[1].split("</nav>")[0]
        for label in (">Home<", ">Community<", ">Trips<", ">Insights<", ">Reports<"):
            self.assertIn(label, nav)
        self.assertNotIn(">Search<", nav)

    def test_logo_is_the_team_logo_in_a_small_cropped_file(self):
        header = self.header(self.client.get(reverse("trips:home")))
        self.assertIn('class="brand-logo"', header)
        self.assertIn("logo-mark.png", header)
        self.assertNotIn("logo.png", header)  # the 860 KB original is only for the favicon

    def test_account_menu_holds_profile_and_log_out(self):
        header = self.header(self.client.get(reverse("trips:home")))
        menu = header.split('class="account"')[1]
        for text in ("My profile", "Log out", "data-logout"):
            self.assertIn(text, menu)
        self.assertIn("+ Plan a trip", header)

    def test_signed_out_header_offers_log_in_and_sign_up(self):
        self.client.logout()
        header = self.header(self.client.get(reverse("trips:home")))
        self.assertIn("Log in", header)
        self.assertIn("Sign up", header)
        self.assertNotIn('class="account"', header)

    def test_tablet_widths_get_a_search_icon_link(self):
        header = self.header(self.client.get(reverse("trips:home")))
        self.assertIn('<a class="header-search-icon" href="%s"' % reverse("trips:trip-search"), header)


class ProfileCardTests(SignedInMixin, TestCase):
    def test_each_detail_is_its_own_line_so_it_can_stack_on_a_phone(self):
        html = self.client.get(reverse("trips:my-profile")).content.decode()
        self.assertGreaterEqual(html.count('class="fact"'), 2)  # verification line and member-since line
        self.assertIn('<span class="fact">Member since', html)
