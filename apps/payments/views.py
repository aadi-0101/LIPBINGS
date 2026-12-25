
import json
import logging

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from razorpay.errors import SignatureVerificationError

from apps.orders.expiry import expire_pending_orders
from apps.orders.models import Order

from . import gateway
from .models import Payment
from .services import LATE, MISMATCH, PENDING, apply_gateway_payment, get_or_create_payment

logger = logging.getLogger(__name__)


@login_required
def payment_start(request, order_number):

    order = get_object_or_404(
        Order,
        order_number=order_number,
        user=request.user
    )

    # FIX 1: COD orders should redirect to order detail
    if order.payment_method != "online":
        return redirect(
            "order_detail",
            order_number=order.order_number
        )

    # Confirmed online orders go to success page
    if order.status == "CONFIRMED":
        return redirect(
            "order_success",
            order_number=order.order_number
        )

    if order.status != "PENDING_PAYMENT":
        return redirect(
            "order_detail",
            order_number=order.order_number
        )

    # Check payment reservation expiry
    if (
        not order.reserved_until
        or order.reserved_until <= timezone.now()
    ):
        expire_pending_orders()

        messages.error(
            request,
            "Your payment time ran out, so the order was cancelled. "
            "Your items are back in your cart."
        )

        return redirect("cart")

    # Check Razorpay configuration
    if not gateway.is_configured():

        messages.error(
            request,
            "Online payment is not available right now. "
            "Please try again later."
        )

        return redirect(
            "order_detail",
            order_number=order.order_number
        )

    # Create or reuse Razorpay payment
    try:
        payment = get_or_create_payment(order)

    except Exception:

        logger.exception(
            "Could not create the Razorpay order for %s",
            order.order_number
        )

        messages.error(
            request,
            "We could not start the payment. "
            "Please try again in a moment."
        )

        return redirect(
            "order_detail",
            order_number=order.order_number
        )

    address = order.shipping_address

    return render(
        request,
        "payments/pay.html",
        {
            "order": order,
            "payment": payment,
            "key_id": gateway.public_key(),
            "amount_paise": gateway.to_paise(payment.amount),
            "prefill_name": address.get("name", ""),
            "prefill_phone": address.get("phone", ""),
        }
    )


def _error(message, status=400):

    return JsonResponse(
        {
            "ok": False,
            "error": message
        },
        status=status
    )


@login_required
@require_POST
def payment_verify(request):
    try:
        data = json.loads(request.body)
        gateway_order_id = str(data["razorpay_order_id"])
        gateway_payment_id = str(data["razorpay_payment_id"])
        signature = str(data["razorpay_signature"])
    except (ValueError, KeyError, TypeError):
        return _error("Invalid request.")

    # Only the owner of the order can verify its payment
    payment = (Payment.objects.select_related("order")
               .filter(gateway_order_id=gateway_order_id, order__user=request.user).first())
    if payment is None:
        return _error("Payment not found.", 404)
    order = payment.order

    client = gateway.get_client()

    # 1. Is the signature genuine?
    try:
        client.utility.verify_payment_signature({
            "razorpay_order_id": gateway_order_id,
            "razorpay_payment_id": gateway_payment_id,
            "razorpay_signature": signature,
        })
    except SignatureVerificationError:
        logger.warning("Bad payment signature for order %s", order.order_number)
        return _error("We could not verify this payment.")

    # 2. Ask Razorpay directly what was paid (never trust the browser's word)
    try:
        rp = client.payment.fetch(gateway_payment_id)
    except Exception:
        logger.exception("Could not fetch payment %s", gateway_payment_id)
        return _error("We could not confirm your payment yet. If money was deducted, "
                      "your order will be confirmed automatically. Please check My Orders.", 502)

    # 3. Same rules as the webhook and the reconcile job
    result = apply_gateway_payment(payment, rp, gateway_payment_id, "checkout")
    detail_url = reverse("order_detail", args=[order.order_number])

    if result == MISMATCH:
        return _error("Your payment could not be matched to the order. Our team will contact you.")
    if result == PENDING:
        messages.info(request, "We have received your payment and are confirming it. "
                               "Your order will be updated shortly.")
        return JsonResponse({"ok": True, "pending": True, "redirect": detail_url})
    if result == LATE:
        messages.error(request, "Your payment arrived after the order had expired. "
                                "Our team will refund it or contact you.")
        return JsonResponse({"ok": True, "redirect": detail_url})

    return JsonResponse({"ok": True,
                         "redirect": reverse("order_success", args=[order.order_number])})