from datetime import timedelta

from django.core.management import call_command
from django.utils import timezone

from apps.cart.models import CartItem
from apps.inventory.models import Stock

from .expiry import expire_pending_orders
from .models import Order
from .test_place_order import PlaceOrderBase


class ExpiryTests(PlaceOrderBase):
    def setUp(self):
        super().setUp()
        self.order = self.place("online")

    def make_old(self):
        Order.objects.filter(pk=self.order.pk).update(
            reserved_until=timezone.now() - timedelta(minutes=1))

    def test_order_still_inside_its_time_is_untouched(self):
        self.assertEqual(expire_pending_orders(), 0)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, "PENDING_PAYMENT")
        self.assertEqual(self.reserved(), 2)

    def test_expired_order_fails_and_stock_is_released(self):
        self.make_old()
        self.assertEqual(expire_pending_orders(), 1)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, "PAYMENT_FAILED")
        self.assertEqual(self.reserved(), 0)
        self.assertEqual(self.order.history.last().to_status, "PAYMENT_FAILED")

    def test_items_go_back_to_the_cart(self):
        self.make_old()
        expire_pending_orders()
        self.assertEqual(self.cart.items.get().quantity, 2)

    def test_running_twice_releases_stock_only_once(self):
        self.make_old()
        expire_pending_orders()
        self.assertEqual(expire_pending_orders(), 0)
        self.assertEqual(self.reserved(), 0)

    def test_cod_orders_are_never_expired(self):
        CartItem.objects.create(cart=self.cart, variant=self.variant, quantity=1)
        cod = self.place("cod")
        self.make_old()
        expire_pending_orders()
        cod.refresh_from_db()
        self.assertEqual(cod.status, "CONFIRMED")

    def test_management_command_runs(self):
        self.make_old()
        call_command("expire_orders")
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, "PAYMENT_FAILED")