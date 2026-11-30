"""A footer without placeholders, and members can delete their own account."""

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .factories import SignedInMixin, make_destination, make_traveler, make_trip
from .models import JoinRequest, Traveler, Trip


class FooterTests(SignedInMixin, TestCase):
    def footer(self):
        html = self.client.get(reverse("trips:home")).content.decode()
        return html.split('<footer class="site-footer">')[1].split("</footer>")[0]

    def test_no_placeholder_address_or_developer_links(self):
        footer = self.footer()
        for gone in ("mailto:", "xyz@", "JSON", "/api/"):
            self.assertNotIn(gone, footer)

    def test_the_useful_links_stay(self):
        footer = self.footer()
        for name in ("home", "trip-list-generic", "trip-create", "trip-search", "terms", "privacy"):
            self.assertIn(f'href="{reverse("trips:" + name)}"', footer, name)

    def test_visitors_get_sign_up_and_log_in(self):
        self.client.logout()
        footer = self.footer()
        self.assertIn(reverse("trips:signup"), footer)
        self.assertNotIn(reverse("trips:trip-search"), footer)


class DeleteAccountTests(TestCase):
    def setUp(self):
        self.me = make_traveler("alice")
        self.host = make_traveler("bob")
        rome = make_destination("Rome")
        self.mine = make_trip(self.me, rome, title="Mine")
        self.theirs = make_trip(self.host, rome, title="Theirs", visibility=Trip.PUBLIC, seats_open=0)
        JoinRequest.objects.create(trip=self.theirs, requester=self.me, status=JoinRequest.ACCEPTED)
        self.url = reverse("trips:delete-account")
        self.client.force_login(self.me.user)

    def test_page_explains_and_is_linked(self):
        self.assertContains(self.client.get(self.url), "cannot be undone")
        self.assertContains(self.client.get(reverse("trips:my-profile")), self.url)
        self.assertContains(self.client.get(reverse("trips:privacy")), self.url)

    def test_wrong_username_deletes_nothing(self):
        self.assertEqual(self.client.post(self.url, {"username": "bob"}).status_code, 400)
        self.assertTrue(User.objects.filter(username="alice").exists())

    def test_deleting_removes_my_data_and_frees_my_seat(self):
        self.assertRedirects(self.client.post(self.url, {"username": "alice"}), reverse("trips:home"))
        self.assertFalse(User.objects.filter(username="alice").exists())
        self.assertFalse(Traveler.objects.filter(pk=self.me.pk).exists())
        self.assertFalse(Trip.objects.filter(pk=self.mine.pk).exists())
        self.theirs.refresh_from_db()
        self.assertEqual(self.theirs.seats_open, 1)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_needs_sign_in(self):
        self.client.logout()
        self.assertEqual(self.client.get(self.url).status_code, 302)

    def test_an_administrator_cannot_delete_themselves_here(self):
        User.objects.filter(pk=self.me.user.pk).update(is_superuser=True)
        self.assertEqual(self.client.post(self.url, {"username": "alice"}).status_code, 403)
        self.assertTrue(User.objects.filter(username="alice").exists())


class DeveloperLinksTests(TestCase):
    """Raw JSON links are for staff, not for members."""

    def pages(self, user):
        self.client.force_login(user)
        trip = make_trip(make_traveler(f"owner-{user.username}"), make_destination("Rome"), visibility=Trip.PUBLIC)
        self.assertEqual(self.client.get(reverse("trips:trip-budget", args=[trip.pk])).status_code, 200)
        return self.client.get(reverse("trips:insights")).content.decode()

    def test_members_do_not_see_them(self):
        self.assertNotIn("open JSON", self.pages(make_traveler("member").user))

    def test_staff_still_do(self):
        user = make_traveler("boss").user
        User.objects.filter(pk=user.pk).update(is_staff=True)
        self.assertIn("open JSON", self.pages(User.objects.get(pk=user.pk)))
