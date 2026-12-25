import logging

from django.db import transaction
from django.utils import timezone

from apps.orders.models import Order
from apps.orders.status import InvalidTransition, change_status

from . import gateway
from .models import Payment
from datetime import timedelta

logger = logging.getLogger(__name__)

CONFIRMED = "confirmed"      # the order moved to CONFIRMED just now
ALREADY = "already"          # this payment was already processed earlier
LATE = "late"                # money arrived but the order can no longer be confirmed


def get_or_create_payment(order):
    """One Razorpay order per our order. Reloading the page must not create another."""
    payment = order.payments.filter(status="created").first()
    if payment:
        return payment
    rp = gateway.get_client().order.create(data={
        "amount": gateway.to_paise(order.grand_total),     # from OUR database
        "currency": "INR",
        "receipt": order.order_number,
    })
    return Payment.objects.create(order=order, gateway_order_id=rp["id"],
                                  amount=order.grand_total)


def confirm_payment(payment, gateway_payment_id, source):
    """Mark a payment as received. Safe to call many times (checkout, webhook, reconcile)."""
    with transaction.atomic():
        payment = Payment.objects.select_for_update().get(pk=payment.pk)
        order = Order.objects.select_for_update().get(pk=payment.order_id)

        if payment.status == "success":
            return ALREADY

        payment.gateway_payment_id = gateway_payment_id
        payment.status = "success"
        payment.paid_at = timezone.now()

        if order.status == "PENDING_PAYMENT":
            payment.save()
            order.payment_status = "paid"
            order.reserved_until = None
            order.save(update_fields=["payment_status", "reserved_until", "updated_at"])
            change_status(order, "CONFIRMED", note=f"Payment received ({source})")
            return CONFIRMED

        # Money arrived, but the order was already cancelled or timed out.
        # We never hide this: it is flagged so that staff can refund it.
        payment.note = f"Money received but the order is {order.status}. Refund or review needed."
        payment.save()
        order.payment_status = "paid"
        order.notes = ((order.notes + " | " if order.notes else "")
                       + "Late payment: refund or review needed.")[:300]
        order.save(update_fields=["payment_status", "notes", "updated_at"])
        logger.error("Late payment %s for order %s (status %s)",
                     gateway_payment_id, order.order_number, order.status)
        return LATE


def hold_for_review(order, note):
    """Something looks wrong (for example the amount does not match): stop and flag it."""
    try:
        change_status(order, "ON_HOLD", note=note)
    except InvalidTransition:
        pass
    logger.error("Order %s put on hold: %s", order.order_number, note)

MISMATCH = "mismatch"        # Razorpay's payment does not match our order
PENDING = "pending"          # not captured yet


def apply_gateway_payment(payment, rp, gateway_payment_id, source):
    """Use a payment record that came from Razorpay (checkout, webhook or reconcile).

    Returns CONFIRMED, ALREADY, LATE, PENDING or MISMATCH.
    """
    amount = rp.get("amount")
    if (rp.get("order_id") != payment.gateway_order_id
            or rp.get("currency") != "INR"
            or not isinstance(amount, int)
            or amount != gateway.to_paise(payment.amount)):
        hold_for_review(payment.order, "Payment details do not match the order")
        return MISMATCH

    if rp.get("status") != "captured":
        return PENDING

    return confirm_payment(payment, gateway_payment_id, source)


def reconcile_pending_payments(min_age_minutes=1):
    """Ask Razorpay about online orders that are still waiting for payment.

    Fixes orders whose customer paid but whose browser never told us.
    """
    if not gateway.is_configured():
        return 0

    cutoff = timezone.now() - timedelta(minutes=min_age_minutes)
    waiting = (Payment.objects.select_related("order")
               .filter(status="created", order__status="PENDING_PAYMENT", created_at__lt=cutoff))
    client = gateway.get_client()

    confirmed = 0
    for payment in waiting:
        try:
            result = client.order.payments(payment.gateway_order_id)
        except Exception:
            logger.exception("Could not fetch payments for %s", payment.gateway_order_id)
            continue
        for rp in result.get("items", []):
            if rp.get("status") == "captured":
                if apply_gateway_payment(payment, rp, rp["id"], "reconcile") == CONFIRMED:
                    confirmed += 1
                break
    return confirmed