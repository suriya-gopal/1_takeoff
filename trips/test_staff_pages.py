"""Insights, Reports and the trip downloads are for staff only."""
from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

PAGES = ("insights", "reports", "export-trips-csv", "export-trips-json")
MENU_PAGES = ("/", "/profile/", "/more/", "/trips/")


class StaffOnlyPagesTests(TestCase):
    def sign_in(self, staff):
        self.client.force_login(User.objects.create_user("staffer" if staff else "traveler", is_staff=staff))

    def test_a_traveler_cannot_open_them(self):
        self.sign_in(staff=False)
        for name in PAGES:
            self.assertEqual(self.client.get(reverse(f"trips:{name}")).status_code, 403, name)

    def test_staff_can_open_them(self):
        self.sign_in(staff=True)
        for name in PAGES:
            self.assertEqual(self.client.get(reverse(f"trips:{name}")).status_code, 200, name)

    def test_signed_out_visitors_are_sent_to_log_in(self):
        for name in PAGES:
            response = self.client.get(reverse(f"trips:{name}"))
            self.assertEqual(response.status_code, 302, name)
            self.assertIn(reverse("trips:login"), response["Location"])

    def test_travelers_see_no_links_to_them(self):
        self.sign_in(staff=False)
        for page in MENU_PAGES:
            response = self.client.get(page)
            for name in ("insights", "reports"):
                self.assertNotContains(response, f'href="{reverse(f"trips:{name}")}"')

    def test_staff_still_see_the_links(self):
        self.sign_in(staff=True)
        for page in ("/", "/more/"):
            response = self.client.get(page)
            for name in ("insights", "reports"):
                self.assertContains(response, f'href="{reverse(f"trips:{name}")}"')
