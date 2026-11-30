"""On phones the header is one row: logo, page name, profile. Home greets by first name there."""
from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse


class PhoneHeaderTests(TestCase):
    def test_home_has_a_short_greeting_for_phones_and_the_long_one_for_wider_screens(self):
        self.client.force_login(User.objects.create_user("asha", first_name="Asha"))
        page = self.client.get(reverse("trips:home"))
        self.assertContains(page, '<span class="phone-title">Hi, Asha</span>')
        self.assertContains(page, '<span class="wide-title">Where to next, Asha?</span>')
