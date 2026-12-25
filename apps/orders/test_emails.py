from types import SimpleNamespace

from django.core import mail
from django.core.management import call_command
from django.test import TestCase

from apps.catalogue.models import Category, Product

from .emails import send_confirmation


class LaunchTests(TestCase):
    def test_confirmation_goes_to_customer(self):
        send_confirmation(SimpleNamespace(order_number="LB-1", grand_total=500,
                                          get_payment_method_display=lambda: "Cash on Delivery",
                                          user=SimpleNamespace(email="a@example.com")))
        self.assertEqual(mail.outbox[0].to, ["a@example.com"])

    def test_build_seed_adds_no_sample_products(self):
        call_command("seed_shop", categories_only=True, verbosity=0)
        self.assertEqual(Product.objects.count(), 0)
        self.assertEqual(Category.objects.count(), 8)
