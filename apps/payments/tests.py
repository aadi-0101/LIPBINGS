import json
from unittest.mock import MagicMock, patch

from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from razorpay.errors import SignatureVerificationError

from apps.cart.models import CartItem
from apps.orders.status import change_status
from apps.orders.test_place_order import PlaceOrderBase

from .models import Payment

KEYS = dict(RAZORPAY_KEY_ID="rzp_test_abc", RAZORPAY_KEY_SECRET="secret",
            RAZORPAY_WEBHOOK_SECRET="whsec")
GOOD = {"razorpay_order_id": "order_TEST1", "razorpay_payment_id": "pay_TEST1",
        "razorpay_signature": "sig"}


def fake_razorpay(amount_paise, status="captured"):
    rp = MagicMock()
    rp.order.create.return_value = {"id": "order_TEST1"}
    rp.payment.fetch.return_value = {"order_id": "order_TEST1", "amount": amount_paise,
                                     "currency": "INR", "status": status}
    return rp


@override_settings(**KEYS)
class OnlineBase(PlaceOrderBase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.user)
        self.order = self.place("online")            # 2 x 400 + 79 delivery = 879
        self.rp = fake_razorpay(87900)
        patcher = patch("apps.payments.gateway.get_client", return_value=self.rp)
        patcher.start()
        self.addCleanup(patcher.stop)

    def start(self):
        return self.client.get(reverse("payment_start", args=[self.order.order_number]))

    def verify(self, payload=None):
        return self.client.post(reverse("payment_verify"),
                                data=json.dumps(payload or GOOD),
                                content_type="application/json")

    def fresh(self):
        self.order.refresh_from_db()
        return self.order


class PaymentStartTests(OnlineBase):
    def test_creates_one_gateway_order_with_server_amount(self):
        r = self.start()
        self.assertEqual(r.status_code, 200)
        self.rp.order.create.assert_called_once_with(data={
            "amount": 87900, "currency": "INR", "receipt": self.order.order_number})
        p = Payment.objects.get()
        self.assertEqual(p.gateway_order_id, "order_TEST1")
        self.assertEqual(str(p.amount), "879.00")

    def test_reloading_does_not_create_a_second_gateway_order(self):
        self.start()
        self.start()
        self.assertEqual(self.rp.order.create.call_count, 1)
        self.assertEqual(Payment.objects.count(), 1)

    def test_secret_is_never_sent_to_the_browser(self):
        r = self.start()
        self.assertContains(r, "rzp_test_abc")
        self.assertNotContains(r, "secret")

    def test_login_required(self):
        self.client.logout()
        self.assertEqual(self.start().status_code, 302)

    def test_someone_elses_order_is_404(self):
        from django.contrib.auth import get_user_model
        other = get_user_model().objects.create_user(email="b@b.com", password="pass12345")
        self.client.force_login(other)
        self.assertEqual(self.start().status_code, 404)

    def test_cod_order_goes_to_order_page(self):
        CartItem.objects.create(cart=self.cart, variant=self.variant, quantity=1)
        cod = self.place("cod")
        r = self.client.get(reverse("payment_start", args=[cod.order_number]))
        self.assertRedirects(r, reverse("order_detail", args=[cod.order_number]))

    def test_confirmed_order_goes_to_success_page(self):
        change_status(self.order, "CONFIRMED")
        self.assertRedirects(self.start(), reverse("order_success", args=[self.order.order_number]))

    def test_expired_order_is_cancelled_and_items_return_to_cart(self):
        type(self.order).objects.filter(pk=self.order.pk).update(
            reserved_until=timezone.now() - timezone.timedelta(minutes=1))
        r = self.start()
        self.assertRedirects(r, reverse("cart"))
        self.assertEqual(self.fresh().status, "PAYMENT_FAILED")
        self.assertEqual(self.reserved(), 0)
        self.assertEqual(self.cart.items.get().quantity, 2)
        self.rp.order.create.assert_not_called()

    @override_settings(RAZORPAY_KEY_ID="")
    def test_not_configured_does_not_call_razorpay(self):
        r = self.start()
        self.assertRedirects(r, reverse("order_detail", args=[self.order.order_number]))
        self.rp.order.create.assert_not_called()


