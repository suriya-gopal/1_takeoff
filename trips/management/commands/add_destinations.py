"""
Add any city from trips/destinations_data.py that the database does not have yet.

Unlike seed_data.py this deletes nothing, and a city already there is left exactly as it is.

    python manage.py add_destinations
"""

from decimal import Decimal

from django.core.management.base import BaseCommand

from trips.destinations_data import DESTINATIONS
from trips.models import Destination


class Command(BaseCommand):
    help = "Add missing destinations without changing existing data."

    def handle(self, *args, **options):
        added = 0
        for name, country, iata, timezone, cost in DESTINATIONS:
            _, new = Destination.objects.get_or_create(
                name=name, country=country,
                defaults={"iata_code": iata, "timezone": timezone, "avg_daily_cost_usd": Decimal(cost)},
            )
            added += new
        self.stdout.write(f"Added {added} destinations; {Destination.objects.count()} in total.")
