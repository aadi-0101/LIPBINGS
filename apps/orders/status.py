from django.db import transaction

from .emails import send_confirmation
from .models import Order, OrderStatusHistory

# From each status, the only statuses an order is allowed to move to.
ALLOWED = {
    "PENDING_PAYMENT": {"CONFIRMED", "PAYMENT_FAILED", "CANCELLED", "ON_HOLD"},
    "PAYMENT_FAILED": {"PENDING_PAYMENT", "CANCELLED"},
    "CONFIRMED": {"PACKED", "CANCELLED", "ON_HOLD"},
    "PACKED": {"SHIPPED", "CANCELLED"},
    "SHIPPED": {"OUT_FOR_DELIVERY", "DELIVERED", "RTO"},
    "OUT_FOR_DELIVERY": {"DELIVERED", "RTO"},
    "DELIVERED": set(),
    "CANCELLED": set(),
    "RTO": set(),
    "ON_HOLD": {"CONFIRMED", "CANCELLED"},
}


class InvalidTransition(Exception):
    pass


def change_status(order, new_status, by=None, note=""):
    """Move an order to a new status.

    Returns True if it moved, and False if it was already in that status
    (so a webhook that arrives twice does nothing the second time).
    """
    with transaction.atomic():
        current = Order.objects.select_for_update().get(pk=order.pk)
        if current.status == new_status:
            return False
        if new_status not in ALLOWED[current.status]:
            raise InvalidTransition(f"{current.status} -> {new_status} is not allowed.")

        old = current.status
        current.status = new_status
        current.save(update_fields=["status", "updated_at"])
        OrderStatusHistory.objects.create(order=current, from_status=old,
                                          to_status=new_status, changed_by=by, note=note)
        if new_status == "CONFIRMED":
            transaction.on_commit(lambda: send_confirmation(current), robust=True)
    order.status = new_status
    return True