class PaymentVerifyTests(OnlineBase):
    def setUp(self):
        super().setUp()
        self.start()                                  # creates the Payment row

    def test_good_payment_confirms_the_order(self):
        r = self.verify()
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["redirect"],
                         reverse("order_success", args=[self.order.order_number]))
        o = self.fresh()
        self.assertEqual((o.status, o.payment_status), ("CONFIRMED", "paid"))
        self.assertIsNone(o.reserved_until)
        p = Payment.objects.get()
        self.assertEqual((p.status, p.gateway_payment_id), ("success", "pay_TEST1"))
        self.assertEqual(self.reserved(), 2)          # stock stays held until the parcel ships

    def test_verifying_twice_confirms_only_once(self):
        self.verify()
        self.verify()
        self.assertEqual(self.fresh().history.count(), 2)      # "Order placed" + "Confirmed"

    def test_fake_signature_is_rejected(self):
        self.rp.utility.verify_payment_signature.side_effect = SignatureVerificationError("bad")
        r = self.verify()
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.fresh().status, "PENDING_PAYMENT")
        self.assertEqual(Payment.objects.get().status, "created")

    def test_wrong_amount_puts_the_order_on_hold(self):
        self.rp.payment.fetch.return_value["amount"] = 100
        r = self.verify()
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.fresh().status, "ON_HOLD")
        self.assertEqual(Payment.objects.get().status, "created")

    def test_payment_for_another_order_puts_the_order_on_hold(self):
        self.rp.payment.fetch.return_value["order_id"] = "order_SOMETHING_ELSE"
        self.verify()
        self.assertEqual(self.fresh().status, "ON_HOLD")

    def test_authorized_but_not_captured_waits_for_the_webhook(self):
        self.rp.payment.fetch.return_value["status"] = "authorized"
        r = self.verify()
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["pending"])
        self.assertEqual(self.fresh().status, "PENDING_PAYMENT")

    def test_gateway_down_does_not_change_the_order(self):
        self.rp.payment.fetch.side_effect = Exception("down")
        r = self.verify()
        self.assertEqual(r.status_code, 502)
        self.assertEqual(self.fresh().status, "PENDING_PAYMENT")

    def test_late_payment_is_flagged_for_refund(self):
        change_status(self.order, "PAYMENT_FAILED")
        r = self.verify()
        self.assertEqual(r.status_code, 200)
        o = self.fresh()
        self.assertEqual((o.status, o.payment_status), ("PAYMENT_FAILED", "paid"))
        self.assertIn("Refund", Payment.objects.get().note)
        self.assertIn("refund", o.notes.lower())

    def test_someone_elses_payment_is_404(self):
        from django.contrib.auth import get_user_model
        other = get_user_model().objects.create_user(email="b@b.com", password="pass12345")
        self.client.force_login(other)
        self.assertEqual(self.verify().status_code, 404)
        self.assertEqual(self.fresh().status, "PENDING_PAYMENT")

    def test_unknown_gateway_order_is_404(self):
        r = self.verify({**GOOD, "razorpay_order_id": "order_UNKNOWN"})
        self.assertEqual(r.status_code, 404)

    def test_bad_json_is_rejected(self):
        r = self.client.post(reverse("payment_verify"), data="not json",
                             content_type="application/json")
        self.assertEqual(r.status_code, 400)

    def test_missing_fields_are_rejected(self):
        self.assertEqual(self.verify({"razorpay_order_id": "order_TEST1"}).status_code, 400)

    def test_login_required_and_post_only(self):
        self.assertEqual(self.client.get(reverse("payment_verify")).status_code, 405)
        self.client.logout()
        self.assertEqual(self.verify().status_code, 302)