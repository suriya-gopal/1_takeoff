"""Trip page tabs, editing itinerary items, calendar export, Maps and booking links, redo a day."""

import json
from datetime import date, time
from unittest import mock

from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from . import itinerary
from .factories import make_destination, make_traveler, make_trip
from .models import ItineraryItem, JoinRequest, Trip

MODEL = "trips.ai.model.generate_text"


def make_item(trip, day=1, title="Uffizi", at=time(9, 0), **fields):
    return ItineraryItem.objects.create(
        stop=trip.stops.first(), category=fields.pop("category", ItineraryItem.ACTIVITY),
        title=title, day_number=day, start_time=at, **fields,
    )


class ItineraryBase(TestCase):
    def setUp(self):
        cache.clear()
        self.owner = make_traveler("alice")
        self.trip = make_trip(self.owner, make_destination("Rome", daily_cost="100.00"), nights=3,
                              start=date(2026, 5, 1), status=Trip.PLANNED, seats_open=2)
        self.item = make_item(self.trip)
        self.edit_url = reverse("trips:item-edit", args=[self.trip.pk, self.item.pk])
        self.remove_url = reverse("trips:item-remove", args=[self.trip.pk, self.item.pk])
        self.client.force_login(self.owner.user)

    def make_co_owner(self, name="carol"):
        carol = make_traveler(name)
        JoinRequest.objects.create(trip=self.trip, requester=carol, status=JoinRequest.ACCEPTED)
        return carol


class TabTests(ItineraryBase):
    def page(self, tab=None):
        return self.client.get(self.trip.get_absolute_url() + (f"?tab={tab}" if tab else ""))

    def test_tab_strip_lists_all_seven_tabs(self):
        html = self.page().content.decode()
        for label in ("Overview", "Days", "Places", "Packing", "Budget", "Ask", "People"):
            self.assertIn(f">{label}</a>", html)

    def test_default_tab_is_overview_and_tab_param_picks_another(self):
        self.assertEqual(self.page().context["tab"], "overview")
        self.assertEqual(self.page("days").context["tab"], "days")
        self.assertEqual(self.page("nonsense").context["tab"], "overview")

    def test_each_day_is_collapsible_and_has_a_part_of_day_label(self):
        html = self.page("days").content.decode()
        self.assertIn("<details", html)
        self.assertIn("Morning", html)

    def test_existing_pages_are_still_linked(self):
        html = self.page("days").content.decode()
        for name in ("day-plan", "place-suggestions", "packing-list", "ask-trip", "trip-budget"):
            self.assertIn(reverse(f"trips:{name}", args=[self.trip.pk]), self.page("overview").content.decode() + html + self.page("packing").content.decode()
                          + self.page("places").content.decode() + self.page("ask").content.decode()
                          + self.page("budget").content.decode())

    def test_untimed_item_still_gets_a_label(self):
        make_item(self.trip, day=1, title="Walk the old town", at=None)
        self.assertEqual(itinerary.slot_label(None), "Any time")
        self.assertContains(self.page("days"), "Any time")

    def test_slot_labels_from_time(self):
        self.assertEqual(itinerary.slot_label(time(9, 0)), "Morning")
        self.assertEqual(itinerary.slot_label(time(14, 0)), "Afternoon")
        self.assertEqual(itinerary.slot_label(time(19, 0)), "Evening")

    def test_edit_controls_only_for_planners(self):
        self.assertContains(self.page("days"), self.edit_url)
        self.client.force_login(make_traveler("bob").user)
        self.trip.visibility = Trip.PUBLIC
        self.trip.save()
        self.assertNotContains(self.page("days"), self.edit_url)

    def test_ai_forms_show_a_waiting_state(self):
        html = self.page("ask").content.decode() + self.page("packing").content.decode()
        self.assertIn("data-wait", html)
        self.assertIn("This can take a few seconds", html)

    def test_budget_tab_shows_planned_total(self):
        self.item.estimated_cost_usd = 28
        self.item.save()
        self.assertContains(self.page("budget"), "$28")


