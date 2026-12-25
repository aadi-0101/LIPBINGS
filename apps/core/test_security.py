from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase


class SecurityTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def test_login_is_locked_after_repeated_failures(self):
        data = {"username": "a@example.com", "password": "wrong"}
        codes = [self.client.post("/accounts/login/", data).status_code for _ in range(11)]
        self.assertEqual((codes[9], codes[10]), (200, 429))

    def test_security_headers(self):
        response = self.client.get("/")
        self.assertIn("frame-ancestors 'none'", response["Content-Security-Policy"])
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")

    def test_passwords_use_argon2(self):
        user = get_user_model().objects.create_user("b@example.com", "pass-12345!")
        self.assertTrue(user.password.startswith("argon2"))
