from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase

from .models import Order
from .status import ALLOWED, InvalidTransition, change_status

User = get_user_model()


def make_order(user, status="CONFIRMED", number="LB-TEST-1", total=500):
    return Order.objects.create(
        order_number=number, user=user, status=status, payment_method="cod",
        shipping_address={"name": "A"}, subtotal=total, grand_total=total)


class StatusTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="a@a.com", password="pass12345")

    def test_valid_transition_is_recorded(self):
        o = make_order(self.user)
        self.assertTrue(change_status(o, "PACKED", by=self.user, note="packed"))
        o.refresh_from_db()
        self.assertEqual(o.status, "PACKED")
        h = o.history.get()
        self.assertEqual((h.from_status, h.to_status), ("CONFIRMED", "PACKED"))

    def test_invalid_transition_raises_and_changes_nothing(self):
        o = make_order(self.user)
        with self.assertRaises(InvalidTransition):
            change_status(o, "DELIVERED")
        o.refresh_from_db()
        self.assertEqual(o.status, "CONFIRMED")
        self.assertEqual(o.history.count(), 0)

    def test_repeating_a_transition_does_nothing(self):
        o = make_order(self.user)
        self.assertTrue(change_status(o, "PACKED"))
        self.assertFalse(change_status(o, "PACKED"))      # e.g. a webhook sent twice
        self.assertEqual(o.history.count(), 1)

    def test_full_happy_path(self):
        o = make_order(self.user)
        for s in ("PACKED", "SHIPPED", "OUT_FOR_DELIVERY", "DELIVERED"):
            change_status(o, s)
        o.refresh_from_db()
        self.assertEqual(o.status, "DELIVERED")
        self.assertEqual(o.history.count(), 4)

    def test_delivered_order_cannot_go_back(self):
        o = make_order(self.user, status="DELIVERED")
        for s in ("PACKED", "CANCELLED", "SHIPPED"):
            with self.assertRaises(InvalidTransition):
                change_status(o, s)

    def test_shipped_order_cannot_be_cancelled(self):
        o = make_order(self.user, status="SHIPPED")
        with self.assertRaises(InvalidTransition):
            change_status(o, "CANCELLED")

    def test_failed_payment_can_be_retried(self):
        o = make_order(self.user, status="PAYMENT_FAILED")
        self.assertTrue(change_status(o, "PENDING_PAYMENT"))

    def test_every_status_has_rules(self):
        statuses = {s for s, _ in Order.STATUSES}
        self.assertEqual(set(ALLOWED), statuses)           # none forgotten


class OrderModelTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="a@a.com", password="pass12345")

    def test_order_number_must_be_unique(self):
        make_order(self.user, number="LB-1")
        with self.assertRaises(IntegrityError), transaction.atomic():
            make_order(self.user, number="LB-1")

    def test_total_cannot_be_negative(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            make_order(self.user, number="LB-2", total=-1)