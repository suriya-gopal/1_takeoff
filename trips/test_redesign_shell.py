"""The shared shell: mountain banner, one navigation (dock, rail or side menu by width) and nothing unreachable."""

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .factories import SignedInMixin

LINKS = ("home", "trip-list", "trip-create", "trip-list-generic", "my-profile")


def part(response, start, end):
    return response.content.decode().split(start)[1].split(end)[0]


class MemberShellTests(SignedInMixin, TestCase):
    def nav(self, name="home"):
        return part(self.client.get(reverse("trips:" + name)), '<nav class="nav"', "</nav>")

    def test_old_header_drawer_and_footer_are_gone(self):
        page = self.client.get(reverse("trips:home"))
        for gone in ("site-header", "menu-drawer", "site-footer", "tabbar"):
            self.assertNotContains(page, gone)
        self.assertContains(page, 'class="banner')

    def test_navigation_holds_every_member_page(self):
        nav = self.nav()
        for name in LINKS:
            self.assertIn(f'href="{reverse("trips:" + name)}"', nav, name)
        # Terms, Privacy, Credits and Log out live on Profile at every width, not in the side menu.
        for name in ("terms", "privacy", "photo-credits"):
            self.assertNotIn(f'href="{reverse("trips:" + name)}"', nav, name)
        self.assertNotIn("data-logout", nav)
        self.assertNotIn(reverse("trips:dashboard"), nav)

    def test_staff_get_ai_usage(self):
        User.objects.filter(username="viewer").update(is_staff=True)
        self.assertIn(f'href="{reverse("trips:dashboard")}"', self.nav())

    def test_the_current_page_is_marked(self):
        User.objects.filter(username="viewer").update(is_staff=True)
        self.assertIn(f'href="{reverse("trips:insights")}" class="wide on" aria-current="page"', self.nav("insights"))

    def test_profile_reaches_what_the_phone_dock_leaves_out(self):
        menu = part(self.client.get(reverse("trips:my-profile")), '<ul class="menu-list settings">', "</ul>")
        for name in ("terms", "privacy", "photo-credits", "download-data", "delete-account"):
            self.assertIn(f'href="{reverse("trips:" + name)}"', menu, name)
        self.assertIn("data-logout", menu)

    def test_menu_page_still_works(self):
        self.assertContains(self.client.get(reverse("trips:more")), 'class="menu-list"')


class VisitorShellTests(TestCase):
    def test_visitor_gets_log_in_sign_up_and_legal_links_but_no_member_navigation(self):
        page = self.client.get(reverse("trips:home"))
        self.assertNotContains(page, '<nav class="nav"')
        banner = part(page, '<header class="banner', "</header>")
        self.assertIn(reverse("trips:login"), banner)
        self.assertIn(reverse("trips:signup"), banner)
        legal = part(page, '<footer class="legal">', "</footer>")
        self.assertIn(reverse("trips:terms"), legal)
        self.assertIn(reverse("trips:privacy"), legal)
