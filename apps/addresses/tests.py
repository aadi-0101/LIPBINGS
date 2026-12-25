from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Address, Pincode

User = get_user_model()

DATA = {"full_name": "Test User", "phone": "9876543210", "line1": "12 Main Road",
        "pincode": "282001", "address_type": "home"}


class PincodeApiTests(TestCase):
    def setUp(self):
        Pincode.objects.create(code="282001", city="Agra", state="Uttar Pradesh", cod_available=True, estimated_days=3)
        Pincode.objects.create(code="799999", city="Test", state="Tripura", is_serviceable=False)

    def test_serviceable(self):
        d = self.client.get(reverse("pincode_check", args=["282001"])).json()
        self.assertTrue(d["serviceable"])
        self.assertEqual(d["city"], "Agra")

    def test_not_serviceable(self):
        d = self.client.get(reverse("pincode_check", args=["799999"])).json()
        self.assertFalse(d["serviceable"])

    def test_invalid_code(self):
        self.assertEqual(self.client.get(reverse("pincode_check", args=["abc"])).status_code, 400)


class AddressTests(TestCase):
    def setUp(self):
        Pincode.objects.create(code="282001", city="Agra", state="Uttar Pradesh")
        self.u1 = User.objects.create_user(email="a@a.com", password="pass12345")
        self.u2 = User.objects.create_user(email="b@b.com", password="pass12345")
        self.client.force_login(self.u1)

    def test_login_required(self):
        self.client.logout()
        r = self.client.get(reverse("address_list"))
        self.assertEqual(r.status_code, 302)

    def test_create_fills_city_and_first_is_default(self):
        self.client.post(reverse("address_create"), DATA)
        a = Address.objects.get(user=self.u1)
        self.assertEqual(a.city, "Agra")
        self.assertTrue(a.is_default)

    def test_unserviceable_pincode_is_rejected(self):
        r = self.client.post(reverse("address_create"), {**DATA, "pincode": "999999"})
        self.assertEqual(Address.objects.count(), 0)
        self.assertContains(r, "do not deliver")

    def test_only_one_default(self):
        self.client.post(reverse("address_create"), DATA)
        self.client.post(reverse("address_create"), {**DATA, "is_default": "on"})
        self.assertEqual(Address.objects.filter(user=self.u1, is_default=True).count(), 1)

    def test_cannot_edit_or_delete_someone_elses_address(self):
        other = Address.objects.create(user=self.u2, full_name="X", phone="9876543210",
                                       line1="a", city="Agra", state="UP", pincode="282001")
        self.assertEqual(self.client.get(reverse("address_edit", args=[other.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("address_delete", args=[other.pk])).status_code, 404)
        self.assertTrue(Address.objects.filter(pk=other.pk).exists())