"""Ticks used to be given for typing any .edu address. Keep only those Google has confirmed."""

from django.db import migrations


def recheck(apps, schema_editor):
    Traveler = apps.get_model("trips", "Traveler")
    SocialAccount = apps.get_model("socialaccount", "SocialAccount")
    confirmed = set()
    for account in SocialAccount.objects.filter(provider="google"):
        data = account.extra_data or {}
        # Written out here, not imported from the model, so later model changes cannot alter this migration.
        if data.get("email_verified") and data.get("email", "").lower().endswith(".edu"):
            confirmed.add(account.user_id)
    Traveler.objects.filter(is_domain_verified=True).exclude(user_id__in=confirmed).update(is_domain_verified=False)


class Migration(migrations.Migration):
    dependencies = [("trips", "0007_trip_origin_moods_and_likes"), ("socialaccount", "__first__")]
    operations = [migrations.RunPython(recheck, migrations.RunPython.noop)]
