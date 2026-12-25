import hashlib
import hmac
import json
from unittest.mock import patch

from django.test import override_settings
from django.urls import reverse

from apps.orders.status import change_status
from apps.orders.test_place_order import PlaceOrderBase

from .models import Payment, WebhookEvent

SECRET = "whsec"
KEYS = dict(RAZORPAY_KEY_ID="rzp_test_abc", RAZORPAY_KEY_SECRET="secret",
            RAZORPAY_WEBHOOK_SECRET=SECRET)


@override_settings(**KEYS)
class WebhookBase(PlaceOrderBase):
    def setUp(self):
        super().setUp()
        self.order = self.place("online")                    # 879 rupees = 87900 paise
        self.payment = Payment.objects.create(
            order=self.order, gateway_order_id="order_TEST1", amount=self.order.grand_total)

    def fresh(self):
        self.order.refresh_from_db()
        return self.order

    def body(self, event="payment.captured", amount=87900, order_id="order_TEST1",
             status="captured", pid="pay_TEST1"):
        return json.dumps({"event": event, "payload": {"payment": {"entity": {
            "id": pid, "order_id": order_id, "amount": amount,
            "currency": "INR", "status": status}}}})

    def post(self, body, signature=None, event_id="evt_1"):
        if signature is None:
            signature = hmac.new(SECRET.encode(), body.encode(), hashlib.sha256).hexdigest()
        return self.client.post(
            reverse("razorpay_webhook"), data=body, content_type="application/json",
            HTTP_X_RAZORPAY_SIGNATURE=signature, HTTP_X_RAZORPAY_EVENT_ID=event_id)


class WebhookTests(WebhookBase):
    def test_captured_payment_confirms_the_order(self):
        r = self.post(self.body())
        self.assertEqual(r.status_code, 200)
        o = self.fresh()
        self.assertEqual((o.status, o.payment_status), ("CONFIRMED", "paid"))
        p = Payment.objects.get()
        self.assertEqual((p.status, p.gateway_payment_id), ("success", "pay_TEST1"))
        self.assertTrue(WebhookEvent.objects.get().processed)

    def test_wrong_signature_is_rejected(self):
        r = self.post(self.body(), signature="0" * 64)
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.fresh().status, "PENDING_PAYMENT")
        self.assertEqual(WebhookEvent.objects.count(), 0)

    def test_empty_signature_is_rejected(self):
        self.assertEqual(self.post(self.body(), signature="").status_code, 400)
        self.assertEqual(self.fresh().status, "PENDING_PAYMENT")

    def test_signature_made_with_another_secret_is_rejected(self):
        body = self.body()
        bad = hmac.new(b"other-secret", body.encode(), hashlib.sha256).hexdigest()
        self.assertEqual(self.post(body, signature=bad).status_code, 400)

    def test_same_event_three_times_confirms_once(self):
        self.post(self.body(), event_id="evt_1")
        self.assertEqual(self.post(self.body(), event_id="evt_1").content, b"duplicate")
        self.assertEqual(self.post(self.body(), event_id="evt_1").content, b"duplicate")
        self.assertEqual(self.fresh().history.count(), 2)    # "Order placed" + "Confirmed"
        self.assertEqual(WebhookEvent.objects.count(), 1)

    def test_two_different_events_for_one_payment_confirm_once(self):
        self.post(self.body(event="payment.captured"), event_id="evt_1")
        self.post(self.body(event="order.paid"), event_id="evt_2")
        self.assertEqual(self.fresh().history.count(), 2)

    def test_wrong_amount_puts_the_order_on_hold(self):
        self.post(self.body(amount=100))
        self.assertEqual(self.fresh().status, "ON_HOLD")

    def test_unknown_order_is_ignored(self):
        r = self.post(self.body(order_id="order_NOT_OURS"))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.fresh().status, "PENDING_PAYMENT")

    def test_failed_payment_event_changes_nothing(self):
        self.post(self.body(event="payment.failed", status="failed"))
        self.assertEqual(self.fresh().status, "PENDING_PAYMENT")
        self.assertEqual(Payment.objects.get().status, "created")

    def test_not_captured_payment_does_not_confirm(self):
        self.post(self.body(status="authorized"))
        self.assertEqual(self.fresh().status, "PENDING_PAYMENT")

    def test_late_webhook_is_flagged_for_refund(self):
        change_status(self.order, "PAYMENT_FAILED")
        self.post(self.body())
        o = self.fresh()
        self.assertEqual((o.status, o.payment_status), ("PAYMENT_FAILED", "paid"))
        self.assertIn("Refund", Payment.objects.get().note)

    def test_invalid_json_is_rejected(self):
        self.assertEqual(self.post("not json").status_code, 400)

    def test_get_is_not_allowed(self):
        self.assertEqual(self.client.get(reverse("razorpay_webhook")).status_code, 405)

    @override_settings(RAZORPAY_WEBHOOK_SECRET="")
    def test_not_configured_returns_503(self):
        self.assertEqual(self.post(self.body()).status_code, 503)

    def test_a_crash_returns_500_and_a_retry_then_works(self):
        with patch("apps.payments.webhooks.handle_event", side_effect=Exception("boom")):
            self.assertEqual(self.post(self.body(), event_id="evt_9").status_code, 500)
        self.assertFalse(WebhookEvent.objects.get().processed)
        self.assertEqual(self.fresh().status, "PENDING_PAYMENT")

        self.assertEqual(self.post(self.body(), event_id="evt_9").status_code, 200)   # Razorpay retries
        self.assertEqual(self.fresh().status, "CONFIRMED")
        self.assertTrue(WebhookEvent.objects.get().processed)