from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.orders.models import Order

from .models import CustomerProfile

User = get_user_model()


def make_order(user, number):
    return Order.objects.create(
        order_number=number, user=user, status="CONFIRMED", payment_method="cod",
        shipping_address={"name": "A"}, subtotal=500, grand_total=500)


class AccountPageTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="a@a.com", password="pass12345")
        self.client.force_login(self.user)

    def test_login_required(self):
        self.client.logout()
        r = self.client.get(reverse("account"))
        self.assertEqual(r.status_code, 302)
        self.assertIn("/accounts/login/", r.url)

    def test_page_works_for_a_user_without_a_profile(self):
        self.assertFalse(CustomerProfile.objects.filter(user=self.user).exists())
        self.assertEqual(self.client.get(reverse("account")).status_code, 200)

    def test_shows_only_my_recent_orders(self):
        other = User.objects.create_user(email="b@b.com", password="pass12345")
        make_order(self.user, "LB-MINE-1")
        make_order(other, "LB-THEIRS-1")
        r = self.client.get(reverse("account"))
        self.assertContains(r, "LB-MINE-1")
        self.assertNotContains(r, "LB-THEIRS-1")

    def test_navbar_has_account_links_when_logged_in(self):
        r = self.client.get(reverse("home"))
        self.assertContains(r, reverse("account"))
        self.assertContains(r, reverse("order_list"))

    def test_navbar_has_login_when_logged_out(self):
        self.client.logout()
        r = self.client.get(reverse("home"))
        self.assertContains(r, reverse("login"))
        self.assertNotContains(r, "My Orders")


class ProfileTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="a@a.com", password="pass12345")
        self.client.force_login(self.user)

    def test_profile_login_required(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse("profile")).status_code, 302)

    def test_update_name(self):
        r = self.client.post(reverse("profile"), {"full_name": "Aditya Kumar"})
        self.assertRedirects(r, reverse("account"))
        self.assertEqual(CustomerProfile.objects.get(user=self.user).full_name, "Aditya Kumar")

    def test_cannot_change_email_or_role_here(self):
        self.client.post(reverse("profile"), {
            "full_name": "X", "email": "hacker@x.com", "role": "admin"})
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "a@a.com")
        self.assertEqual(self.user.role, "customer")


class PasswordChangeTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="a@a.com", password="pass12345")
        self.client.force_login(self.user)

    def test_login_required(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse("password_change")).status_code, 302)

    def test_change_password_and_stay_logged_in(self):
        r = self.client.post(reverse("password_change"), {
            "old_password": "pass12345",
            "new_password1": "NewStrong#Pass982",
            "new_password2": "NewStrong#Pass982"})
        self.assertRedirects(r, reverse("account"))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("NewStrong#Pass982"))
        self.assertEqual(self.client.get(reverse("account")).status_code, 200)   # still logged in

    def test_wrong_old_password_is_rejected(self):
        r = self.client.post(reverse("password_change"), {
            "old_password": "wrong",
            "new_password1": "NewStrong#Pass982",
            "new_password2": "NewStrong#Pass982"})
        self.assertEqual(r.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("pass12345"))