from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from apps.catalogue.models import Category, Product, ProductVariant

from .models import Stock, StockMovement, Warehouse
from .services import OutOfStock, release, reserve, ship


class StockTests(TestCase):
    def setUp(self):
        cat = Category.objects.create(name="Mugs", slug="mugs")
        self.product = Product.objects.create(name="Mug", slug="mug", category=cat, is_active=True)
        self.variant = ProductVariant.objects.create(
            product=self.product, sku="M-1", mrp=500, selling_price=400, is_default=True)
        self.wh = Warehouse.objects.create(name="Main", pincode="282001")
        self.stock = Stock.objects.create(variant=self.variant, warehouse=self.wh, quantity_on_hand=3)

    def reload(self):
        self.stock.refresh_from_db()
        return self.stock

    def test_reserve_reduces_available(self):
        reserve(self.variant.id, 2)
        self.assertEqual(self.reload().available, 1)

    def test_cannot_oversell(self):
        reserve(self.variant.id, 3)
        with self.assertRaises(OutOfStock):
            reserve(self.variant.id, 1)

    def test_cannot_reserve_more_than_available(self):
        with self.assertRaises(OutOfStock):
            reserve(self.variant.id, 4)

    def test_release_gives_stock_back(self):
        wh = reserve(self.variant.id, 2)
        release(self.variant.id, wh, 2)
        self.assertEqual(self.reload().available, 3)

    def test_ship_reduces_on_hand_and_writes_ledger(self):
        wh = reserve(self.variant.id, 2)
        ship(self.variant.id, wh, 2, reference="LB-1")
        s = self.reload()
        self.assertEqual((s.quantity_on_hand, s.quantity_reserved), (1, 0))
        self.assertEqual(StockMovement.objects.get().change, -2)

    def test_inactive_warehouse_is_ignored(self):
        self.wh.is_active = False
        self.wh.save()
        with self.assertRaises(OutOfStock):
            reserve(self.variant.id, 1)

    def test_database_blocks_negative_stock(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Stock.objects.filter(pk=self.stock.pk).update(quantity_on_hand=-1)

    def test_database_blocks_reserved_above_on_hand(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Stock.objects.filter(pk=self.stock.pk).update(quantity_reserved=9)

    def test_available_stock_on_variant(self):
        reserve(self.variant.id, 1)
        self.assertEqual(self.variant.available_stock, 2)


class ProductPageStockTests(TestCase):
    def setUp(self):
        cat = Category.objects.create(name="Mugs", slug="mugs")
        product = Product.objects.create(name="Mug", slug="mug", category=cat, is_active=True)
        self.variant = ProductVariant.objects.create(
            product=product, sku="M-1", mrp=500, selling_price=400, is_default=True)
        self.wh = Warehouse.objects.create(name="Main", pincode="282001")
        self.url = reverse("product", args=["mug"])

    def set_stock(self, qty):
        Stock.objects.update_or_create(variant=self.variant, warehouse=self.wh,
                                       defaults={"quantity_on_hand": qty})

    def test_out_of_stock_hides_add_to_cart(self):
        r = self.client.get(self.url)
        self.assertContains(r, "Out of stock")
        self.assertNotContains(r, "Add to Cart")

    def test_in_stock_shows_add_to_cart(self):
        self.set_stock(20)
        r = self.client.get(self.url)
        self.assertContains(r, "Add to Cart")
        self.assertNotContains(r, "Only")

    def test_low_stock_message(self):
        self.set_stock(3)
        r = self.client.get(self.url)
        self.assertContains(r, "Only 3 left")
        self.assertEqual(r.context["max_qty"], 3)

    def test_quantity_limit_is_capped_at_ten(self):
        self.set_stock(50)
        self.assertEqual(self.client.get(self.url).context["max_qty"], 10)