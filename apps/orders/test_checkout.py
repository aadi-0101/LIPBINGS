import uuid
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.urls import reverse

from apps.addresses.models import Address
from apps.inventory.models import Stock
from django.test import override_settings
from .models import Order
from .test_place_order import PlaceOrderBase

User = get_user_model()


class CheckoutTests(PlaceOrderBase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.user)

    def choose_address(self):
        return self.client.post(reverse("checkout_address"), {"address_id": self.address.pk})

    def pay(self, method="cod", key=None):
        return self.client.post(reverse("checkout_payment"), {
            "payment_method": method, "idempotency_key": str(key or uuid.uuid4())})

    def test_login_required(self):
        self.client.logout()
        r = self.client.get(reverse("checkout_address"))
        self.assertEqual(r.status_code, 302)
        self.assertIn("/accounts/login/", r.url)

    def test_empty_cart_goes_back_to_cart(self):
        self.cart.items.all().delete()
        self.assertRedirects(self.client.get(reverse("checkout_address")), reverse("cart"))

    def test_out_of_stock_item_blocks_checkout(self):
        Stock.objects.filter(variant=self.variant).update(quantity_on_hand=1)   # cart has 2
        self.assertRedirects(self.client.get(reverse("checkout_address")), reverse("cart"))

    def test_choose_address_then_review_shows_totals(self):
        self.assertRedirects(self.choose_address(), reverse("checkout_review"))
        r = self.client.get(reverse("checkout_review"))
        self.assertEqual(r.context["totals"]["total"], Decimal("879"))

    def test_review_without_address_goes_to_address(self):
        self.assertRedirects(self.client.get(reverse("checkout_review")),
                             reverse("checkout_address"))

    def test_payment_without_address_goes_to_address(self):
        self.assertRedirects(self.client.get(reverse("checkout_payment")),
                             reverse("checkout_address"))

    def test_cannot_choose_someone_elses_address(self):
        other = User.objects.create_user(email="b@b.com", password="pass12345")
        theirs = Address.objects.create(user=other, full_name="B", phone="9876543210",
                                        line1="y", city="Agra", state="UP", pincode="282001")
        r = self.client.post(reverse("checkout_address"), {"address_id": theirs.pk})
        self.assertEqual(r.status_code, 200)                      # shown again with an error
        self.assertRedirects(self.client.get(reverse("checkout_review")),
                             reverse("checkout_address"))

    def test_unserviceable_address_is_rejected(self):
        self.pin.is_serviceable = False
        self.pin.save()
        r = self.client.post(reverse("checkout_address"), {"address_id": self.address.pk})
        self.assertEqual(r.status_code, 200)
        self.assertRedirects(self.client.get(reverse("checkout_review")),
                             reverse("checkout_address"))

    def test_cod_checkout_creates_order(self):
        self.choose_address()
        r = self.pay("cod")
        order = Order.objects.get()
        self.assertRedirects(r, reverse("order_success", args=[order.order_number]))
        self.assertEqual(order.status, "CONFIRMED")
        self.assertEqual(order.grand_total, Decimal("919"))
        self.assertEqual(self.reserved(), 2)

    def test_cart_is_emptied_after_order(self):
        self.choose_address()
        self.pay("cod")
        self.assertEqual(self.cart.items.count(), 0)

    def test_double_submit_creates_one_order(self):
        self.choose_address()
        key = uuid.uuid4()
        r1 = self.pay("cod", key)
        r2 = self.pay("cod", key)
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(r1.url, r2.url)
        self.assertEqual(self.reserved(), 2)

    @override_settings(RAZORPAY_KEY_ID="rzp_test_abc", RAZORPAY_KEY_SECRET="secret")
    def test_online_checkout_creates_pending_order_and_goes_to_payment(self):
        self.choose_address()
        r = self.pay("online")
        order = Order.objects.get()
        self.assertEqual(order.status, "PENDING_PAYMENT")
        self.assertRedirects(r, reverse("payment_start", args=[order.order_number]),
                             fetch_redirect_response=False)
        self.assertEqual(self.reserved(), 2)

    @override_settings(RAZORPAY_KEY_ID="", RAZORPAY_KEY_SECRET="")
    def test_online_is_blocked_when_razorpay_is_not_configured(self):
        self.choose_address()
        r = self.pay("online")
        self.assertRedirects(r, reverse("checkout_payment"))
        self.assertEqual(Order.objects.count(), 0)

    def test_invalid_key_is_rejected(self):
        self.choose_address()
        r = self.client.post(reverse("checkout_payment"),
                             {"payment_method": "cod", "idempotency_key": "abc"})
        self.assertRedirects(r, reverse("checkout_payment"))
        self.assertEqual(Order.objects.count(), 0)

    def test_cod_hidden_when_pincode_has_no_cod(self):
        self.pin.cod_available = False
        self.pin.save()
        self.choose_address()
        self.assertFalse(self.client.get(reverse("checkout_payment")).context["cod_ok"])
        r = self.pay("cod")
        self.assertRedirects(r, reverse("checkout_payment"))
        self.assertEqual(Order.objects.count(), 0)

    def test_order_pages_are_private(self):
        self.choose_address()
        self.pay("cod")
        order = Order.objects.get()
        other = User.objects.create_user(email="b@b.com", password="pass12345")
        self.client.force_login(other)
        self.assertEqual(self.client.get(
            reverse("order_success", args=[order.order_number])).status_code, 404)
        self.assertEqual(self.client.get(
            reverse("order_detail", args=[order.order_number])).status_code, 404)

    def test_order_list_and_detail(self):
        self.choose_address()
        self.pay("cod")
        order = Order.objects.get()
        self.assertContains(self.client.get(reverse("order_list")), order.order_number)
        r = self.client.get(reverse("order_detail", args=[order.order_number]))
        self.assertContains(r, "Mug")
        self.assertContains(r, "Order placed")