class EditItemTests(ItineraryBase):
    def test_change_booking_status(self):
        r = self.client.post(self.edit_url, {"booking_status": "booked", "day_number": 1, "start_time": "09:00"})
        self.assertEqual(r.status_code, 302)
        self.item.refresh_from_db()
        self.assertEqual(self.item.booking_status, "booked")

    def test_move_to_another_day_and_time_and_add_notes(self):
        self.client.post(self.edit_url, {"booking_status": "partial", "day_number": 3, "start_time": "17:30",
                                         "notes": "Book the early slot"})
        self.item.refresh_from_db()
        self.assertEqual((self.item.day_number, self.item.start_time, self.item.notes), (3, time(17, 30), "Book the early slot"))

    def test_blank_time_clears_it(self):
        self.client.post(self.edit_url, {"booking_status": "not_booked", "day_number": 1, "start_time": ""})
        self.item.refresh_from_db()
        self.assertIsNone(self.item.start_time)

    def test_day_outside_the_trip_is_refused(self):
        self.client.post(self.edit_url, {"booking_status": "booked", "day_number": 9, "start_time": ""})
        self.item.refresh_from_db()
        self.assertEqual((self.item.day_number, self.item.booking_status), (1, "not_booked"))

    def test_unknown_status_is_refused(self):
        self.client.post(self.edit_url, {"booking_status": "paid", "day_number": 1})
        self.item.refresh_from_db()
        self.assertEqual(self.item.booking_status, "not_booked")

    def test_moving_onto_a_same_named_item_is_refused_not_a_crash(self):
        make_item(self.trip, day=2, title="Uffizi", at=time(10, 0))
        r = self.client.post(self.edit_url, {"booking_status": "not_booked", "day_number": 2})
        self.assertEqual(r.status_code, 302)
        self.item.refresh_from_db()
        self.assertEqual(self.item.day_number, 1)

    def test_remove_item(self):
        r = self.client.post(self.remove_url)
        self.assertEqual(r.status_code, 302)
        self.assertFalse(ItineraryItem.objects.filter(pk=self.item.pk).exists())

    def test_get_is_not_allowed(self):
        self.assertEqual(self.client.get(self.edit_url).status_code, 405)
        self.assertEqual(self.client.get(self.remove_url).status_code, 405)

    def test_co_owner_can_edit(self):
        self.client.force_login(self.make_co_owner().user)
        self.client.post(self.edit_url, {"booking_status": "booked", "day_number": 1})
        self.item.refresh_from_db()
        self.assertEqual(self.item.booking_status, "booked")

    def test_stranger_cannot_edit_or_remove(self):
        self.client.force_login(make_traveler("bob").user)
        self.assertEqual(self.client.post(self.edit_url, {"booking_status": "booked", "day_number": 1}).status_code, 404)
        self.assertEqual(self.client.post(self.remove_url).status_code, 404)
        self.assertTrue(ItineraryItem.objects.filter(pk=self.item.pk).exists())

    def test_pending_requester_cannot_edit(self):
        bob = make_traveler("bob")
        JoinRequest.objects.create(trip=self.trip, requester=bob)
        self.client.force_login(bob.user)
        self.assertEqual(self.client.post(self.remove_url).status_code, 404)

    def test_anonymous_is_sent_to_login(self):
        self.client.logout()
        self.assertEqual(self.client.post(self.remove_url).status_code, 302)
        self.assertTrue(ItineraryItem.objects.filter(pk=self.item.pk).exists())

    def test_item_of_another_trip_is_not_reachable_through_this_trip(self):
        other = make_trip(self.owner, make_destination("Paris", "France"), title="Paris", nights=2)
        stray = make_item(other, title="Louvre")
        url = reverse("trips:item-remove", args=[self.trip.pk, stray.pk])
        self.assertEqual(self.client.post(url).status_code, 404)

    def test_csrf_is_enforced(self):
        from django.test import Client
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.owner.user)
        self.assertEqual(strict.post(self.remove_url).status_code, 403)


class TripStatusTests(ItineraryBase):
    def test_mark_completed(self):
        self.client.post(reverse("trips:trip-complete", args=[self.trip.pk]))
        self.trip.refresh_from_db()
        self.assertEqual(self.trip.status, Trip.COMPLETED)

    def test_stranger_cannot_mark_completed(self):
        self.client.force_login(make_traveler("bob").user)
        self.assertEqual(self.client.post(reverse("trips:trip-complete", args=[self.trip.pk])).status_code, 404)
        self.trip.refresh_from_db()
        self.assertEqual(self.trip.status, Trip.PLANNED)

    def test_co_owner_leaves_and_frees_the_seat(self):
        carol = self.make_co_owner()
        self.trip.seats_open = 1
        self.trip.save()
        self.client.force_login(carol.user)
        r = self.client.post(reverse("trips:trip-leave", args=[self.trip.pk]))
        self.assertEqual(r.status_code, 302)
        self.trip.refresh_from_db()
        self.assertEqual(self.trip.seats_open, 2)
        self.assertFalse(self.trip.can_plan(carol))

    def test_owner_cannot_leave_own_trip(self):
        self.assertEqual(self.client.post(reverse("trips:trip-leave", args=[self.trip.pk])).status_code, 404)

    def test_stranger_cannot_leave(self):
        self.client.force_login(make_traveler("bob").user)
        self.assertEqual(self.client.post(reverse("trips:trip-leave", args=[self.trip.pk])).status_code, 404)


