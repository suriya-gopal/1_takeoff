from django.db import migrations, models


class Migration(migrations.Migration):
    """Adds a note to each itinerary item and a flag for items the day-by-day draft created."""

    dependencies = [
        ("trips", "0005_ai_request_cascade_with_account"),
    ]

    operations = [
        migrations.AddField(
            model_name="itineraryitem",
            name="notes",
            field=models.CharField(blank=True, default="", max_length=200),
        ),
        migrations.AddField(
            model_name="itineraryitem",
            name="ai_planned",
            field=models.BooleanField(default=False),
        ),
    ]
