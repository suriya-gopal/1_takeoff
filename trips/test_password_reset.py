"""Forgotten password: ask by email, follow the one-time link, set a new password."""

import re

from django.contrib.auth.models import User
from django.core import mail
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse


class PasswordResetTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user("alice", "alice@illinois.edu", "old-Passw0rd!")

    def ask(self, email="alice@illinois.edu"):
        return self.client.post(reverse("trips:password-reset"), {"email": email})

    def test_the_login_page_links_to_it(self):
        self.assertContains(self.client.get(reverse("trips:login")), reverse("trips:password-reset"))

    def test_the_emailed_link_sets_a_new_password(self):
        self.assertRedirects(self.ask(), reverse("trips:password-reset-sent"))
        self.assertEqual(len(mail.outbox), 1)
        link = re.search(r"http://testserver(/reset/\S+)", mail.outbox[0].body).group(1)
        form_url = self.client.get(link).url                 # Django swaps the token out of the address
        new = {"new_password1": "brand-new-Passw0rd!", "new_password2": "brand-new-Passw0rd!"}
        self.assertRedirects(self.client.post(form_url, new), reverse("trips:password-reset-complete"))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("brand-new-Passw0rd!"))

    def test_an_unknown_address_gets_the_same_answer_and_no_mail(self):
        self.assertRedirects(self.ask("nobody@illinois.edu"), reverse("trips:password-reset-sent"))
        self.assertEqual(mail.outbox, [])

    def test_requests_are_limited(self):
        for _ in range(5):
            self.ask()
        self.assertEqual(self.ask().status_code, 429)
        self.assertEqual(len(mail.outbox), 5)

    def test_every_page_renders(self):
        for name in ("password-reset", "password-reset-sent", "password-reset-complete"):
            self.assertContains(self.client.get(reverse("trips:" + name)), "auth-card", msg_prefix=name)
        bad = self.client.get(reverse("trips:password-reset-confirm", args=["MQ", "bad-token"]))
        self.assertContains(bad, "no longer works")
