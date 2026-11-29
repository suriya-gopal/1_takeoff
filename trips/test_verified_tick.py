"""The verified tick is earned only when Google has confirmed a .edu address."""

from importlib import import_module

from allauth.socialaccount.models import SocialAccount
from django.apps import apps
from django.contrib.auth.models import User
from django.contrib.auth.signals import user_logged_in
from django.test import RequestFactory, TestCase

from .factories import make_traveler
from .models import Traveler


def google(user, email, verified=True):
    return SocialAccount.objects.create(user=user, provider="google", uid=f"uid-{user.pk}",
                                        extra_data={"email": email, "email_verified": verified})


def log_in(user):
    user_logged_in.send(sender=User, request=RequestFactory().get("/"), user=user)
    return Traveler.objects.get(user=user)


class TickTests(TestCase):
    def user(self, email="sam@illinois.edu"):
        return User.objects.create_user("sam", email, "pw")

    def test_typing_a_edu_address_is_not_enough(self):
        self.assertFalse(log_in(self.user()).is_domain_verified)

    def test_google_confirmed_edu_address_earns_it(self):
        user = self.user()
        google(user, "Sam@Illinois.EDU")
        self.assertTrue(log_in(user).is_domain_verified)

    def test_unconfirmed_or_non_edu_google_address_does_not(self):
        user = self.user()
        account = google(user, "sam@illinois.edu", verified=False)
        self.assertFalse(log_in(user).is_domain_verified)
        account.extra_data = {"email": "sam@gmail.com", "email_verified": True}
        account.save()
        self.assertFalse(log_in(user).is_domain_verified)

    def test_an_existing_profile_gains_it_at_the_next_google_login(self):
        user = self.user()
        self.assertFalse(log_in(user).is_domain_verified)
        google(user, "sam@illinois.edu")
        self.assertTrue(log_in(user).is_domain_verified)

    def test_a_tick_set_by_an_admin_is_not_removed_by_logging_in(self):
        traveler = make_traveler("alice", verified=True)
        self.assertTrue(log_in(traveler.user).is_domain_verified)


class OldTicksTests(TestCase):
    """The data migration removes ticks that were handed out without proof."""

    def test_only_google_confirmed_ticks_survive(self):
        typed, proven = make_traveler("typed"), make_traveler("proven")
        google(proven.user, "proven@illinois.edu")
        import_module("trips.migrations.0008_recheck_verified_ticks").recheck(apps, None)
        typed.refresh_from_db()
        proven.refresh_from_db()
        self.assertEqual((typed.is_domain_verified, proven.is_domain_verified), (False, True))
