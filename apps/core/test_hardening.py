from io import BytesIO

from django.contrib.auth.models import Group
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase
from PIL import Image

from apps.catalogue.images import to_webp


class HardeningTests(TestCase):
    def test_pincode_api_is_rate_limited(self):
        cache.clear()
        codes = [self.client.get("/api/pincode/201001/").status_code for _ in range(31)]
        self.assertEqual(codes[-1], 429)
        cache.clear()

    def test_upload_becomes_small_webp(self):
        raw = BytesIO()
        Image.new("RGB", (3000, 2000)).save(raw, "JPEG")
        result = to_webp(SimpleUploadedFile("a.jpg", raw.getvalue()))
        self.assertTrue(result.name.endswith(".webp"))
        self.assertEqual(Image.open(result).size, (1600, 1067))

    def test_order_staff_cannot_edit_products(self):
        call_command("setup_roles", verbosity=0)
        names = set(Group.objects.get(name="Order staff").permissions.values_list("codename", flat=True))
        self.assertEqual(names, {"view_order", "change_order"})
