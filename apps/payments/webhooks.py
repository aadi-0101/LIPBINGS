import hashlib
import json
import logging

from django.conf import settings
from django.http import HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from razorpay.errors import SignatureVerificationError

from . import gateway
from .models import Payment, WebhookEvent
from .services import apply_gateway_payment

logger = logging.getLogger(__name__)

HANDLED_EVENTS = ("payment.captured", "order.paid")


def handle_event(data):
    """Only 'money received' events change an order. Everything else is just stored.

    payment.failed is ignored on purpose: the customer can retry on the same Razorpay order.
    """
    if data.get("event") not in HANDLED_EVENTS:
        return
    entity = data.get("payload", {}).get("payment", {}).get("entity", {})
    order_id, payment_id = entity.get("order_id"), entity.get("id")
    if not order_id or not payment_id:
        return
    payment = Payment.objects.select_related("order").filter(gateway_order_id=order_id).first()
    if payment is None:
        return                                   # not one of our orders
    apply_gateway_payment(payment, entity, payment_id, "webhook")


@csrf_exempt          # Razorpay cannot send a CSRF token: the signature is the protection
@require_POST
def razorpay_webhook(request):
    secret = settings.RAZORPAY_WEBHOOK_SECRET
    if not secret or secret == "xxx":
        return HttpResponse(status=503)          # webhook is not set up yet

    body = request.body                          # the raw bytes exactly as Razorpay sent them
    signature = request.headers.get("X-Razorpay-Signature", "")
    try:
        gateway.get_client().utility.verify_webhook_signature(
            body.decode("utf-8"), signature, secret)
    except (SignatureVerificationError, UnicodeDecodeError):
        return HttpResponse(status=400)

    try:
        data = json.loads(body)
    except ValueError:
        return HttpResponse(status=400)

    event_id = request.headers.get("X-Razorpay-Event-Id") or hashlib.sha256(body).hexdigest()
    event, created = WebhookEvent.objects.get_or_create(
        event_id=event_id,
        defaults={"event_type": str(data.get("event", ""))[:60], "payload": data})
    if not created and event.processed:
        return HttpResponse("duplicate")

    try:
        handle_event(data)
    except Exception:
        logger.exception("Webhook %s failed", event_id)
        return HttpResponse(status=500)          # Razorpay will send it again

    WebhookEvent.objects.filter(pk=event.pk).update(processed=True)
    return HttpResponse("ok")