from django.core.management.base import BaseCommand

from trips.models import Trip


class Command(BaseCommand):
    help = "Give every trip that has no photo (or a photo the guide no longer lists) one from its cover city."

    def handle(self, *args, **options):
        for trip in Trip.objects.order_by("pk"):
            trip.refresh_cover_photo()
        if options["verbosity"]:
            self.stdout.write(f"{Trip.objects.exclude(cover_photo='').count()} of {Trip.objects.count()} trips have a photo.")
