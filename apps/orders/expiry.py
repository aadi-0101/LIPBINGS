from django.db import transaction
from django.utils import timezone

from apps.cart.models import Cart, CartItem
from apps.cart.services import MAX_QTY
from apps.inventory.services import release

from .models import Order
from .status import change_status


def _restore_to_cart(order):
    cart, _ = Cart.objects.get_or_create(user=order.user)
    for item in order.items.select_related("variant__product"):
        v = item.variant
        if not (v.is_active and v.product.is_active):
            continue
        ci, created = CartItem.objects.get_or_create(
            cart=cart, variant=v, defaults={"quantity": min(item.quantity, MAX_QTY)})
        if not created:
            ci.quantity = min(ci.quantity + item.quantity, MAX_QTY)
            ci.saved_for_later = False
            ci.save()


def expire_pending_orders(now=None):
    """Fail online orders whose payment window has passed. Returns how many were expired."""
    now = now or timezone.now()
    ids = list(Order.objects.filter(status="PENDING_PAYMENT", reserved_until__lt=now)
               .values_list("pk", flat=True))
    expired = 0
    for pk in ids:
        with transaction.atomic():
            order = Order.objects.select_for_update().get(pk=pk)
            if order.status != "PENDING_PAYMENT" or not order.reserved_until \
                    or order.reserved_until >= now:
                continue                                  # it changed in the meantime
            for item in order.items.all():
                release(item.variant_id, item.warehouse_id, item.quantity)
            change_status(order, "PAYMENT_FAILED", note="Payment was not completed in time")
            _restore_to_cart(order)
            expired += 1
    return expired