from datetime import timedelta
from io import StringIO
from unittest.mock import MagicMock, patch

from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone

from .models import Payment
from .services import reconcile_pending_payments
from .test_webhook import WebhookBase


class ReconcileTests(WebhookBase):
    def setUp(self):
        super().setUp()
        self.rp = MagicMock()
        self.rp.order.payments.return_value = {"items": [{
            "id": "pay_TEST1", "order_id": "order_TEST1", "amount": 87900,
            "currency": "INR", "status": "captured"}]}
        patcher = patch("apps.payments.gateway.get_client", return_value=self.rp)
        patcher.start()
        self.addCleanup(patcher.stop)

    def age_the_payment(self, minutes=5):
        Payment.objects.filter(pk=self.payment.pk).update(
            created_at=timezone.now() - timedelta(minutes=minutes))

    def expire_the_window(self):
        type(self.order).objects.filter(pk=self.order.pk).update(
            reserved_until=timezone.now() - timedelta(minutes=5))

    def test_confirms_an_order_that_was_paid(self):
        self.assertEqual(reconcile_pending_payments(min_age_minutes=0), 1)
        o = self.fresh()
        self.assertEqual((o.status, o.payment_status), ("CONFIRMED", "paid"))

    def test_running_twice_confirms_only_once(self):
        reconcile_pending_payments(min_age_minutes=0)
        self.assertEqual(reconcile_pending_payments(min_age_minutes=0), 0)
        self.assertEqual(self.fresh().history.count(), 2)

    def test_only_failed_payments_leave_the_order_waiting(self):
        self.rp.order.payments.return_value["items"][0]["status"] = "failed"
        self.assertEqual(reconcile_pending_payments(min_age_minutes=0), 0)
        self.assertEqual(self.fresh().status, "PENDING_PAYMENT")

    def test_wrong_amount_holds_the_order(self):
        self.rp.order.payments.return_value["items"][0]["amount"] = 100
        reconcile_pending_payments(min_age_minutes=0)
        self.assertEqual(self.fresh().status, "ON_HOLD")

    def test_gateway_error_is_skipped(self):
        self.rp.order.payments.side_effect = Exception("down")
        self.assertEqual(reconcile_pending_payments(min_age_minutes=0), 0)
        self.assertEqual(self.fresh().status, "PENDING_PAYMENT")

    def test_brand_new_payments_are_left_alone(self):
        self.assertEqual(reconcile_pending_payments(min_age_minutes=10), 0)
        self.rp.order.payments.assert_not_called()

    def test_already_confirmed_orders_are_not_asked_about(self):
        reconcile_pending_payments(min_age_minutes=0)
        self.rp.order.payments.reset_mock()
        reconcile_pending_payments(min_age_minutes=0)
        self.rp.order.payments.assert_not_called()

    @override_settings(RAZORPAY_KEY_ID="")
    def test_nothing_happens_when_razorpay_is_not_configured(self):
        self.assertEqual(reconcile_pending_payments(min_age_minutes=0), 0)
        self.rp.order.payments.assert_not_called()


class ProcessPaymentsCommandTests(ReconcileTests):
    def run_command(self):
        out = StringIO()
        call_command("process_payments", stdout=out)
        return out.getvalue()

    def test_command_confirms_before_it_expires(self):
        # the payment window has passed, but the customer DID pay
        self.age_the_payment()
        self.expire_the_window()
        out = self.run_command()
        self.assertEqual(self.fresh().status, "CONFIRMED")       # not PAYMENT_FAILED
        self.assertIn("Confirmed 1", out)
        self.assertIn("expired 0", out)

    def test_command_expires_unpaid_orders(self):
        self.rp.order.payments.return_value = {"items": []}
        self.age_the_payment()
        self.expire_the_window()
        out = self.run_command()
        self.assertEqual(self.fresh().status, "PAYMENT_FAILED")
        self.assertEqual(self.reserved(), 0)
        self.assertIn("expired 1", out)

    def test_command_does_nothing_when_all_is_in_time(self):
        self.rp.order.payments.return_value = {"items": []}
        out = self.run_command()
        self.assertEqual(self.fresh().status, "PENDING_PAYMENT")
        self.assertIn("Confirmed 0", out)
        self.assertIn("expired 0", out)