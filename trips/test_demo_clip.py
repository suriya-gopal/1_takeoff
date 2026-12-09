"""The product clip on the visitor home page (for the showcase booth and the QR code)."""

from django.contrib.staticfiles import finders
from django.test import TestCase
from django.urls import reverse

from .factories import make_destination, make_traveler


class DemoClipTests(TestCase):
    def test_a_visitor_gets_a_silent_looping_clip_that_demo_js_starts(self):
        page = self.client.get(reverse("trips:home")).content.decode()
        tag = page[page.index("<video"):page.index("</video>")]
        for word in ("muted", "loop", "playsinline", 'preload="none"', "demo-poster", "demo.mp4", "demo-phone.mp4"):
            self.assertIn(word, tag)
        # Not "autoplay": that would download the clip on phones before anyone asks to watch it.
        self.assertNotIn("autoplay", tag)
        self.assertIn("trips/js/demo", page)

    def test_the_clip_comes_before_sign_up_and_has_a_button_for_small_screens(self):
        page = self.client.get(reverse("trips:home")).content.decode()
        self.assertLess(page.index("<video"), page.index('class="card landing"'))
        self.assertIn("Watch the demo", page)
        self.assertIn('<dialog class="demo-box"', page)

    def test_a_visitor_sees_nothing_else_until_logging_in(self):
        make_destination("Lisbon", "Portugal")
        page = self.client.get(reverse("trips:home"))
        for hidden in ("Recommended for you", "Lisbon", "travelers have posted"):
            self.assertNotContains(page, hidden)
        for shown in ("Plan together. Travel together.", reverse("trips:login"), reverse("trips:signup")):
            self.assertContains(page, shown)

    def test_the_logo_and_name_are_in_the_corner(self):
        page = self.client.get(reverse("trips:home")).content.decode()
        brand = page[page.index('class="landing-brand"'):]
        self.assertIn("logo-mark", brand[:brand.index("</a>")])
        self.assertIn("TakeOff", brand[:brand.index("</a>")])

    def test_a_visitor_can_log_in_right_beside_the_clip(self):
        make_traveler("alice")
        page = self.client.get(reverse("trips:home")).content.decode()
        section = page[page.index('class="card landing"'):]
        for word in (f'action="{reverse("trips:login")}"', 'name="username"', 'name="password"', "csrfmiddlewaretoken",
                     "Continue with Google", reverse("trips:signup")):
            self.assertIn(word, section)
        self.assertNotIn("autofocus", section)  # would scroll a phone past the headline

    def test_a_member_does_not_see_it(self):
        self.client.force_login(make_traveler("alice").user)
        page = self.client.get(reverse("trips:home"))
        self.assertNotContains(page, "<video")
        self.assertNotContains(page, "Watch the demo")

    def test_the_files_exist(self):
        for name in ("trips/video/demo.mp4", "trips/video/demo-phone.mp4", "trips/video/demo-poster.jpg", "trips/js/demo.js"):
            self.assertIsNotNone(finders.find(name), name)
