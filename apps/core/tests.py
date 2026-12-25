from django.test import TestCase
from django.urls import reverse


class SecurityHeaderTests(TestCase):
    def test_payment_popups_are_allowed_to_talk_back(self):
        r = self.client.get(reverse("home"))
        self.assertEqual(r["Cross-Origin-Opener-Policy"], "same-origin-allow-popups")


class ThemeTests(TestCase):
    def test_pages_declare_a_light_only_color_scheme(self):
        r = self.client.get(reverse("home"))
        self.assertContains(r, 'name="color-scheme" content="light only"')