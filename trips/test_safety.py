"""Report a trip or a member, and block a member (both ways), with the reports listed in the admin."""

from datetime import date

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .factories import make_destination, make_traveler, make_trip
from .models import Block, JoinRequest, Report, Trip


class Setup(TestCase):
    def setUp(self):
        self.alice, self.bob = make_traveler("alice"), make_traveler("bob")
        year = date.today().year + 1
        self.trip = make_trip(self.alice, make_destination("Rome"), title="Alice in Rome", start=date(year, 3, 1),
                              visibility=Trip.PUBLIC, status=Trip.PLANNED, seats_open=2)
        self.bobs = make_trip(self.bob, make_destination("Milan"), title="Bob in Milan", start=date(year, 4, 1),
                              visibility=Trip.PUBLIC, status=Trip.PLANNED, seats_open=2)
        self.client.force_login(self.bob.user)


class ReportTests(Setup):
    def report(self, **data):
        return self.client.post(reverse("trips:trip-report", args=[self.trip.pk]),
                                {"who": "trip", "reason": "spam", "details": "selling things", **data})

    def test_a_trip_can_be_reported_once(self):
        self.assertEqual(self.report().status_code, 302)
        self.report()
        report = Report.objects.get()
        self.assertEqual((report.reporter, report.trip, report.traveler, report.status),
                         (self.bob, self.trip, None, "open"))

    def test_the_owner_can_be_reported(self):
        self.report(who=str(self.alice.pk), reason="harassment")
        self.assertEqual(Report.objects.get().traveler, self.alice)

    def test_the_form_page_loads_and_a_bad_reason_is_refused(self):
        self.assertContains(self.client.get(reverse("trips:trip-report", args=[self.trip.pk])), "Report")
        self.assertEqual(self.report(reason="nonsense").status_code, 400)
        self.assertFalse(Report.objects.exists())

    def test_a_private_trip_and_a_stranger_cannot_be_reported(self):
        Trip.objects.filter(pk=self.trip.pk).update(visibility=Trip.PRIVATE)
        self.assertEqual(self.report().status_code, 404)

    def test_an_owner_can_report_someone_who_asked_to_join(self):
        JoinRequest.objects.create(trip=self.bobs, requester=self.alice)
        url = reverse("trips:trip-report", args=[self.bobs.pk])
        self.assertEqual(self.client.post(url, {"who": str(self.alice.pk), "reason": "unsafe"}).status_code, 302)
        stranger = make_traveler("carol")
        self.assertEqual(self.client.post(url, {"who": str(stranger.pk), "reason": "unsafe"}).status_code, 400)

    def test_the_trip_page_offers_it(self):
        page = self.client.get(self.trip.get_absolute_url() + "?tab=people")
        self.assertContains(page, reverse("trips:trip-report", args=[self.trip.pk]))
        self.assertContains(page, reverse("trips:block", args=[self.alice.pk]))

    def test_staff_see_the_list_in_the_admin(self):
        self.report()
        User.objects.create_superuser("boss", "boss@example.com", "pw")
        self.client.login(username="boss", password="pw")
        page = self.client.get(reverse("admin:trips_report_changelist"))
        self.assertContains(page, "Alice in Rome")


class BlockTests(Setup):
    def block(self, other=None):
        return self.client.post(reverse("trips:block", args=[(other or self.alice).pk]))

    def test_a_blocked_members_trips_disappear_for_both(self):
        self.assertEqual(self.block().status_code, 302)
        for name in ("trips:trip-list-generic", "trips:trip-list", "trips:home", "trips:trip-search"):
            self.assertNotContains(self.client.get(reverse(name)), "Alice in Rome")
        self.assertEqual(self.client.get(self.trip.get_absolute_url()).status_code, 404)
        self.assertEqual(self.client.post(reverse("trips:trip-like", args=[self.trip.pk])).status_code, 404)
        for name in ("trips:api-trips", "trips:export-trips-csv", "trips:export-trips-json"):
            self.assertNotIn("Alice in Rome", self.client.get(reverse(name)).content.decode(), name)
        self.client.force_login(self.alice.user)
        self.assertNotContains(self.client.get(reverse("trips:trip-list-generic")), "Bob in Milan")
        self.assertEqual(self.client.post(self.bobs.get_absolute_url(), {"message": "hi"}).status_code, 404)

    def test_a_seat_the_blocked_member_held_opens_again(self):
        JoinRequest.objects.create(trip=self.bobs, requester=self.alice, status=JoinRequest.ACCEPTED)
        self.block()
        self.assertEqual(JoinRequest.objects.get().status, JoinRequest.DECLINED)
        self.bobs.refresh_from_db()
        self.assertEqual(self.bobs.seats_open, 3)

    def test_unblocking_brings_trips_back(self):
        self.block()
        self.assertContains(self.client.get(reverse("trips:my-profile")), reverse("trips:unblock", args=[self.alice.pk]))
        self.client.post(reverse("trips:unblock", args=[self.alice.pk]))
        self.assertFalse(Block.objects.exists())
        self.assertContains(self.client.get(reverse("trips:trip-list-generic")), "Alice in Rome")

    def test_only_members_you_have_come_across_can_be_blocked_and_not_yourself(self):
        self.assertEqual(self.block(make_traveler("carol")).status_code, 404)
        self.assertEqual(self.block(self.bob).status_code, 404)
        self.assertEqual(self.client.get(reverse("trips:block", args=[self.alice.pk])).status_code, 405)

    def test_the_privacy_page_says_reports_and_blocks_are_stored(self):
        self.assertContains(self.client.get(reverse("trips:privacy")), "reports and blocks")


class BlockWordingTests(Setup):
    def test_blocking_takes_a_second_tap_and_says_what_it_ends(self):
        page = self.client.get(self.trip.get_absolute_url() + "?tab=people").content.decode()
        self.assertIn('<details class="block-confirm">', page)
        self.assertIn("ends any request or shared trip between you", " ".join(page.split()))

    def test_a_name_ending_in_a_full_stop_is_not_doubled(self):
        self.alice.display_name = "Alice R."
        self.alice.save()
        page = self.client.post(reverse("trips:block", args=[self.alice.pk]), follow=True)
        self.assertContains(page, "Alice R. is blocked")
        self.assertNotContains(page, "Alice R..")
