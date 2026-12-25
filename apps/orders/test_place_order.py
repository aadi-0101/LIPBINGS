import uuid
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase

from apps.addresses.models import Address, Pincode
from apps.cart.models import Cart, CartItem
from apps.catalogue.models import Category, Product, ProductVariant
from apps.inventory.models import Stock, Warehouse

from .models import Order
from .services import OrderError, place_order

User = get_user_model()


class PlaceOrderBase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="a@a.com", password="pass12345")
        self.pin = Pincode.objects.create(code="282001", city="Agra", state="UP",
                                          cod_available=True)
        self.address = Address.objects.create(
            user=self.user, full_name="A", phone="9876543210", line1="12 Main Road",
            city="Agra", state="UP", pincode="282001")

        self.cat = Category.objects.create(name="Mugs", slug="mugs")
        self.wh = Warehouse.objects.create(name="Main", pincode="282001")
        self.variant = self.make_variant("Mug", "mug", "M-1", price=400, stock=5)

        self.cart = Cart.objects.create(user=self.user)
        self.item = CartItem.objects.create(cart=self.cart, variant=self.variant, quantity=2)

    def make_variant(self, name, slug, sku, price=400, stock=5):
        product = Product.objects.create(name=name, slug=slug, category=self.cat, is_active=True)
        variant = ProductVariant.objects.create(
            product=product, sku=sku, mrp=price + 100, selling_price=price, is_default=True)
        Stock.objects.create(variant=variant, warehouse=self.wh, quantity_on_hand=stock)
        return variant

    def place(self, method="cod", key=None):
        return place_order(self.user, self.cart, self.address, method, key or uuid.uuid4())

    def reserved(self, variant=None):
        stock = Stock.objects.get(variant=variant or self.variant)
        return stock.quantity_reserved


class PlaceOrderTests(PlaceOrderBase):
    def test_cod_order_is_confirmed_and_stock_reserved(self):
        o = self.place("cod")
        self.assertEqual(o.status, "CONFIRMED")
        self.assertEqual(o.subtotal, Decimal("800"))
        self.assertEqual(o.shipping_fee, Decimal("79"))       # 800 is below the free-delivery limit
        self.assertEqual(o.cod_fee, Decimal("40"))
        self.assertEqual(o.grand_total, Decimal("919"))
        self.assertIsNone(o.reserved_until)
        self.assertEqual(self.reserved(), 2)
        self.assertEqual(self.cart.items.count(), 0)

    def test_online_order_waits_for_payment(self):
        o = self.place("online")
        self.assertEqual(o.status, "PENDING_PAYMENT")
        self.assertEqual(o.payment_status, "pending")
        self.assertIsNotNone(o.reserved_until)
        self.assertEqual(o.cod_fee, Decimal("0"))
        self.assertEqual(o.grand_total, Decimal("879"))

    def test_free_delivery_above_the_limit(self):
        self.item.quantity = 3                                 # 1200
        self.item.save()
        o = self.place("online")
        self.assertEqual(o.shipping_fee, Decimal("0"))
        self.assertEqual(o.grand_total, Decimal("1200"))

    def test_order_number_and_history(self):
        o = self.place()
        self.assertRegex(o.order_number, r"^LB-\d{4}-\d{6}$")
        self.assertEqual(o.history.count(), 1)
        self.assertEqual(o.history.get().to_status, "CONFIRMED")

    def test_item_snapshot_survives_a_price_change(self):
        o = self.place()
        ProductVariant.objects.filter(pk=self.variant.pk).update(selling_price=100)
        item = o.items.get()
        self.assertEqual(item.unit_price, Decimal("400"))
        self.assertEqual(item.line_total, Decimal("800"))
        self.assertEqual(item.product_name, "Mug")

    def test_address_snapshot_survives_an_address_change(self):
        o = self.place()
        Address.objects.filter(pk=self.address.pk).update(line1="Somewhere else")
        self.assertEqual(o.shipping_address["line1"], "12 Main Road")

    def test_same_key_gives_the_same_order(self):
        key = uuid.uuid4()
        first = self.place(key=key)
        second = self.place(key=key)
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(self.reserved(), 2)                   # stock was held only once

    def test_someone_elses_key_is_rejected(self):
        key = uuid.uuid4()
        self.place(key=key)
        other = User.objects.create_user(email="b@b.com", password="pass12345")
        with self.assertRaises(OrderError):
            place_order(other, Cart.objects.create(user=other), self.address, "cod", key)

    def test_saved_for_later_items_are_not_ordered(self):
        later = self.make_variant("Bowl", "bowl", "B-1")
        CartItem.objects.create(cart=self.cart, variant=later, quantity=1, saved_for_later=True)
        o = self.place()
        self.assertEqual(o.items.count(), 1)
        self.assertEqual(self.cart.items.count(), 1)           # the saved item is still there


class PlaceOrderRejectionTests(PlaceOrderBase):
    def test_out_of_stock_rolls_back_everything(self):
        self.item.quantity = 9                                 # only 5 in stock
        self.item.save()
        with self.assertRaises(OrderError):
            self.place()
        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(self.reserved(), 0)
        self.assertEqual(self.cart.items.count(), 1)           # cart is untouched

    def test_failure_on_a_later_item_releases_earlier_reservations(self):
        second = self.make_variant("Bowl", "bowl", "B-1", stock=1)
        CartItem.objects.create(cart=self.cart, variant=second, quantity=3)   # not enough
        with self.assertRaises(OrderError):
            self.place()
        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(self.reserved(self.variant), 0)       # the first item was rolled back too
        self.assertEqual(self.reserved(second), 0)

    def test_unserviceable_pincode_is_blocked(self):
        self.pin.is_serviceable = False
        self.pin.save()
        with self.assertRaises(OrderError):
            self.place()
        self.assertEqual(Order.objects.count(), 0)

    def test_cod_blocked_when_pincode_has_no_cod(self):
        self.pin.cod_available = False
        self.pin.save()
        with self.assertRaises(OrderError):
            self.place("cod")
        self.place("online")                                   # online still works

    def test_cod_limit(self):
        ProductVariant.objects.filter(pk=self.variant.pk).update(mrp=3000, selling_price=3000)
        with self.assertRaises(OrderError):
            self.place("cod")                                  # 6000 is above 5000
        self.place("online")

    def test_cannot_use_someone_elses_address(self):
        other = User.objects.create_user(email="b@b.com", password="pass12345")
        theirs = Address.objects.create(user=other, full_name="B", phone="9876543210",
                                        line1="y", city="Agra", state="UP", pincode="282001")
        with self.assertRaises(OrderError):
            place_order(self.user, self.cart, theirs, "cod", uuid.uuid4())

    def test_cannot_use_someone_elses_cart(self):
        other = User.objects.create_user(email="b@b.com", password="pass12345")
        theirs = Cart.objects.create(user=other)
        CartItem.objects.create(cart=theirs, variant=self.variant, quantity=1)
        with self.assertRaises(OrderError):
            place_order(self.user, theirs, self.address, "cod", uuid.uuid4())

    def test_empty_cart_is_rejected(self):
        self.cart.items.all().delete()
        with self.assertRaises(OrderError):
            self.place()

    def test_unavailable_product_is_rejected(self):
        Product.objects.filter(pk=self.variant.product_id).update(is_active=False)
        with self.assertRaises(OrderError):
            self.place()

    def test_invalid_payment_method(self):
        with self.assertRaises(OrderError):
            self.place("bitcoin")
        self.assertEqual(Order.objects.count(), 0)