"""Remove the text of saved "Ask" questions after 90 days. The usage figures (timing, status, cost) stay."""

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from trips.models import AIRequest

KEEP_DAYS = 90


class Command(BaseCommand):
    help = "Delete the text of saved questions older than 90 days. Run once a day."

    def handle(self, *args, **options):
        cutoff = timezone.now() - timedelta(days=KEEP_DAYS)
        count = AIRequest.objects.filter(created_at__lt=cutoff).exclude(query_text="").update(query_text="", flag_reason="")
        self.stdout.write(f"Removed the text of {count} saved question(s) older than {KEEP_DAYS} days.")
