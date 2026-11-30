from datetime import date
from unittest import mock

from django.test import TestCase

from trips.factories import make_destination, make_traveler, make_trip
from trips.models import ItineraryItem


class NoteTipTests(TestCase):
    def test_why_this_and_watch_out_sit_behind_one_question_mark_beside_the_name(self):
        owner = make_traveler("tipowner")
        trip = make_trip(owner, make_destination("Rome"), start=date(2030, 5, 1))
        item = ItineraryItem.objects.create(stop=trip.stops.get(), category="activity", title="Colosseum",
                                            day_number=1, ai_planned=True)
        self.client.force_login(owner.user)
        with mock.patch("trips.itinerary.pick_notes.pick_notes", return_value=("Old and famous.", "Slots sell out.")):
            html = self.client.get(trip.get_absolute_url() + "?tab=days").content.decode()
        row = html[html.index(f'id="item-{item.pk}"'):]
        summary = row[:row.index("</summary>")]
        self.assertEqual(summary.count('class="tip"'), 1)
        body = row[row.index("</summary>"):row.index('class="edit"')]
        for note in ("Old and famous.", "Slots sell out."):
            self.assertIn(note, summary)
            self.assertNotIn(note, body)