class LinksAndExportTests(ItineraryBase):
    def test_flight_gets_a_google_flights_link_for_the_city_and_date(self):
        flight = make_item(self.trip, day=1, title="Flight", category=ItineraryItem.TRANSPORT)
        label, url = itinerary.book_link(self.trip, flight)
        self.assertTrue(url.startswith("https://www.google.com/travel/flights"))
        self.assertIn("Rome", url)
        self.assertIn("2026-05-01", url)

    def test_hotel_gets_a_booking_search_with_dates(self):
        hotel = make_item(self.trip, day=2, title="Hotel", category=ItineraryItem.HOTEL)
        label, url = itinerary.book_link(self.trip, hotel)
        self.assertTrue(url.startswith("https://www.booking.com/searchresults.html"))
        self.assertIn("checkin=2026-05-02", url)
        self.assertIn("checkout=2026-05-03", url)

    def test_activity_has_no_book_link(self):
        self.assertIsNone(itinerary.book_link(self.trip, self.item))

    def test_maps_link_uses_at_most_three_stops(self):
        items = [make_item(self.trip, day=2, title=f"Place {i}", at=time(8 + i, 0)) for i in range(5)]
        url = itinerary.maps_url(items)
        self.assertTrue(url.startswith("https://www.google.com/maps/dir/"))
        self.assertIn("Place+0", url)
        self.assertIn("Place+2", url)
        self.assertNotIn("Place+3", url)

    def test_maps_link_empty_for_a_day_without_items(self):
        self.assertEqual(itinerary.maps_url([]), "")

    def test_calendar_export(self):
        make_item(self.trip, day=2, title="Dinner, with; friends", at=time(19, 0))
        make_item(self.trip, day=3, title="Free day", at=None)
        r = self.client.get(reverse("trips:trip-calendar", args=[self.trip.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Content-Type"], "text/calendar; charset=utf-8")
        text = r.content.decode()
        self.assertTrue(text.startswith("BEGIN:VCALENDAR\r\n"))
        self.assertTrue(text.endswith("END:VCALENDAR\r\n"))
        self.assertEqual(text.count("BEGIN:VEVENT"), 3)
        self.assertIn("DTSTART:20260502T190000", text)
        self.assertIn("DTSTART;VALUE=DATE:20260503", text)
        self.assertIn("SUMMARY:Dinner\\, with\\; friends", text)

    def test_calendar_export_needs_access_to_the_trip(self):
        self.client.force_login(make_traveler("bob").user)
        self.assertEqual(self.client.get(reverse("trips:trip-calendar", args=[self.trip.pk])).status_code, 404)
        self.client.logout()
        self.assertEqual(self.client.get(reverse("trips:trip-calendar", args=[self.trip.pk])).status_code, 302)


def one_day(city="Rome"):
    return json.dumps({"destination": city, "days": [
        {"day": 1, "morning": "New walk", "afternoon": "New museum", "evening": "New dinner"}]})


@override_settings(AI_API_KEY="", AI_API_MODEL="")
class RedoDayTests(ItineraryBase):
    def setUp(self):
        super().setUp()
        self.url = reverse("trips:day-redo", args=[self.trip.pk, 1])
        # A hand-made item at a drafted time would take that slot's place, so keep it clear of 09:00, 14:00 and 19:00.
        ItineraryItem.objects.filter(pk=self.item.pk).update(start_time=time(11, 0))

    def draft_day_one(self):
        from .ai import itinerary as ai_plan
        with mock.patch(MODEL, return_value=json.dumps({"destination": "Rome", "days": [
                {"day": i + 1, "morning": f"Old walk {i}", "afternoon": f"Old museum {i}", "evening": f"Old dinner {i}"}
                for i in range(3)]})):
            drafts = ai_plan.draft_trip(self.trip, "", False)
        ai_plan.save_drafts(drafts)

    def test_saved_ai_items_are_priced_from_the_destination_daily_cost(self):
        self.draft_day_one()
        costs = set(ItineraryItem.objects.filter(title__startswith="Old").values_list("estimated_cost_usd", flat=True))
        self.assertTrue(all(c > 0 for c in costs))
        self.assertEqual(max(costs), 25)   # 25% of a $100 day

    def test_ai_items_are_flagged_as_ai_planned(self):
        self.draft_day_one()
        self.assertTrue(ItineraryItem.objects.get(title="Old walk 0").ai_planned)
        self.assertFalse(self.item.ai_planned)

    def test_redo_replaces_only_that_days_ai_items(self):
        self.draft_day_one()
        mine = make_item(self.trip, day=1, title="My own booking", at=time(12, 0))
        with mock.patch(MODEL, return_value=one_day()):
            r = self.client.post(self.url, {"interests": "food"})
        self.assertEqual(r.status_code, 302)
        titles = set(ItineraryItem.objects.filter(day_number=1).values_list("title", flat=True))
        self.assertIn("New walk", titles)
        self.assertNotIn("Old walk 0", titles)
        self.assertIn(mine.title, titles)
        self.assertIn("Uffizi", titles)                                  # a hand-added item stays
        self.assertIn("Old walk 1", set(ItineraryItem.objects.filter(day_number=2).values_list("title", flat=True)))

    def test_failed_redo_keeps_the_old_day(self):
        self.draft_day_one()
        with mock.patch(MODEL, return_value="not json"):
            self.client.post(self.url, {})
        self.assertTrue(ItineraryItem.objects.filter(title="Old walk 0").exists())

    def test_stranger_cannot_redo(self):
        self.client.force_login(make_traveler("bob").user)
        self.assertEqual(self.client.post(self.url, {}).status_code, 404)

    def test_get_not_allowed(self):
        self.assertEqual(self.client.get(self.url).status_code, 405)
