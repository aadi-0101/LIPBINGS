from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.conf import settings

from apps.catalogue.models import Category, ProductVariant


@override_settings(MEDIA_ROOT="/tmp/test-media")
class OwnerPanelTests(TestCase):
    def setUp(self):
        self.owner = get_user_model().objects.create_superuser("owner@example.com", "pass-12345!")

    def test_owner_login_lands_on_panel(self):
        response = self.client.post("/accounts/login/", {"username": "owner@example.com", "password": "pass-12345!"}, follow=True)
        self.assertEqual(response.request["PATH_INFO"], "/dashboard/")

    def test_customer_cannot_open_panel(self):
        self.client.force_login(get_user_model().objects.create_user("c@example.com", "pass-12345!"))
        self.assertEqual(self.client.get("/dashboard/").status_code, 302)

    def test_add_then_edit_product(self):
        self.client.force_login(self.owner)
        category = Category.objects.create(name="Mugs", slug="mugs")
        with open(settings.BASE_DIR / "static/img/mugs-cups.webp", "rb") as f:
            photo = SimpleUploadedFile("m.webp", f.read(), "image/webp")
        self.client.post("/dashboard/", {"name": "Mug", "category": category.pk, "mrp": 500, "price": 400, "stock": 5, "photo": photo})
        variant = ProductVariant.objects.get()
        self.client.post(f"/dashboard/variant/{variant.pk}/", {"mrp": 500, "price": 300, "stock": 9, "active": "on"})
        variant.refresh_from_db()
        self.assertEqual((variant.selling_price, variant.stocks.get().quantity_on_hand), (300, 9))
        self.assertContains(self.client.get("/dashboard/"), "Mug")

    def test_health_on_empty_shop(self):
        self.client.force_login(self.owner)
        response = self.client.get("/dashboard/")
        self.assertContains(response, "No sales in 30 days")
