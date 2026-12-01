from datetime import date

from django.test import TestCase
from django.urls import reverse

from trips.factories import make_destination, make_traveler, make_trip
from trips.models import ItineraryItem


class DayRowTests(TestCase):
    def setUp(self):
        self.owner = make_traveler("rowowner")
        self.trip = make_trip(self.owner, make_destination("Rome"), start=date(2030, 5, 1))
        self.item = ItineraryItem.objects.create(stop=self.trip.stops.get(), category="activity",
                                                 title="Visit the Roman Forum", day_number=1)
        self.client.force_login(self.owner.user)

    def page(self):
        return self.client.get(reverse("trips:trip-detail", args=[self.trip.pk])).content.decode()

    def test_each_item_is_one_row_that_opens_to_the_edit_form(self):
        html = self.page()
        row = html[html.index(f'id="item-{self.item.pk}"'):]
        summary = row[row.index("<summary"):row.index("</summary>")]
        self.assertIn("Roman Forum", summary)
        self.assertNotIn(">Edit<", row[:row.index("day-actions")])
        self.assertLess(row.index("</summary>"), row.index(reverse("trips:item-edit", args=[self.trip.pk, self.item.pk])))
